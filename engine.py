"""Tide — torrent engine on top of libtorrent. No UI here, so it can be tested on its own.
Made by The_Histi"""
import json
import os
import time

import libtorrent as lt

APP_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "Tide")
RESUME_DIR = os.path.join(APP_DIR, "resume")
CONFIG = os.path.join(APP_DIR, "config.json")
SESSION_STATE = os.path.join(APP_DIR, "session.state")

PUBLIC_TRACKERS = [
    "http://tracker.opentrackr.org:1337/announce",   # HTTP works where ISPs drop UDP
    "https://tracker.gbitt.info:443/announce",
    "http://tracker.bt4g.com:2095/announce",
    "udp://tracker.opentrackr.org:1337/announce",
    "udp://open.stealth.si:80/announce",
    "udp://tracker.torrent.eu.org:451/announce",
    "udp://exodus.desync.com:6969/announce",
]

DEFAULTS = {
    "save_path": os.path.join(os.path.expanduser("~"), "Downloads"),
    "port": 6881,
    "dl_limit_kb": 0,   # 0 = unlimited
    "ul_limit_kb": 0,
}

ST = lt.torrent_status.states
STATE_TEXT = {
    ST.checking_files: "Проверка",
    ST.checking_resume_data: "Проверка",
    ST.downloading_metadata: "Метаданные",
    ST.downloading: "Загрузка",
    ST.finished: "Готово",
    ST.seeding: "Раздача",
}


def human_size(n):
    n = float(n)
    for unit in ("Б", "КБ", "МБ", "ГБ", "ТБ"):
        if n < 1024 or unit == "ТБ":
            return f"{n:.0f} {unit}" if unit in ("Б", "КБ") else f"{n:.1f} {unit}"
        n /= 1024


def human_speed(n):
    return "" if n < 1 else human_size(n) + "/с"


def human_eta(sec):
    if sec is None or sec <= 0:
        return ""
    if sec >= 86400 * 7:
        return "∞"
    d, sec = divmod(int(sec), 86400)
    h, sec = divmod(sec, 3600)
    m, s = divmod(sec, 60)
    if d:
        return f"{d}д {h}ч"
    if h:
        return f"{h}ч {m}м"
    if m:
        return f"{m}м {s}с"
    return f"{s}с"


class Item:
    """A snapshot of one torrent, refreshed from libtorrent status updates."""
    __slots__ = ("handle", "key", "name", "size", "done", "progress", "state", "paused",
                 "dl", "ul", "seeds", "peers", "eta", "save_path", "error", "added")

    def __init__(self, handle, key):
        self.handle, self.key = handle, key
        self.name, self.size, self.done, self.progress = "…", 0, 0, 0.0
        self.state, self.paused, self.error = "Ожидание", False, ""
        self.dl = self.ul = self.seeds = self.peers = 0
        self.eta, self.save_path, self.added = None, "", time.time()

    def update(self, s):
        self.name = s.name or self.name
        self.size, self.done, self.progress = s.total_wanted, s.total_wanted_done, s.progress
        self.paused = bool(s.flags & lt.torrent_flags.paused)
        self.error = s.errc.message() if s.errc.value() else ""
        self.dl, self.ul = (0, 0) if self.paused else (s.download_payload_rate, s.upload_payload_rate)
        self.seeds, self.peers = s.num_seeds, max(0, s.num_peers - s.num_seeds)
        self.save_path = s.save_path
        left = self.size - self.done
        self.eta = left / self.dl if self.dl > 0 and left > 0 else None
        if self.error:
            self.state = "Ошибка"
        elif self.paused:
            self.state = "Пауза" if self.progress < 1 else "Готово"
        else:
            self.state = STATE_TEXT.get(s.state, "…")
            if s.state == ST.downloading and self.dl < 1 and s.num_peers == 0:
                self.state = "Поиск пиров"

    @property
    def group(self):
        if self.state == "Ошибка":
            return "error"
        if self.paused and self.progress < 1:
            return "paused"
        if self.progress >= 1:
            return "seeding" if not self.paused else "done"
        return "downloading"


class Engine:
    def __init__(self):
        os.makedirs(RESUME_DIR, exist_ok=True)
        self.cfg = dict(DEFAULTS)
        try:
            self.cfg.update(json.load(open(CONFIG, encoding="utf-8")))
        except (OSError, ValueError):
            pass
        os.makedirs(self.cfg["save_path"], exist_ok=True)

        params = lt.session_params()
        try:
            with open(SESSION_STATE, "rb") as f:
                params = lt.read_session_params(f.read())  # keeps DHT routing table -> fast start
        except (OSError, RuntimeError):
            pass
        self.ses = lt.session(params)
        self.ses.apply_settings(self._settings())
        self.items = {}          # key -> Item
        self.on_added = None     # callbacks set by the UI
        self.on_error = None
        self.on_finished = None
        self._pending_resume = 0
        self._load_resume()

    # ---------------------------------------------------------------- settings
    def _settings(self):
        p = int(self.cfg["port"])
        return {
            "user_agent": "Tide/1.0 libtorrent/" + lt.__version__,
            "listen_interfaces": f"0.0.0.0:{p},[::]:{p}",
            "enable_dht": True, "enable_lsd": True, "enable_upnp": True, "enable_natpmp": True,
            "alert_mask": lt.alert_category.error | lt.alert_category.status | lt.alert_category.storage,
            # speed: more connections and parallel requests, faster peer turnover
            "announce_to_all_trackers": True,   # don't wait for a dead tracker before asking the next
            "announce_to_all_tiers": True,
            "connections_limit": 800,
            "connection_speed": 60,
            "max_out_request_queue": 1500,
            "max_allowed_in_request_queue": 2000,
            "request_queue_time": 3,
            "whole_pieces_threshold": 5,
            "torrent_connect_boost": 40,
            "mixed_mode_algorithm": 0,
            "active_downloads": 10, "active_seeds": 10, "active_limit": 50,
            "send_buffer_watermark": 3 * 1024 * 1024,
            "send_buffer_watermark_factor": 150,
            "dht_bootstrap_nodes": "dht.libtorrent.org:25401,router.bittorrent.com:6881,"
                                   "router.utorrent.com:6881,dht.transmissionbt.com:6881",
            "download_rate_limit": int(self.cfg["dl_limit_kb"]) * 1024,
            "upload_rate_limit": int(self.cfg["ul_limit_kb"]) * 1024,
        }

    def save_config(self, **kw):
        self.cfg.update(kw)
        os.makedirs(self.cfg["save_path"], exist_ok=True)
        with open(CONFIG, "w", encoding="utf-8") as f:
            json.dump(self.cfg, f, ensure_ascii=False, indent=1)
        self.ses.apply_settings(self._settings())

    # ---------------------------------------------------------------- adding
    @staticmethod
    def key_of(h):
        return str(h.info_hashes().get_best())

    def _add(self, atp):
        have = set(atp.trackers)
        atp.trackers = list(atp.trackers) + [t for t in PUBLIC_TRACKERS if t not in have]
        atp.flags |= lt.torrent_flags.auto_managed
        atp.flags &= ~lt.torrent_flags.paused
        self.ses.async_add_torrent(atp)

    def add_file(self, path, save_path=None, priorities=None):
        ti = lt.torrent_info(path)
        atp = lt.add_torrent_params()
        atp.ti = ti
        atp.save_path = save_path or self.cfg["save_path"]
        if priorities is not None:
            atp.file_priorities = priorities
        self._add(atp)

    def add_magnet(self, uri, save_path=None):
        atp = lt.parse_magnet_uri(uri.strip())
        atp.save_path = save_path or self.cfg["save_path"]
        self._add(atp)

    def _load_resume(self):
        for fn in os.listdir(RESUME_DIR):
            if not fn.endswith(".fastresume"):
                continue
            try:
                with open(os.path.join(RESUME_DIR, fn), "rb") as f:
                    atp = lt.read_resume_data(f.read())
                self.ses.async_add_torrent(atp)  # keep its own paused/auto-managed flags
            except Exception:
                pass

    # ---------------------------------------------------------------- actions
    def pause(self, key):
        it = self.items.get(key)
        if it:
            it.handle.unset_flags(lt.torrent_flags.auto_managed)
            it.handle.pause()
            it.handle.save_resume_data(lt.save_resume_flags_t.save_info_dict)

    def resume(self, key):
        it = self.items.get(key)
        if it:
            it.handle.set_flags(lt.torrent_flags.auto_managed)
            it.handle.resume()

    def remove(self, key, delete_files=False):
        it = self.items.pop(key, None)
        if not it:
            return
        self.ses.remove_torrent(it.handle, lt.options_t.delete_files if delete_files else 0)
        try:
            os.remove(os.path.join(RESUME_DIR, key + ".fastresume"))
        except OSError:
            pass

    def magnet(self, key):
        it = self.items.get(key)
        return lt.make_magnet_uri(it.handle) if it else ""

    def files(self, key):
        it = self.items.get(key)
        if not it or not it.handle.torrent_file():
            return []
        fs = it.handle.torrent_file().files()
        prog = it.handle.file_progress(lt.file_progress_flags_t.piece_granularity)
        prio = it.handle.get_file_priorities()
        return [(fs.file_path(i), fs.file_size(i), prog[i], prio[i]) for i in range(fs.num_files())]

    def set_file_priority(self, key, index, on):
        it = self.items.get(key)
        if it:
            it.handle.file_priority(index, 4 if on else 0)

    # ---------------------------------------------------------------- create
    @staticmethod
    def create_torrent(src, out_path, trackers=None, comment="", progress=None):
        fs = lt.file_storage()
        lt.add_files(fs, src)
        if fs.num_files() == 0:
            raise ValueError("Пустая папка")
        ct = lt.create_torrent(fs)
        for i, t in enumerate(trackers or PUBLIC_TRACKERS):
            ct.add_tracker(t, i)
        ct.set_creator("Tide (Made by The_Histi)")
        if comment:
            ct.set_comment(comment)
        n = ct.num_pieces()
        lt.set_piece_hashes(ct, os.path.dirname(os.path.abspath(src)),
                            (lambda i: progress(i + 1, n)) if progress else (lambda i: None))
        data = lt.bencode(ct.generate())
        with open(out_path, "wb") as f:
            f.write(data)
        return out_path

    # ---------------------------------------------------------------- loop
    def tick(self):
        """Call ~1/s. Pulls fresh statuses and handles alerts."""
        self.ses.post_torrent_updates()
        for a in self.ses.pop_alerts():
            if isinstance(a, lt.add_torrent_alert):
                if a.error.value():
                    if self.on_error:
                        self.on_error(a.error.message())
                    continue
                h = a.handle
                key = self.key_of(h)
                if key not in self.items:
                    self.items[key] = Item(h, key)
                    h.save_resume_data(lt.save_resume_flags_t.save_info_dict)
                    if self.on_added:
                        self.on_added(key)
            elif isinstance(a, lt.state_update_alert):
                for s in a.status:
                    key = str(s.info_hashes.get_best())
                    it = self.items.get(key)
                    if it:
                        it.update(s)
            elif isinstance(a, lt.save_resume_data_alert):
                key = self.key_of(a.handle)
                with open(os.path.join(RESUME_DIR, key + ".fastresume"), "wb") as f:
                    f.write(lt.write_resume_data_buf(a.params))
                self._pending_resume -= 1
            elif isinstance(a, lt.save_resume_data_failed_alert):
                self._pending_resume -= 1
            elif isinstance(a, lt.metadata_received_alert):
                a.handle.save_resume_data(lt.save_resume_flags_t.save_info_dict)
            elif isinstance(a, lt.torrent_finished_alert):
                a.handle.save_resume_data(lt.save_resume_flags_t.save_info_dict)
                key = self.key_of(a.handle)
                if self.on_finished and key in self.items:
                    self.on_finished(key)
        return self.items

    def totals(self):
        dl = sum(i.dl for i in self.items.values())
        ul = sum(i.ul for i in self.items.values())
        return dl, ul

    def shutdown(self):
        """Save resume data for every torrent and DHT state, then stop."""
        self.ses.pause()
        self._pending_resume = 0
        for it in self.items.values():
            if it.handle.is_valid():
                it.handle.save_resume_data(lt.save_resume_flags_t.save_info_dict)
                self._pending_resume += 1
        deadline = time.time() + 5
        while self._pending_resume > 0 and time.time() < deadline:
            self.ses.wait_for_alert(500)
            self.tick()
        try:
            with open(SESSION_STATE, "wb") as f:
                f.write(lt.write_session_params_buf(self.ses.session_state()))
        except Exception:
            pass
