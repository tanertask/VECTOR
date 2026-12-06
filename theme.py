"""Koyu tema: tüm renkler burada. Diğer dosyalar renkleri buradan alır."""
from __future__ import annotations
from PySide6.QtGui import QColor, QPalette

TOKENS = {
    "canvas": "#24272C",        # çalışma alanı (antrasit)
    "grid": "#343840",          # ızgara çizgileri
    "panel": "#1B1D21",         # menü, şerit, paneller
    "border": "#2F333B",        # kenarlık ve ayırıcılar
    "text": "#B8BDC6",          # ana metin (gri)
    "text2": "#8A909B",         # ikincil metin (koyu gri)
    "text_bright": "#FFFFFF",   # seçili öğe, düğme yazısı
    "accent": "#1A73E8",        # imleç, yakalama, aktif düğme, normal çizgi
    "accent2": "#4285F4",       # aktif kenarlık, ölçü ve önizleme
    "sel": "#FF2A4D",           # seçili çizgi: kırmızı neon
    "hover": "#4285F4",
    "final": "#F3F4F6",         # son hal önizlemesi
}

_QSS = """
QMainWindow, QWidget { background: %(panel)s; color: %(text)s; }
QGraphicsView { background: %(canvas)s; border: none; }
QScrollArea { background: %(panel)s; border: none; }
QMenuBar { background: %(panel)s; color: %(text)s; border-bottom: 1px solid %(border)s; }
QMenuBar::item { background: transparent; padding: 4px 8px; }
QMenuBar::item:selected { background: %(accent)s; color: %(text_bright)s; }
QMenu { background: %(panel)s; color: %(text)s; border: 1px solid %(border)s; }
QMenu::item:selected { background: %(accent)s; color: %(text_bright)s; }
QToolBar { background: %(panel)s; border: none; spacing: 2px; padding: 2px; }
QToolButton { color: %(text)s; background: transparent; border: 1px solid transparent; border-radius: 4px; padding: 3px; }
QToolButton:hover { background: %(border)s; }
QToolButton:checked, QToolButton:pressed { background: %(accent)s; color: %(text_bright)s; border: 1px solid %(accent2)s; }
QToolButton:disabled { color: #5C626D; }
QDockWidget { color: %(text)s; }
QDockWidget::title { background: %(panel)s; padding: 4px; border-bottom: 1px solid %(border)s; color: %(text)s; }
QTabWidget::pane { border: 1px solid %(border)s; background: %(panel)s; }
QTabBar::tab { background: %(panel)s; color: %(text2)s; padding: 5px 10px; border-bottom: 2px solid transparent; }
QTabBar::tab:selected { color: %(text_bright)s; border-bottom: 2px solid %(accent)s; }
QGroupBox { border: 1px solid %(border)s; border-radius: 6px; margin-top: 10px; padding-top: 8px; color: %(text)s; }
QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 4px; color: %(text)s; }
QPushButton { background: %(border)s; color: %(text_bright)s; border: 1px solid %(border)s; border-radius: 4px; padding: 5px 10px; }
QPushButton:hover { background: #3A3F48; }
QPushButton:disabled { color: #5C626D; }
QLineEdit, QDoubleSpinBox, QSpinBox, QComboBox, QPlainTextEdit, QTextEdit {
  background: %(canvas)s; color: %(text_bright)s; border: 1px solid %(border)s; border-radius: 3px; padding: 2px;
  selection-background-color: %(accent)s; }
QComboBox QAbstractItemView { background: %(canvas)s; color: %(text_bright)s; selection-background-color: %(accent)s; }
QCheckBox, QRadioButton, QLabel { color: %(text)s; }
QStatusBar { background: %(panel)s; color: %(text2)s; border-top: 1px solid %(border)s; }
QStatusBar QLabel { color: %(text2)s; }
QProgressBar { background: %(canvas)s; border: 1px solid %(border)s; color: %(text)s; }
QProgressBar::chunk { background: %(accent)s; }
QScrollBar:vertical { background: %(panel)s; width: 10px; }
QScrollBar:horizontal { background: %(panel)s; height: 10px; }
QScrollBar::handle:vertical, QScrollBar::handle:horizontal { background: %(border)s; border-radius: 4px; min-height: 20px; min-width: 20px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
  width: 16px; background: %(border)s; border-left: 1px solid %(border)s; }
QSpinBox::up-button:hover, QSpinBox::down-button:hover, QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover { background: #3A3F48; }
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { width: 0; height: 0; border-left: 4px solid transparent; border-right: 4px solid transparent; border-bottom: 5px solid %(text)s; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { width: 0; height: 0; border-left: 4px solid transparent; border-right: 4px solid transparent; border-top: 5px solid %(text)s; }
QMessageBox, QInputDialog { background: %(panel)s; }
QToolTip { background: %(border)s; color: %(text_bright)s; border: 1px solid %(border)s; }
"""


def apply_theme(app) -> None:
    pal = QPalette()
    T = TOKENS
    pal.setColor(QPalette.Window, QColor(T["panel"]))
    pal.setColor(QPalette.WindowText, QColor(T["text"]))
    pal.setColor(QPalette.Base, QColor(T["canvas"]))
    pal.setColor(QPalette.AlternateBase, QColor(T["panel"]))
    pal.setColor(QPalette.Text, QColor(T["text_bright"]))
    pal.setColor(QPalette.Button, QColor(T["border"]))
    pal.setColor(QPalette.ButtonText, QColor(T["text"]))
    pal.setColor(QPalette.Highlight, QColor(T["accent"]))
    pal.setColor(QPalette.HighlightedText, QColor(T["text_bright"]))
    pal.setColor(QPalette.ToolTipBase, QColor(T["border"]))
    pal.setColor(QPalette.ToolTipText, QColor(T["text_bright"]))
    app.setPalette(pal)
    app.setStyleSheet(_QSS % T)
