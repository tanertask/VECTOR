"""Menü çubuğu ve komut şeritleri (AutoCAD / SketchUp benzeri).

- Üstte menü çubuğu. Her menü başlığı, kendi komut şeritlerinin görünürlüğünü açıp kapatır.
- Komut şeritleri sürüklenebilir ve yüzebilir; yerleri Ayarlar'a kaydedilir.
- Her komut yalnızca bir şeritte bulunur (şerit tanımı ribbon.SPEC'ten gelir).
"""
from __future__ import annotations
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QDockWidget, QToolBar
from .ribbon import SPEC, icon

# Yeni satıra geçilecek şeritler
ROW_BREAK_BEFORE = ("g_gorunum", "g_modify")

# Menü başlığı -> o menünün açıp kapattığı şeritler
MENU_ORDER = ["Dosya", "Düzenle", "Görünüm", "Kamera", "Çizim", "Analiz",
              "Düzenleme komutları", "Pencere", "Yardım"]
MENU_STRIPS = {
    "Dosya": ["g_dosya"],
    "Düzenle": ["g_gecmis", "g_secim_yard"],
    "Görünüm": ["g_gorunum"],
    "Kamera": ["g_kamera"],
    "Çizim": ["g_secim", "g_cizim"],
    "Analiz": ["g_vek", "g_cnc"],
    "Düzenleme komutları": ["g_modify", "g_kontur"],
    "Pencere": ["g_pencere"],
    "Yardım": ["g_yardim"],
}
MENU_DOCKS = {"Pencere": ["dock_ayarlar", "dock_rapor"]}


def _action(win, text, icon_name, attr, planned):
    act = None
    if attr:
        if attr.startswith("dock:"):
            d = win.findChild(QDockWidget, attr[5:])
            act = d.toggleViewAction() if d is not None else None
        else:
            act = getattr(win, attr, None)
    if act is None:
        act = planned.get(text)
        if act is None:
            act = QAction(text, win)
            act.setEnabled(False)
            act.setToolTip(f"{text}: henüz yazılmadı (yakında)")
            planned[text] = act
    act.setIcon(icon(icon_name))
    if act not in win.actions():
        win.addAction(act)
    return act


def _style(tb):
    tb.setMovable(True)
    tb.setFloatable(True)
    tb.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
    tb.setIconSize(QSize(18, 18))
    f = tb.font()
    f.setPointSizeF(7.5)
    tb.setFont(f)


def build_strips(win):
    """Her grup için bir şerit oluşturur ve pencereye ekler. win.strip_bars: gid -> QToolBar."""
    win.strip_bars = {}
    planned = {}
    for _tab, groups in SPEC:
        for gid, title, items in groups:
            if gid in ROW_BREAK_BEFORE:
                win.addToolBarBreak(Qt.TopToolBarArea)
            tb = QToolBar(title)
            tb.setObjectName(gid)
            _style(tb)
            for text, icon_name, attr in items:
                tb.addAction(_action(win, text, icon_name, attr, planned))
            win.addToolBar(Qt.TopToolBarArea, tb)
            win.strip_bars[gid] = tb
    return win.strip_bars


def reset_strips(win):
    """Şeritleri varsayılan sıra ve satırlara döndürür."""
    for tb in win.strip_bars.values():
        if tb.isFloating():
            tb.setFloating(False)
        win.removeToolBar(tb)
    for gid, tb in win.strip_bars.items():
        if gid in ROW_BREAK_BEFORE:
            win.addToolBarBreak(Qt.TopToolBarArea)
        win.addToolBar(Qt.TopToolBarArea, tb)
        tb.show()


def build_menus(win):
    """Menü çubuğu: her başlık ilgili şeritlerin görünürlüğünü yönetir."""
    mb = win.menuBar()
    for title in MENU_ORDER:
        m = mb.addMenu(title)
        for gid in MENU_STRIPS.get(title, []):
            m.addAction(win.strip_bars[gid].toggleViewAction())
        for dock_name in MENU_DOCKS.get(title, []):
            d = win.findChild(QDockWidget, dock_name)
            if d is not None:
                m.addAction(d.toggleViewAction())
    return mb
