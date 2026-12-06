"""ARI CNC VECTOR şerit (ribbon) arayüzü.

- Sekmeler ve komut grupları. Her komut SPEC içinde yalnızca bir kez yer alır.
- Grup başlığındaki tutamaçtan sürükleyerek grupları yer değiştirirsiniz: aynı sekmede
  sırası değişir, bir sekme düğmesinin üstüne bırakınca o sekmeye taşınır.
- Düzen Ayarlar'a kaydedilir. Pencere > Düzeni Sıfırla ile varsayılana döner.
- Henüz yazılmamış komutlar devre dışı ve "yakında" ipucu ile görünür.
"""
from __future__ import annotations
import json
import os
from PySide6.QtCore import Qt, QByteArray, QMimeData, QRectF, QSize, Signal
from PySide6.QtGui import QAction, QDrag, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QButtonGroup, QDockWidget, QFrame, QHBoxLayout, QLabel, QPushButton,
                               QSizePolicy, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

MIME = "application/x-ari-group"
KEY = "ribbon_layout"
ICON_DIR = os.path.join(os.path.dirname(__file__), "icons")
_icon_cache: dict = {}

# (sekme, [(grup_kimliği, grup_başlığı, [(komut_adı, simge, eylem_özniteliği)])])
# eylem_özniteliği: window üzerindeki QAction adı, "dock:<nesne_adı>" paneli aç/kapat, None = yakında
SPEC = [
    ("Dosya", [
        ("g_dosya", "Dosya", [
            ("Yeni Proje", "file-plus", "act_new"),
            ("Proje Aç", "folder-open", "act_open_proj"),
            ("Kaydet", "device-floppy", "act_save"),
            ("Farklı Kaydet", "file-export", "act_save_as"),
            ("Görsel Aç", "photo", "act_open"),
            ("DXF Aç", "file-import", "act_dxf_in"),
            ("DXF Kaydet", "file-code", "act_dxf"),
            ("Çıkış", "logout", "act_exit"),
        ]),
    ]),
    ("Düzenle", [
        ("g_gecmis", "Geçmiş", [
            ("Geri Al", "arrow-back-up", "act_undo"),
            ("Yinele", "arrow-forward-up", "act_redo"),
        ]),
        ("g_secim_yard", "Seçim yardımcıları", [
            ("Tümünü Seç", "select-all", "act_selall"),
            ("Seçimi Tersle", "arrows-exchange", "act_invert"),
            ("Kısa Parça Sil", "filter-x", "act_short"),
            ("Çift Çizgiler", "copy-check", "act_doubles"),
            ("Otomatik Temizle", "sparkles", "act_clean"),
        ]),
    ]),
    ("Çizim", [
        ("g_secim", "Seçim araçları", [
            ("Seç", "pointer", "act_select"),
            ("Düğüm", "vector-spline", "act_node"),
        ]),
        ("g_cizim", "Çizim", [
            ("Çizgi", "line", "act_line"),
            ("Polyline", "vector", "act_poly"),
            ("Daire", "circle", "act_circle"),
            ("Dikdörtgen", "rectangle", "act_rect"),
            ("Yay", "circle-half-2", "act_arc"),
            ("Elips", "oval", "act_ellipse"),
            ("Yatay", "separator-horizontal", "act_hline"),
            ("Dikey", "separator-vertical", "act_vline"),
            ("Çokgen", "polygon", "act_polygon"),
            ("Catline", "route", "act_catline"),
        ]),
    ]),
    ("Görünüm", [
        ("g_kamera", "Kamera", [
            ("Sığdır", "zoom-scan", "act_fit"),
            ("Yakınlaştır", "zoom-in", "act_zin"),
            ("Uzaklaştır", "zoom-out", "act_zout"),
            ("Kaydır", "hand-move", "act_pan"),
        ]),
        ("g_gorunum", "Görünüm", [
            ("Cetvel", "ruler", "act_rulers"),
            ("Izgara", "grid-dots", "act_grid"),
            ("Yakala", "magnet", "act_snap"),
            ("Arka Plan", "eye", "act_bg"),
            ("Son Hal", "eye-check", "act_final"),
            ("Ölçü", "ruler-measure", "act_measure"),
            ("OSNAP", "target", "act_osnap"),
            ("Kılavuz", "crosshair", "act_guides"),
            ("Kılavuzları sil", "eraser", "act_guide_clear"),
        ]),
    ]),
    ("Düzenleme (Modify)", [
        ("g_modify", "Düzenleme", [
            ("Taşı", "arrows-move", "act_move"),
            ("Kopyala", "copy", "act_copy"),
            ("Döndür", "rotate", "act_rotate"),
            ("Ölçekle", "arrows-diagonal", "act_scale"),
            ("Ayna", "flip-horizontal", "act_mirror"),
            ("Kırp", "scissors", "act_trim"),
            ("Uzat", "arrow-bar-to-right", "act_extend"),
            ("Öteleme", "layers-linked", "act_offset"),
            ("Yuvarla", "vector-bezier-2", "act_fillet"),
            ("Pah", "vector-triangle", "act_chamfer"),
            ("Dizi", "layout-grid", "act_array"),
            ("Esnet", "arrows-horizontal", "act_stretch"),
            ("Böl", "cut", "act_split"),
            ("Kesme Kenarı", "ruler-2", "act_cut_edges"),
            ("Birleştir", "git-merge", "act_merge"),
            ("Patlat", "git-branch", "act_explode"),
            ("Sil", "trash", "act_delete"),
        ]),
    ]),
    ("Kontur", [
        ("g_kontur", "Kontur", [
            ("Kapat", "circle-dashed", "act_close"),
            ("Aç", "circle-dotted", "act_openseg"),
            ("Eğriye Çevir", "vector-bezier", "act_to_curve"),
            ("Çizgiye Çevir", "line-dashed", "act_to_poly"),
            ("Düğüm Sil", "point-off", "act_nodedel"),
            ("Yumuşat", "wave-sine", "act_smooth"),
            ("Sadeleştir", "minus-vertical", "act_simplify"),
        ]),
    ]),
    ("Vektörleştirme", [
        ("g_vek", "Vektörleştirme", [
            ("Vektörleştir", "wand", "act_vec"),
            ("Modları Karşılaştır", "columns-2", "act_cmp"),
        ]),
    ]),
    ("CNC", [
        ("g_cnc", "CNC", [
            ("CNC Kontrolü", "shield-check", "act_cnc"),
        ]),
    ]),
    ("Pencere", [
        ("g_pencere", "Pencere", [
            ("Ayarlar Paneli", "layout-sidebar", "dock:dock_ayarlar"),
            ("Rapor Paneli", "layout-sidebar", "dock:dock_rapor"),
            ("Düzeni Sıfırla", "refresh", "act_reset_layout"),
        ]),
        ("g_yardim", "Yardım", [
            ("Kısayollar", "keyboard", "act_shortcuts"),
            ("Hakkında", "info-circle", "act_about"),
        ]),
    ]),
]


def theme_icon_color() -> str:
    """Simge rengi: uygulamanın yazı rengi (koyu temada açık, açık temada koyu)."""
    from PySide6.QtGui import QPalette
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        return "#1f1f1f"
    return app.palette().color(QPalette.ButtonText).name()


def icon(name: str, color: str | None = None, size: int = 18) -> QIcon:
    if color is None:
        color = theme_icon_color()
    key = (name, color, size)
    if key in _icon_cache:
        return _icon_cache[key]
    path = os.path.join(ICON_DIR, name + ".svg")
    if not os.path.exists(path):
        return QIcon()
    with open(path, encoding="utf-8") as f:
        svg = f.read().replace("currentColor", color)
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    QSvgRenderer(QByteArray(svg.encode("utf-8"))).render(p, QRectF(0, 0, size * 2, size * 2))
    p.end()
    ic = QIcon(pm)
    _icon_cache[key] = ic
    return ic


class TabButton(QPushButton):
    def __init__(self, ribbon, tab_name):
        super().__init__(tab_name)
        self.ribbon, self.tab_name = ribbon, tab_name
        self.setCheckable(True)
        self.setFlat(True)
        self.setAcceptDrops(True)
        self.setStyleSheet(
            "QPushButton{border:none;padding:3px 10px;color:#555555;font-size:11px;}"
            "QPushButton:checked{color:#185FA5;font-weight:500;border-bottom:2px solid #378ADD;}")

    def dragEnterEvent(self, ev):
        ev.acceptProposedAction() if ev.mimeData().hasFormat(MIME) else ev.ignore()

    def dragMoveEvent(self, ev):
        ev.acceptProposedAction() if ev.mimeData().hasFormat(MIME) else ev.ignore()

    def dropEvent(self, ev):
        gid = bytes(ev.mimeData().data(MIME)).decode("utf-8")
        self.ribbon.move_group(gid, self.tab_name)
        self.click()
        ev.acceptProposedAction()


class TabPage(QWidget):
    def __init__(self, ribbon, tab_name):
        super().__init__()
        self.ribbon, self.tab_name = ribbon, tab_name
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 4, 6, 4)
        lay.setSpacing(8)
        lay.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        lay.addStretch(1)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, ev):
        ev.acceptProposedAction() if ev.mimeData().hasFormat(MIME) else ev.ignore()

    def dragMoveEvent(self, ev):
        ev.acceptProposedAction() if ev.mimeData().hasFormat(MIME) else ev.ignore()

    def dropEvent(self, ev):
        gid = bytes(ev.mimeData().data(MIME)).decode("utf-8")
        self.ribbon.move_group(gid, self.tab_name, ev.position().toPoint().x())
        ev.acceptProposedAction()


class GroupWidget(QFrame):
    def __init__(self, ribbon, gid, title, buttons):
        super().__init__()
        self.ribbon, self.gid = ribbon, gid
        self.setObjectName("ribbonGroup")
        self.setStyleSheet("#ribbonGroup{border:0.5px solid #c8c8c8;border-radius:6px;background:transparent;}")
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        v = QVBoxLayout(self)
        v.setContentsMargins(4, 2, 4, 3)
        v.setSpacing(2)
        self.header = QWidget()
        h = QHBoxLayout(self.header)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(3)
        grip = QLabel()
        grip.setPixmap(icon("grip-vertical", "#999999", 10).pixmap(QSize(10, 10)))
        grip.setToolTip("Grubu sürükleyerek yer değiştirin")
        ttl = QLabel(title)
        ttl.setStyleSheet("color:#777777;font-size:10px;")
        h.addWidget(grip)
        h.addWidget(ttl)
        h.addStretch(1)
        v.addWidget(self.header)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        for b in buttons:
            row.addWidget(b)
        v.addLayout(row)
        self._start = None

    def mousePressEvent(self, ev):
        pos = ev.position().toPoint()
        if ev.button() == Qt.LeftButton and self.header.geometry().contains(pos):
            self._start = pos
        super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev):
        if self._start is not None and (ev.position().toPoint() - self._start).manhattanLength() > 8:
            self._start = None
            drag = QDrag(self)
            md = QMimeData()
            md.setData(MIME, self.gid.encode("utf-8"))
            drag.setMimeData(md)
            drag.exec(Qt.MoveAction)
            return
        super().mouseMoveEvent(ev)

    def mouseReleaseEvent(self, ev):
        self._start = None
        super().mouseReleaseEvent(ev)


class Ribbon(QWidget):
    layoutChanged = Signal()

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.groups: dict[str, GroupWidget] = {}
        self.pages: dict[str, TabPage] = {}
        self.planned: dict[str, QAction] = {}
        self.default: list[tuple[str, str]] = []
        v = QVBoxLayout(self)
        v.setContentsMargins(4, 2, 4, 2)
        v.setSpacing(0)
        bar = QHBoxLayout()
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(2)
        self.tab_btns: dict[str, TabButton] = {}
        self.tab_group = QButtonGroup(self)
        self.tab_group.setExclusive(True)
        self.stack = QStackedWidget()
        for tab_name, groups in SPEC:
            page = TabPage(self, tab_name)
            self.pages[tab_name] = page
            self.stack.addWidget(page)
            btn = TabButton(self, tab_name)
            self.tab_group.addButton(btn)
            self.tab_btns[tab_name] = btn
            bar.addWidget(btn)
            btn.clicked.connect(lambda _=False, p=page: self.stack.setCurrentWidget(p))
            for gid, title, items in groups:
                btns = [self._button(*it) for it in items]
                self.groups[gid] = GroupWidget(self, gid, title, btns)
                self.default.append((gid, tab_name))
        bar.addStretch(1)
        bar_w = QWidget()
        bar_w.setLayout(bar)
        v.addWidget(bar_w)
        v.addWidget(self.stack)
        self.tab_btns[SPEC[0][0]].setChecked(True)
        self.stack.setCurrentIndex(0)
        self.reset_groups()
        self.setStyleSheet("Ribbon{background:#f7f7f5;}")

    def _action(self, text, icon_name, attr):
        act = None
        if attr:
            if attr.startswith("dock:"):
                d = self.win.findChild(QDockWidget, attr[5:])
                act = d.toggleViewAction() if d is not None else None
            else:
                act = getattr(self.win, attr, None)
        if act is None:
            act = self.planned.get(text)
            if act is None:
                act = QAction(text, self)
                act.setEnabled(False)
                act.setToolTip(f"{text}: henüz yazılmadı (yakında)")
                self.planned[text] = act
        act.setIcon(icon(icon_name))
        if act not in self.win.actions():
            self.win.addAction(act)
        return act

    def _button(self, text, icon_name, attr):
        b = QToolButton()
        b.setDefaultAction(self._action(text, icon_name, attr))
        if attr == "act_measure" and getattr(self.win, "measure_menu", None) is not None:
            b.setMenu(self.win.measure_menu)
            b.setPopupMode(QToolButton.MenuButtonPopup)
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        b.setIconSize(QSize(18, 18))
        b.setAutoRaise(True)
        b.setMinimumWidth(46)
        f = b.font()
        f.setPointSizeF(7.5)
        b.setFont(f)
        return b

    def _place(self, gid, tab, x=None):
        g = self.groups[gid]
        page = self.pages[tab]
        old = g.parentWidget()
        if old is not None and old.layout() is not None:
            old.layout().removeWidget(g)
        lay = page.layout()
        n = lay.count() - 1          # son öğe esnek boşluk
        idx = n
        if x is not None:
            idx = 0
            for i in range(n):
                w = lay.itemAt(i).widget()
                if w is not None and w.geometry().center().x() < x:
                    idx = i + 1
        lay.insertWidget(idx, g)
        g.show()

    def move_group(self, gid, tab, x=None):
        if gid not in self.groups or tab not in self.pages:
            return
        self._place(gid, tab, x)
        self.layoutChanged.emit()

    def reset_groups(self):
        for gid, tab in self.default:
            self._place(gid, tab)

    def layout_map(self) -> dict:
        out = {}
        for tab, page in self.pages.items():
            lay = page.layout()
            out[tab] = [lay.itemAt(i).widget().gid for i in range(lay.count() - 1)
                        if lay.itemAt(i).widget() is not None]
        return out

    def save(self):
        self.win.settings.setValue(KEY, json.dumps(self.layout_map(), ensure_ascii=False))

    def restore(self):
        raw = self.win.settings.value(KEY)
        if not raw:
            return
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            return
        placed = set()
        for tab, gids in data.items():
            if tab not in self.pages:
                continue
            for gid in gids:
                if gid in self.groups and gid not in placed:
                    self._place(gid, tab)
                    placed.add(gid)
        for gid, tab in self.default:
            if gid not in placed:
                self._place(gid, tab)

    def reset(self):
        # Sinyal yayılmadan yerleştir, sonra kaydı sil (aksi halde kayıt yeniden yazılır)
        self.reset_groups()
        self.win.settings.remove(KEY)
