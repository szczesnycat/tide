"""Tide — минималистичный торрент-клиент. Made by The_Histi"""
import os
import sys
import threading

from PySide6.QtCore import (Qt, QAbstractTableModel, QModelIndex, QSortFilterProxyModel, QTimer,
                            QRectF, Signal, QObject, QUrl, QSize)
from PySide6.QtGui import (QAction, QColor, QPainter, QFont, QKeySequence, QDesktopServices,
                           QShortcut, QIcon, QPixmap, QPainterPath, QGuiApplication)
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                               QPushButton, QLineEdit, QTableView, QHeaderView, QStyledItemDelegate,
                               QListWidget, QListWidgetItem, QFileDialog, QDialog, QDialogButtonBox,
                               QMenu, QMessageBox, QSpinBox, QFormLayout, QTreeWidget, QTreeWidgetItem,
                               QProgressBar, QAbstractItemView, QCheckBox, QFrame, QStyle)

import libtorrent as lt
import engine
from engine import human_size, human_speed, human_eta

APP = "Tide"
ACCENT = "#6c8cff"
GREEN = "#3ecf8e"
AMBER = "#f5b14c"
RED = "#ff6b6b"
MUTED = "#7d8494"

QSS = f"""
* {{ font-family: 'Segoe UI Variable Text', 'Segoe UI'; font-size: 13px; color: #e7e9ee; }}
QMainWindow, QDialog, #root {{ background: #0e1014; }}
#side {{ background: #12151b; border-right: 1px solid #1c2029; }}
#logo {{ font-size: 20px; font-weight: 700; padding: 18px 18px 14px 18px; letter-spacing: 0.5px; }}
#credit {{ color: #4a5060; font-size: 11px; padding: 12px 18px; }}
QListWidget#filters {{ background: transparent; border: none; outline: 0; padding: 0 8px; }}
QListWidget#filters::item {{ padding: 8px 12px; border-radius: 8px; color: #aab0bf; margin: 1px 0; }}
QListWidget#filters::item:hover {{ background: #1a1e26; }}
QListWidget#filters::item:selected {{ background: #1f2533; color: #ffffff; }}
#bar {{ background: #0e1014; }}
QLineEdit {{ background: #161a21; border: 1px solid #222734; border-radius: 9px; padding: 7px 11px;
             selection-background-color: {ACCENT}; }}
QLineEdit:focus {{ border-color: {ACCENT}; }}
QPushButton {{ background: #181c24; border: 1px solid #242a36; border-radius: 9px; padding: 7px 14px; }}
QPushButton:hover {{ background: #1f2430; border-color: #2e3545; }}
QPushButton:pressed {{ background: #151920; }}
QPushButton#primary {{ background: {ACCENT}; border: none; color: white; font-weight: 600; }}
QPushButton#primary:hover {{ background: #7f9bff; }}
QPushButton#ghost {{ background: transparent; border: none; color: #aab0bf; padding: 7px 10px; }}
QPushButton#ghost:hover {{ color: white; background: #181c24; }}
QTableView {{ background: #0e1014; border: none; gridline-color: transparent; outline: 0;
              selection-background-color: #1a2030; alternate-background-color: #0e1014; }}
QTableView::item {{ border-bottom: 1px solid #161a21; padding: 0 8px; }}
QTableView::item:selected {{ background: #1a2030; color: white; }}
QHeaderView::section {{ background: #0e1014; color: {MUTED}; border: none; border-bottom: 1px solid #1c2029;
                        padding: 8px; font-size: 12px; }}
#status {{ background: #12151b; border-top: 1px solid #1c2029; color: {MUTED}; padding: 6px 14px; }}
QMenu {{ background: #161a21; border: 1px solid #252b38; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 22px 7px 14px; border-radius: 6px; }}
QMenu::item:selected {{ background: #222839; }}
QMenu::separator {{ height: 1px; background: #252b38; margin: 5px 8px; }}
QTreeWidget {{ background: #12151b; border: 1px solid #1f2430; border-radius: 10px; outline: 0; }}
QTreeWidget::item {{ padding: 4px; }}
QHeaderView {{ background: transparent; }}
QSpinBox {{ background: #161a21; border: 1px solid #222734; border-radius: 8px; padding: 6px 8px; }}
QProgressBar {{ background: #1a1e27; border: none; border-radius: 4px; height: 8px; text-align: center; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #262c38; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QCheckBox::indicator {{ width: 16px; height: 16px; }}
#empty {{ color: #4f5668; font-size: 15px; }}
#hint {{ color: #3d4352; font-size: 12px; }}
"""

COLS = ["Название", "Размер", "Прогресс", "Статус", "Загрузка", "Отдача", "Осталось", "Сиды / пиры"]
FILTERS = [("all", "Все"), ("downloading", "Загружаются"), ("seeding", "Раздаются"),
           ("done", "Готово"), ("paused", "На паузе"), ("error", "Ошибки")]
STATE_COLOR = {"Загрузка": ACCENT, "Раздача": GREEN, "Готово": GREEN, "Пауза": MUTED,
               "Ошибка": RED, "Поиск пиров": AMBER, "Метаданные": AMBER, "Проверка": AMBER}


def app_icon():
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(ACCENT))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(4, 4, 56, 56, 16, 16)
    p.setPen(QColor("white"))
    path = QPainterPath()
    path.moveTo(16, 30); path.cubicTo(24, 20, 32, 40, 40, 30); path.cubicTo(44, 25, 47, 26, 48, 28)
    path2 = QPainterPath()
    path2.moveTo(16, 40); path2.cubicTo(24, 30, 32, 50, 40, 40); path2.cubicTo(44, 35, 47, 36, 48, 38)
    pen = p.pen(); pen.setWidth(5); pen.setCapStyle(Qt.RoundCap); p.setPen(pen); p.setBrush(Qt.NoBrush)
    p.drawPath(path); p.drawPath(path2)
    p.end()
    return QIcon(pm)


# --------------------------------------------------------------------------- model
class TorrentModel(QAbstractTableModel):
    def __init__(self, eng):
        super().__init__()
        self.eng = eng
        self.keys = []

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.keys)

    def columnCount(self, parent=QModelIndex()):
        return len(COLS)

    def headerData(self, s, o, role=Qt.DisplayRole):
        if o == Qt.Horizontal and role == Qt.DisplayRole:
            return COLS[s]
        if o == Qt.Horizontal and role == Qt.TextAlignmentRole:
            return int(Qt.AlignLeft | Qt.AlignVCenter) if s == 0 else int(Qt.AlignRight | Qt.AlignVCenter) if s in (1, 4, 5, 6, 7) else int(Qt.AlignLeft | Qt.AlignVCenter)

    def item(self, row):
        return self.eng.items.get(self.keys[row])

    def data(self, idx, role=Qt.DisplayRole):
        it = self.item(idx.row())
        if it is None:
            return None
        c = idx.column()
        if role == Qt.DisplayRole:
            return [it.name, human_size(it.size) if it.size else "", None, it.state,
                    human_speed(it.dl), human_speed(it.ul), human_eta(it.eta),
                    f"{it.seeds} / {it.peers}" if (it.seeds or it.peers) else ""][c]
        if role == Qt.UserRole:  # sort keys
            return [it.name.lower(), it.size, it.progress, it.state, it.dl, it.ul,
                    it.eta if it.eta else 1e18, it.seeds][c]
        if role == Qt.UserRole + 1:
            return it
        if role == Qt.ForegroundRole and c == 3:
            return QColor(STATE_COLOR.get(it.state, "#e7e9ee"))
        if role == Qt.ForegroundRole and c in (1, 6, 7):
            return QColor("#aab0bf")
        if role == Qt.ForegroundRole and c == 4 and it.dl:
            return QColor(ACCENT)
        if role == Qt.ForegroundRole and c == 5 and it.ul:
            return QColor(GREEN)
        if role == Qt.TextAlignmentRole:
            return int(Qt.AlignRight | Qt.AlignVCenter) if c in (1, 4, 5, 6, 7) else int(Qt.AlignLeft | Qt.AlignVCenter)
        if role == Qt.ToolTipRole and c == 0:
            return it.name + (f"\n{it.error}" if it.error else "")

    def sync(self):
        live = self.eng.items
        gone = [i for i, k in enumerate(self.keys) if k not in live]
        for i in reversed(gone):
            self.beginRemoveRows(QModelIndex(), i, i)
            del self.keys[i]
            self.endRemoveRows()
        new = [k for k in live if k not in self.keys]
        if new:
            self.beginInsertRows(QModelIndex(), len(self.keys), len(self.keys) + len(new) - 1)
            self.keys.extend(new)
            self.endInsertRows()
        if self.keys:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self.keys) - 1, len(COLS) - 1))


class FilterProxy(QSortFilterProxyModel):
    def __init__(self):
        super().__init__()
        self.group, self.text = "all", ""
        self.setSortRole(Qt.UserRole)

    def set(self, group=None, text=None):
        if group is not None:
            self.group = group
        if text is not None:
            self.text = text.lower()
        self.invalidateFilter()

    def filterAcceptsRow(self, row, parent):
        it = self.sourceModel().item(row)
        if it is None:
            return False
        if self.group != "all" and it.group != self.group:
            return False
        return self.text in it.name.lower()


class ProgressDelegate(QStyledItemDelegate):
    def paint(self, p, opt, idx):
        it = idx.data(Qt.UserRole + 1)
        if it is None:
            return
        if opt.state & QStyle.State_Selected:
            p.fillRect(opt.rect, QColor("#1a2030"))
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = opt.rect.adjusted(10, 0, -54, 0)
        bar = QRectF(r.x(), r.center().y() - 3, r.width(), 6)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#1c212b"))
        p.drawRoundedRect(bar, 3, 3)
        col = STATE_COLOR.get(it.state, ACCENT)
        if it.paused and it.progress < 1:
            col = MUTED
        p.setBrush(QColor(col))
        w = max(0.0, min(1.0, it.progress)) * bar.width()
        if w > 0:
            p.drawRoundedRect(QRectF(bar.x(), bar.y(), max(w, 6), bar.height()), 3, 3)
        p.setPen(QColor("#c9cdd8"))
        f = p.font(); f.setPointSizeF(9); p.setFont(f)
        txt = "100%" if it.progress >= 1 else f"{it.progress * 100:.1f}%"
        p.drawText(opt.rect.adjusted(0, 0, -8, 0), Qt.AlignRight | Qt.AlignVCenter, txt)
        p.restore()


# --------------------------------------------------------------------------- dialogs
class FolderRow(QWidget):
    def __init__(self, path):
        super().__init__()
        h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit(path)
        b = QPushButton("Обзор")
        b.clicked.connect(self.pick)
        h.addWidget(self.edit, 1); h.addWidget(b)

    def pick(self):
        d = QFileDialog.getExistingDirectory(self, "Папка для загрузки", self.edit.text())
        if d:
            self.edit.setText(d)

    def path(self):
        return self.edit.text().strip()


class AddTorrentDialog(QDialog):
    def __init__(self, parent, path, save_path):
        super().__init__(parent)
        self.setWindowTitle("Добавить торрент")
        self.resize(620, 480)
        self.ti = lt.torrent_info(path)
        v = QVBoxLayout(self); v.setContentsMargins(20, 18, 20, 18); v.setSpacing(12)
        t = QLabel(self.ti.name()); t.setStyleSheet("font-size:16px;font-weight:600"); t.setWordWrap(True)
        v.addWidget(t)
        info = QLabel(f"{human_size(self.ti.total_size())} · {self.ti.num_files()} файл(ов)")
        info.setStyleSheet(f"color:{MUTED}")
        v.addWidget(info)
        v.addWidget(QLabel("Сохранить в"))
        self.folder = FolderRow(save_path); v.addWidget(self.folder)
        self.tree = QTreeWidget(); self.tree.setHeaderLabels(["Файл", "Размер"])
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        fs = self.ti.files()
        for i in range(fs.num_files()):
            w = QTreeWidgetItem([fs.file_path(i), human_size(fs.file_size(i))])
            w.setCheckState(0, Qt.Checked); w.setData(0, Qt.UserRole, i)
            w.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
            self.tree.addTopLevelItem(w)
        v.addWidget(self.tree, 1)
        row = QHBoxLayout()
        for label, state in (("Выбрать все", Qt.Checked), ("Снять все", Qt.Unchecked)):
            b = QPushButton(label); b.setObjectName("ghost")
            b.clicked.connect(lambda _=False, s=state: [self.tree.topLevelItem(i).setCheckState(0, s)
                                                       for i in range(self.tree.topLevelItemCount())])
            row.addWidget(b)
        row.addStretch()
        ok = QPushButton("Скачать"); ok.setObjectName("primary"); ok.clicked.connect(self.accept)
        cancel = QPushButton("Отмена"); cancel.clicked.connect(self.reject)
        row.addWidget(cancel); row.addWidget(ok)
        v.addLayout(row)

    def priorities(self):
        return [4 if self.tree.topLevelItem(i).checkState(0) == Qt.Checked else 0
                for i in range(self.tree.topLevelItemCount())]


class MagnetDialog(QDialog):
    def __init__(self, parent, save_path, text=""):
        super().__init__(parent)
        self.setWindowTitle("Magnet-ссылка")
        self.resize(560, 200)
        v = QVBoxLayout(self); v.setContentsMargins(20, 18, 20, 18); v.setSpacing(10)
        v.addWidget(QLabel("Вставь magnet-ссылку"))
        self.edit = QLineEdit(text); self.edit.setPlaceholderText("magnet:?xt=urn:btih:…")
        v.addWidget(self.edit)
        v.addWidget(QLabel("Сохранить в"))
        self.folder = FolderRow(save_path); v.addWidget(self.folder)
        row = QHBoxLayout(); row.addStretch()
        c = QPushButton("Отмена"); c.clicked.connect(self.reject)
        ok = QPushButton("Скачать"); ok.setObjectName("primary"); ok.clicked.connect(self.accept)
        row.addWidget(c); row.addWidget(ok); v.addLayout(row)


class SettingsDialog(QDialog):
    def __init__(self, parent, cfg):
        super().__init__(parent)
        self.setWindowTitle("Настройки")
        self.resize(520, 260)
        v = QVBoxLayout(self); v.setContentsMargins(20, 18, 20, 18)
        f = QFormLayout(); f.setVerticalSpacing(12); f.setHorizontalSpacing(16)
        self.folder = FolderRow(cfg["save_path"])
        self.dl = QSpinBox(); self.dl.setRange(0, 10_000_000); self.dl.setSuffix(" КБ/с"); self.dl.setValue(cfg["dl_limit_kb"])
        self.dl.setSpecialValueText("без ограничений")
        self.ul = QSpinBox(); self.ul.setRange(0, 10_000_000); self.ul.setSuffix(" КБ/с"); self.ul.setValue(cfg["ul_limit_kb"])
        self.ul.setSpecialValueText("без ограничений")
        self.port = QSpinBox(); self.port.setRange(1024, 65535); self.port.setValue(cfg["port"])
        f.addRow("Папка загрузок", self.folder)
        f.addRow("Лимит загрузки", self.dl)
        f.addRow("Лимит отдачи", self.ul)
        f.addRow("Порт", self.port)
        v.addLayout(f); v.addStretch()
        row = QHBoxLayout(); row.addStretch()
        c = QPushButton("Отмена"); c.clicked.connect(self.reject)
        ok = QPushButton("Сохранить"); ok.setObjectName("primary"); ok.clicked.connect(self.accept)
        row.addWidget(c); row.addWidget(ok); v.addLayout(row)

    def values(self):
        return dict(save_path=self.folder.path(), dl_limit_kb=self.dl.value(),
                    ul_limit_kb=self.ul.value(), port=self.port.value())


class CreateSignals(QObject):
    progress = Signal(int, int)
    done = Signal(str, str)


class CreateDialog(QDialog):
    """Make a .torrent from a file or folder, then optionally start seeding it."""
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Создать торрент")
        self.resize(560, 280)
        self.src = ""
        v = QVBoxLayout(self); v.setContentsMargins(20, 18, 20, 18); v.setSpacing(10)
        row = QHBoxLayout()
        bf = QPushButton("Файл…"); bf.clicked.connect(self.pick_file)
        bd = QPushButton("Папка…"); bd.clicked.connect(self.pick_dir)
        row.addWidget(bf); row.addWidget(bd); row.addStretch()
        v.addLayout(row)
        self.lbl = QLabel("Выбери, что раздавать"); self.lbl.setStyleSheet(f"color:{MUTED}"); self.lbl.setWordWrap(True)
        v.addWidget(self.lbl)
        self.comment = QLineEdit(); self.comment.setPlaceholderText("Комментарий (необязательно)")
        v.addWidget(self.comment)
        self.seed = QCheckBox("Сразу начать раздачу"); self.seed.setChecked(True)
        v.addWidget(self.seed)
        self.bar = QProgressBar(); self.bar.setTextVisible(False); self.bar.hide()
        v.addWidget(self.bar)
        v.addStretch()
        row2 = QHBoxLayout(); row2.addStretch()
        c = QPushButton("Закрыть"); c.clicked.connect(self.reject)
        self.go = QPushButton("Создать"); self.go.setObjectName("primary"); self.go.clicked.connect(self.create)
        self.go.setEnabled(False)
        row2.addWidget(c); row2.addWidget(self.go); v.addLayout(row2)
        self.sig = CreateSignals()
        self.sig.progress.connect(lambda i, n: (self.bar.setMaximum(n), self.bar.setValue(i)))
        self.sig.done.connect(self.finished_ok)
        self.result_path = ""

    def _set(self, p):
        if p:
            self.src = p
            self.lbl.setText(p)
            self.lbl.setStyleSheet("")
            self.go.setEnabled(True)

    def pick_file(self):
        self._set(QFileDialog.getOpenFileName(self, "Файл для раздачи")[0])

    def pick_dir(self):
        self._set(QFileDialog.getExistingDirectory(self, "Папка для раздачи"))

    def create(self):
        name = os.path.basename(self.src.rstrip("/\\")) or "torrent"
        out, _ = QFileDialog.getSaveFileName(self, "Сохранить .torrent", name + ".torrent", "Torrent (*.torrent)")
        if not out:
            return
        self.go.setEnabled(False); self.bar.show()
        comment = self.comment.text()

        def work():
            try:
                engine.Engine.create_torrent(self.src, out, comment=comment,
                                             progress=lambda i, n: self.sig.progress.emit(i, n))
                self.sig.done.emit(out, "")
            except Exception as e:
                self.sig.done.emit("", str(e))
        threading.Thread(target=work, daemon=True).start()

    def finished_ok(self, out, err):
        if err:
            QMessageBox.warning(self, APP, f"Не получилось: {err}")
            self.go.setEnabled(True)
            return
        self.result_path = out
        self.accept()


# --------------------------------------------------------------------------- main window
class Main(QMainWindow):
    def __init__(self, eng, argv):
        super().__init__()
        self.eng = eng
        self.setWindowTitle(APP)
        self.setWindowIcon(app_icon())
        self.resize(1180, 680)
        self.setAcceptDrops(True)

        root = QWidget(); root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QHBoxLayout(root); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(0)

        # sidebar
        side = QFrame(); side.setObjectName("side"); side.setFixedWidth(210)
        sv = QVBoxLayout(side); sv.setContentsMargins(0, 0, 0, 0); sv.setSpacing(0)
        logo = QLabel(f"<span style='color:{ACCENT}'>●</span> {APP}"); logo.setObjectName("logo")
        sv.addWidget(logo)
        self.filters = QListWidget(); self.filters.setObjectName("filters")
        for key, label in FILTERS:
            w = QListWidgetItem(label); w.setData(Qt.UserRole, key); w.setData(Qt.UserRole + 1, label)
            self.filters.addItem(w)
        self.filters.setCurrentRow(0)
        self.filters.currentItemChanged.connect(lambda cur, _: cur and self.proxy.set(group=cur.data(Qt.UserRole)))
        sv.addWidget(self.filters, 1)
        bset = QPushButton("⚙  Настройки"); bset.setObjectName("ghost"); bset.clicked.connect(self.settings)
        bset.setStyleSheet("text-align:left; margin: 0 8px; padding: 8px 12px;")
        sv.addWidget(bset)
        credit = QLabel("Made by The_Histi"); credit.setObjectName("credit")
        sv.addWidget(credit)
        outer.addWidget(side)

        # main column
        col = QWidget(); cv = QVBoxLayout(col); cv.setContentsMargins(0, 0, 0, 0); cv.setSpacing(0)
        bar = QWidget(); bar.setObjectName("bar")
        bh = QHBoxLayout(bar); bh.setContentsMargins(18, 14, 18, 12); bh.setSpacing(8)
        b_add = QPushButton("＋  Торрент"); b_add.setObjectName("primary"); b_add.clicked.connect(self.open_files)
        b_mag = QPushButton("Magnet"); b_mag.clicked.connect(lambda: self.add_magnet())
        b_new = QPushButton("Создать"); b_new.clicked.connect(self.create)
        self.search = QLineEdit(); self.search.setPlaceholderText("Поиск"); self.search.setFixedWidth(260)
        self.search.textChanged.connect(lambda t: self.proxy.set(text=t))
        self.b_pause = QPushButton("Пауза"); self.b_pause.setObjectName("ghost"); self.b_pause.clicked.connect(self.toggle_selected)
        b_del = QPushButton("Удалить"); b_del.setObjectName("ghost"); b_del.clicked.connect(lambda: self.remove_selected(False))
        for w in (b_add, b_mag, b_new):
            bh.addWidget(w)
        bh.addSpacing(10); bh.addWidget(self.b_pause); bh.addWidget(b_del)
        bh.addStretch(); bh.addWidget(self.search)
        cv.addWidget(bar)

        self.model = TorrentModel(eng)
        self.proxy = FilterProxy(); self.proxy.setSourceModel(self.model)
        self.table = QTableView(); self.table.setModel(self.proxy)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.setShowGrid(False)
        self.table.setSortingEnabled(True)
        self.table.setItemDelegateForColumn(2, ProgressDelegate(self.table))
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.menu)
        self.table.doubleClicked.connect(lambda _: self.open_folder())
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.ElideMiddle)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        hh.setHighlightSections(False)
        for i, w in enumerate([0, 90, 190, 110, 100, 100, 90, 100]):
            if w:
                self.table.setColumnWidth(i, w)
        self.table.sortByColumn(-1, Qt.AscendingOrder)

        self.empty = QWidget()
        ev = QVBoxLayout(self.empty); ev.addStretch()
        e1 = QLabel("Перетащи сюда .torrent или нажми Ctrl+V с magnet-ссылкой"); e1.setObjectName("empty")
        e1.setAlignment(Qt.AlignCenter)
        e2 = QLabel("Ctrl+O — открыть файл   ·   Ctrl+N — создать торрент"); e2.setObjectName("hint")
        e2.setAlignment(Qt.AlignCenter)
        ev.addWidget(e1); ev.addWidget(e2); ev.addStretch()

        cv.addWidget(self.table, 1)
        cv.addWidget(self.empty, 1)
        self.status = QLabel(); self.status.setObjectName("status")
        cv.addWidget(self.status)
        outer.addWidget(col, 1)

        QShortcut(QKeySequence.Paste, self, activated=self.paste)
        QShortcut(QKeySequence.Open, self, activated=self.open_files)
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self.create)
        QShortcut(QKeySequence.Delete, self.table, activated=lambda: self.remove_selected(False))
        QShortcut(QKeySequence("Shift+Delete"), self.table, activated=lambda: self.remove_selected(True))
        QShortcut(QKeySequence("Space"), self.table, activated=self.toggle_selected)
        QShortcut(QKeySequence.SelectAll, self.table, activated=self.table.selectAll)

        eng.on_error = lambda msg: self.flash(f"Ошибка: {msg}")
        eng.on_finished = lambda key: self.flash(f"Готово: {eng.items[key].name}")
        self._flash, self._flash_left = "", 0

        self.timer = QTimer(self); self.timer.timeout.connect(self.refresh); self.timer.start(1000)
        QTimer.singleShot(150, self.refresh)
        for a in argv:
            QTimer.singleShot(300, lambda a=a: self.open_arg(a))
        self.refresh_empty()

    # ------------------------------------------------------------ refresh
    def refresh(self):
        self.eng.tick()
        self.model.sync()
        self.refresh_empty()
        counts = {k: 0 for k, _ in FILTERS}
        for it in self.eng.items.values():
            counts["all"] += 1
            counts[it.group] = counts.get(it.group, 0) + 1
        for i in range(self.filters.count()):
            w = self.filters.item(i)
            n = counts.get(w.data(Qt.UserRole), 0)
            w.setText(f"{w.data(Qt.UserRole + 1)}" + (f"   {n}" if n else ""))
        dl, ul = self.eng.totals()
        text = f"↓ {human_speed(dl) or '0 Б/с'}     ↑ {human_speed(ul) or '0 Б/с'}     ·     {len(self.eng.items)} торрент(ов)"
        if self._flash_left > 0:
            text += f"     ·     {self._flash}"
            self._flash_left -= 1
        self.status.setText(text)
        sel = self.selected()
        self.b_pause.setText("Продолжить" if sel and all(i.paused for i in sel) else "Пауза")
        active = [i for i in self.eng.items.values() if i.dl > 0 and i.progress < 1]
        self.setWindowTitle(f"{APP} — ↓ {human_speed(dl)}" if active else APP)

    def refresh_empty(self):
        e = not self.eng.items
        self.empty.setVisible(e)
        self.table.setVisible(not e)

    def flash(self, msg):
        self._flash, self._flash_left = msg, 6

    # ------------------------------------------------------------ adding
    def open_arg(self, a):
        if a.lower().startswith("magnet:"):
            self.eng.add_magnet(a)
        elif a.lower().endswith(".torrent") and os.path.isfile(a):
            self.add_torrent_file(a)

    def open_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Открыть торрент", "", "Torrent (*.torrent)")
        for f in files:
            self.add_torrent_file(f)

    def add_torrent_file(self, path):
        try:
            d = AddTorrentDialog(self, path, self.eng.cfg["save_path"])
        except Exception as e:
            QMessageBox.warning(self, APP, f"Не удалось открыть торрент:\n{e}")
            return
        if d.exec():
            pr = d.priorities()
            if not any(pr):
                return
            self.eng.add_file(path, d.folder.path(), pr)
            self.flash("Добавлено: " + d.ti.name())

    def add_magnet(self, text=""):
        d = MagnetDialog(self, self.eng.cfg["save_path"], text)
        if d.exec() and d.edit.text().strip():
            try:
                self.eng.add_magnet(d.edit.text(), d.folder.path())
            except Exception as e:
                QMessageBox.warning(self, APP, f"Неверная ссылка:\n{e}")

    def paste(self):
        t = QGuiApplication.clipboard().text().strip()
        if t.lower().startswith("magnet:"):
            self.add_magnet(t)
        elif t.lower().endswith(".torrent") and os.path.isfile(t):
            self.add_torrent_file(t)

    def dragEnterEvent(self, e):
        md = e.mimeData()
        if md.hasUrls() or (md.hasText() and md.text().strip().lower().startswith("magnet:")):
            e.acceptProposedAction()

    def dropEvent(self, e):
        md = e.mimeData()
        if md.hasUrls():
            for u in md.urls():
                p = u.toLocalFile()
                if p.lower().endswith(".torrent"):
                    self.add_torrent_file(p)
                elif u.toString().lower().startswith("magnet:"):
                    self.add_magnet(u.toString())
        elif md.hasText():
            self.add_magnet(md.text().strip())

    def create(self):
        d = CreateDialog(self)
        if d.exec() and d.result_path:
            if d.seed.isChecked():
                self.eng.add_file(d.result_path, os.path.dirname(os.path.abspath(d.src.rstrip("/\\"))))
            ti = lt.torrent_info(d.result_path)
            QGuiApplication.clipboard().setText(lt.make_magnet_uri(ti))
            self.flash("Торрент создан, magnet скопирован")

    # ------------------------------------------------------------ actions
    def selected(self):
        rows = {self.proxy.mapToSource(i).row() for i in self.table.selectionModel().selectedRows()}
        return [it for it in (self.model.item(r) for r in rows if r < len(self.model.keys)) if it]

    def toggle_selected(self):
        sel = self.selected()
        if not sel:
            return
        if all(i.paused for i in sel):
            for i in sel:
                self.eng.resume(i.key)
        else:
            for i in sel:
                self.eng.pause(i.key)
        QTimer.singleShot(200, self.refresh)

    def remove_selected(self, with_files):
        sel = self.selected()
        if not sel:
            return
        names = "\n".join("• " + i.name for i in sel[:6]) + ("\n…" if len(sel) > 6 else "")
        q = "Удалить торрент(ы) и скачанные файлы?" if with_files else "Убрать торрент(ы) из списка? Файлы останутся."
        if QMessageBox.question(self, APP, f"{q}\n\n{names}") != QMessageBox.Yes:
            return
        for i in sel:
            self.eng.remove(i.key, with_files)
        self.refresh()

    def open_folder(self):
        sel = self.selected()
        if sel:
            it = sel[0]
            p = os.path.join(it.save_path, it.name)
            target = p if os.path.exists(p) else it.save_path
            if os.path.isfile(target):
                os.system(f'explorer /select,"{os.path.normpath(target)}"')
            else:
                QDesktopServices.openUrl(QUrl.fromLocalFile(target))

    def files_dialog(self, it):
        d = QDialog(self); d.setWindowTitle("Файлы — " + it.name); d.resize(640, 460)
        v = QVBoxLayout(d); v.setContentsMargins(18, 16, 18, 16)
        tree = QTreeWidget(); tree.setHeaderLabels(["Файл", "Размер", "Готово"])
        tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        for idx, (path, size, done, prio) in enumerate(self.eng.files(it.key)):
            w = QTreeWidgetItem([path, human_size(size), f"{done / size * 100:.0f}%" if size else ""])
            w.setCheckState(0, Qt.Checked if prio else Qt.Unchecked)
            w.setData(0, Qt.UserRole, idx)
            tree.addTopLevelItem(w)
        if tree.topLevelItemCount() == 0:
            tree.addTopLevelItem(QTreeWidgetItem(["Список файлов появится после получения метаданных"]))
        tree.itemChanged.connect(lambda w, c: c == 0 and w.data(0, Qt.UserRole) is not None and
                                 self.eng.set_file_priority(it.key, w.data(0, Qt.UserRole), w.checkState(0) == Qt.Checked))
        v.addWidget(tree)
        b = QPushButton("Готово"); b.setObjectName("primary"); b.clicked.connect(d.accept)
        h = QHBoxLayout(); h.addStretch(); h.addWidget(b); v.addLayout(h)
        d.exec()

    def menu(self, pos):
        sel = self.selected()
        if not sel:
            return
        m = QMenu(self)
        paused = all(i.paused for i in sel)
        m.addAction("Продолжить" if paused else "Пауза", self.toggle_selected)
        m.addAction("Открыть папку", self.open_folder)
        if len(sel) == 1:
            m.addAction("Файлы…", lambda: self.files_dialog(sel[0]))
            m.addAction("Скопировать magnet", lambda: (QGuiApplication.clipboard().setText(self.eng.magnet(sel[0].key)),
                                                       self.flash("Magnet скопирован")))
        m.addSeparator()
        m.addAction("Убрать из списка", lambda: self.remove_selected(False))
        a = m.addAction("Удалить вместе с файлами", lambda: self.remove_selected(True))
        a.setFont(QFont(a.font().family(), -1, QFont.DemiBold))
        m.exec(self.table.viewport().mapToGlobal(pos))

    def settings(self):
        d = SettingsDialog(self, self.eng.cfg)
        if d.exec():
            self.eng.save_config(**d.values())
            self.flash("Настройки сохранены")

    def closeEvent(self, e):
        self.timer.stop()
        self.status.setText("Сохраняю состояние…")
        QApplication.processEvents()
        self.eng.shutdown()
        e.accept()


def main():
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("TheHisti.Tide")
    app = QApplication(sys.argv)
    app.setApplicationName(APP)
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    eng = engine.Engine()
    w = Main(eng, sys.argv[1:])
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
