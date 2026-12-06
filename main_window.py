from __future__ import annotations
import os
from dataclasses import replace
import numpy as np
from PySide6.QtCore import Qt, QSettings, QTimer
from PySide6.QtGui import QAction, QKeySequence, QPixmap, QImage, QActionGroup
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel, QPushButton,
                               QRadioButton, QDoubleSpinBox, QSpinBox, QCheckBox, QComboBox, QFileDialog,
                               QMessageBox, QToolBar, QDockWidget, QListWidget, QListWidgetItem, QPlainTextEdit,
                               QScrollArea, QStatusBar, QProgressBar, QFormLayout, QButtonGroup, QApplication,
                               QSlider)

from .. import APP_NAME, APP_VERSION
from ..model import Document, Entity
from ..imageio import load_image, SUPPORTED
from ..pipeline import Params
from .. import edit_ops, cleanup, cnc_check
from ..dxf_export import export_dxf, verify_dxf, default_name, unique_path
from .view import VectorView
from .worker import VectorizeThread, MultiThread
from .compare import CompareDialog
from .rulers import Ruler
from .ribbon import Ribbon
from .strips import build_strips, build_menus, reset_strips
from ..dxf_import import import_dxf
from PySide6.QtWidgets import QTabWidget
from PySide6.QtWidgets import QMenu
from .. import shapes
from .. import transform as T
from .. import trim_ops as X
from .. import edit_ops
from ..model import new_uid
from .. import project_io
from .. import bezier_engine
import math
from PySide6.QtWidgets import QInputDialog, QFrame, QGridLayout


def dsb(lo, hi, val, step, dec=2, suffix=""):
    w = QDoubleSpinBox()
    w.setRange(lo, hi)
    w.setValue(val)
    w.setSingleStep(step)
    w.setDecimals(dec)
    if suffix:
        w.setSuffix(suffix)
    return w


class MainWindow(QMainWindow):
    project_path = ""
    ROW_BREAK_BEFORE = ("tb_edit", "tb_view")   # şeritler bu noktalarda yeni satıra geçer
    SPIN_KEYS = ["sp_w", "sp_h", "sp_m", "sp_tol", "sp_smooth", "sp_minlen", "sp_spur", "sp_speck",
                 "sp_close", "sp_tool", "sp_dbl", "sp_thr", "sp_grid"]
    CHECK_KEYS = ["ck_inv", "ck_frame", "ck_spline", "ck_lazer"]
    _node_panel_busy = False
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION} — Görselden CNC DXF hazırlama")
        self.resize(1480, 900)
        self.setAcceptDrops(True)
        self.doc = Document()
        self.prep = None
        self.img_path = ""
        self.thread = None
        self.last_result = None
        self.report = None
        self.settings = QSettings("ARI", "ARI_CNC_VECTOR")
        self.last_dir = self.settings.value("last_dir", os.path.expanduser("~"))
        self.view = VectorView(self.doc)
        self.view.setFrameShape(QFrame.NoFrame)
        self.ruler_h = Ruler(self.view, True)
        self.ruler_v = Ruler(self.view, False)
        self.corner = QWidget()
        self.corner.setFixedSize(Ruler.THICK, Ruler.THICK)
        self.corner.setStyleSheet("background:#1B1D21")
        self.view.viewChanged.connect(lambda: self.ruler_h.update())
        self.view.viewChanged.connect(lambda: self.ruler_v.update())
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(0)
        grid.addWidget(self.corner, 0, 0)
        grid.addWidget(self.ruler_h, 0, 1)
        grid.addWidget(self.ruler_v, 1, 0)
        grid.addWidget(self.view, 1, 1)
        wrap = QWidget()
        wrap.setLayout(grid)
        self.setCentralWidget(wrap)
        self._build_panel()
        self._build_toolbar()
        self._build_report_dock()
        build_strips(self)
        build_menus(self)
        self._restore_layout()
        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.progress = QProgressBar()
        self.progress.setMaximumWidth(160)
        self.progress.setRange(0, 0)
        self.progress.hide()
        self.status.addPermanentWidget(self.progress)
        self.sel_label = QLabel("Seçili: 0")
        self.status.addPermanentWidget(self.sel_label)
        self.lbl_hist = QLabel("")   # durum çubuğunda değil; geri al bilgisi ipucunda da gösterilir
        self.lbl_xy = QLabel("X: 0.0   Y: 0.0 mm")
        self.lbl_zoom = QLabel("")
        self.lbl_ws = QLabel("")
        self.lbl_grid = QLabel("")
        for w_ in (self.lbl_ws, self.lbl_zoom, self.lbl_xy):
            self.status.addPermanentWidget(w_)
        self.view.selectionUidsChanged.connect(self._on_selection)
        self.view.splitRequested.connect(self.do_split)
        self.view.polylineFinished.connect(self.add_polyline)
        self.view.shapeFinished.connect(self.add_shape)
        self.view.toolExit.connect(self._exit_to_select)
        self.view.filesDropped.connect(self.open_paths)
        self.view.modifyHover.connect(self.modify_hover)
        self.view.modifyClick.connect(self.modify_click)
        self.view.modifyEnd.connect(self.modify_end)
        self.view.measurePreview.connect(lambda t: self.status.showMessage("Ölçü — " + t, 0))
        self.view.measureDone.connect(lambda mode, text: self.status.showMessage("Ölçü — " + text, 0))
        self.view.nodeSelectionChanged.connect(self.update_node_panel)
        self.view.viewChanged.connect(self._on_view_changed)
        self.view.cursorMoved.connect(self._on_cursor)
        self.view.documentEdited.connect(self._update_stats)
        self.view.refresh()
        self.view.fit()
        self._update_stats()
        self.status.showMessage("Başlamak için bir görsel açın.")

    # ====================================================== sol panel
    def _build_panel(self):
        panel = QWidget()
        lay = QVBoxLayout(panel)

        # 1 Görsel
        g = QGroupBox("1. Görsel yükleme")
        v = QVBoxLayout(g)
        b = QPushButton("Görsel Aç…")
        b.clicked.connect(self.open_image)
        self.lbl_img = QLabel("Görsel yüklenmedi\nJPG, PNG, BMP, TIFF, WEBP")
        self.lbl_img.setWordWrap(True)
        v.addWidget(b)
        v.addWidget(self.lbl_img)
        lay.addWidget(g)

        # 2 Çalışma alanı
        g = QGroupBox("2. Çalışma alanı (mm)")
        f = QFormLayout(g)
        self.sp_w = dsb(10, 5000, 450, 10, 1, " mm")
        self.sp_h = dsb(10, 5000, 450, 10, 1, " mm")
        self.sp_m = dsb(0, 200, 0, 1, 1, " mm")
        f.addRow("Genişlik:", self.sp_w)
        f.addRow("Yükseklik:", self.sp_h)
        f.addRow("Kenar boşluğu:", self.sp_m)
        self.sp_grid = dsb(1, 100, 10, 1, 1, " mm")
        f.addRow("Izgara aralığı:", self.sp_grid)
        self.sp_grid.valueChanged.connect(lambda v: self.set_grid(v))
        lay.addWidget(g)

        # 3 Mod
        g = QGroupBox("3. Vektörleştirme modu")
        v = QVBoxLayout(g)
        self.rb_auto = QRadioButton("Otomatik")
        self.rb_center = QRadioButton("Merkez çizgisi (Centerline)")
        self.rb_outline = QRadioButton("Kapalı kontur (Outline)")
        self.rb_auto.setChecked(True)
        for r in (self.rb_auto, self.rb_center, self.rb_outline):
            v.addWidget(r)
        self.lbl_auto = QLabel("")
        self.lbl_auto.setWordWrap(True)
        self.lbl_auto.setStyleSheet("color:#4285F4")
        v.addWidget(self.lbl_auto)
        f = QFormLayout()
        self.cb_prep = QComboBox()
        self.cb_prep.addItems(["Otomatik", "Eşik (Otsu)", "Uyarlanabilir eşik (gölgeli tarama)",
                               "Fotoğraf (GrabCut + kenar)"])
        f.addRow("Ön işleme:", self.cb_prep)
        self.sp_thr = QSpinBox()
        self.sp_thr.setRange(0, 254)
        self.sp_thr.setSpecialValueText("Otomatik")
        f.addRow("Eşik:", self.sp_thr)
        self.ck_inv = QCheckBox("Ters çevir (açık renkli çizgiler)")
        f.addRow(self.ck_inv)
        self.ck_lazer = QCheckBox("Renk Sınırlarını Tek Çizgi Olarak İşle (Lazer / CNC Modu)")
        f.addRow(self.ck_lazer)
        v.addLayout(f)
        lay.addWidget(g)

        # 4 Detay
        g = QGroupBox("4. Detay ayarları")
        f = QFormLayout(g)
        self.sp_tol = dsb(0.005, 1.0, 0.03, 0.01, 3, " mm")
        self.sp_smooth = dsb(0.0, 3.0, 0.35, 0.05, 2, " mm")
        self.sp_minlen = dsb(0.0, 50, 1.0, 0.5, 1, " mm")
        self.sp_spur = dsb(0.0, 30, 1.5, 0.5, 1, " mm")
        self.sp_speck = dsb(0.0, 100, 0.25, 0.1, 2, " mm²")
        self.sp_close = dsb(0.0, 5, 0.3, 0.1, 2, " mm")
        f.addRow("Sadeleştirme (düğüm azaltma):", self.sp_tol)
        f.addRow("Yumuşatma:", self.sp_smooth)
        f.addRow("En kısa çizgi:", self.sp_minlen)
        f.addRow("Kısa dal budama:", self.sp_spur)
        f.addRow("Leke temizleme:", self.sp_speck)
        f.addRow("Konturu kapatma aralığı:", self.sp_close)
        self.btn_vec = QPushButton("▶ Vektörleştir")
        self.btn_vec.setStyleSheet("font-weight:bold;padding:8px;background:#1A73E8;color:#FFFFFF")
        self.btn_vec.clicked.connect(self.vectorize)
        f.addRow(self.btn_vec)
        self.btn_cmp = QPushButton("Modları karşılaştır…")
        self.btn_cmp.clicked.connect(self.compare_modes)
        f.addRow(self.btn_cmp)
        lay.addWidget(g)

        # 6 CNC
        g = QGroupBox("6. CNC geometri kontrolü")
        f = QFormLayout(g)
        self.sp_tool = dsb(0.1, 20, 2.0, 0.5, 2, " mm")
        f.addRow("Oyma ucu çapı:", self.sp_tool)
        b1 = QPushButton("CNC kontrolü yap")
        b1.clicked.connect(self.run_cnc_check)
        b2 = QPushButton("Çift / üst üste çizgileri bul")
        b2.clicked.connect(self.find_doubles)
        self.sp_dbl = dsb(0.01, 5, 0.5, 0.1, 2, " mm")
        f.addRow("Çift çizgi mesafesi:", self.sp_dbl)
        f.addRow(b1)
        f.addRow(b2)
        b3 = QPushButton("Otomatik temizle (kısa/tekrar)")
        b3.clicked.connect(self.auto_clean)
        f.addRow(b3)
        lay.addWidget(g)

        # 8 Düğüm ve eğrilik
        g = QGroupBox("8. Düğüm ve eğrilik (Düğüm aracı)")
        f = QFormLayout(g)
        self.lbl_node = QLabel("Düğüm seçilmedi.")
        self.lbl_node.setWordWrap(True)
        f.addRow(self.lbl_node)
        self.cb_ntype = QComboBox()
        self.cb_ntype.addItems(list(bezier_engine.NTYPE_NAMES))
        self.sp_angle = dsb(-360, 360, 0, 1, 1, " °")
        self.sp_rad_out = dsb(0, 99999, 0, 0.5, 2, " mm")
        self.sp_rad_in = dsb(0, 99999, 0, 0.5, 2, " mm")
        f.addRow("Düğüm türü:", self.cb_ntype)
        f.addRow("Yön (giden tutamaç):", self.sp_angle)
        f.addRow("Yarıçap (giden):", self.sp_rad_out)
        f.addRow("Yarıçap (gelen):", self.sp_rad_in)
        self.cb_ntype.currentIndexChanged.connect(lambda _=0: self.node_panel_edited("type"))
        self.sp_angle.valueChanged.connect(lambda _=0: self.node_panel_edited("angle"))
        self.sp_rad_out.valueChanged.connect(lambda _=0: self.node_panel_edited("rad_out"))
        self.sp_rad_in.valueChanged.connect(lambda _=0: self.node_panel_edited("rad_in"))
        lay.addWidget(g)

        # 7 DXF
        g = QGroupBox("7. DXF kaydet")
        v = QVBoxLayout(g)
        self.ck_frame = QCheckBox("Çalışma alanı çerçevesini ayrı katmana ekle")
        v.addWidget(self.ck_frame)
        self.ck_spline = QCheckBox("Eğrileri SPLINE olarak yaz (ArtCAM'de test edilmeli)")
        v.addWidget(self.ck_spline)
        self.cb_ver = QComboBox()
        self.cb_ver.addItems(["DXF R2007 (varsayılan)", "DXF R2000 (ArtCAM açmazsa yedek)"])
        v.addWidget(self.cb_ver)
        self.btn_save = QPushButton("💾 DXF Kaydet (mm)")
        self.btn_save.setStyleSheet("font-weight:bold;padding:8px")
        self.btn_save.clicked.connect(self.save_dxf)
        v.addWidget(self.btn_save)
        self.lbl_stats = QLabel("")
        self.lbl_stats.setWordWrap(True)
        v.addWidget(self.lbl_stats)
        lay.addWidget(g)
        lay.addStretch(1)

        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(panel)
        sc.setMinimumWidth(330)
        dock = QDockWidget("Ayarlar", self)
        dock.setObjectName("dock_ayarlar")
        dock.setWidget(sc)
        dock.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable)
        self.addDockWidget(Qt.LeftDockWidgetArea, dock)

    # ====================================================== araç çubuğu
    def _act(self, text, slot, shortcut=None, tip=None, checkable=False):
        a = QAction(text, self)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        a.setToolTip(tip or text)
        a.setCheckable(checkable)
        a.triggered.connect(slot)
        return a

    def _build_toolbar(self):
        """Her komut yalnızca bir kez, bir araç şeridinde bulunur. Menülerde tekrar yoktur."""
        self.sp_short = dsb(0.1, 200, 3.0, 0.5, 1, " mm")
        A = self._act
        self.act_exit = A("Çıkış", lambda: self.close(), "Alt+F4", "Programdan çık")
        self.act_shortcuts = A("Kısayollar", lambda: self.show_shortcuts(), None, "Kısayol listesi")
        self.act_about = A("Hakkında", lambda: self.show_about(), None, "Program hakkında")
        self.act_reset_layout = A("Düzeni Sıfırla", lambda: self.reset_layout(), None,
                                  "Şerit düzenini varsayılana döndür")
        # Dosya
        self.act_new = A("＋ Yeni Proje", lambda: self.new_project(), "Ctrl+N", "Yeni proje aç (Ctrl+N)")
        self.act_open_proj = A("Proje Aç", lambda: self.open_project(), "Ctrl+Shift+O", "Proje dosyasını (.ariv) aç (Ctrl+O)")
        self.act_save = A("Kaydet", lambda: self.save_project(), "Ctrl+S", "Projeyi kaydet (Ctrl+S)")
        self.act_save_as = A("Farklı Kaydet", lambda: self.save_project(as_new=True), "Ctrl+Shift+S",
                             "Projeyi yeni bir adla kaydet (Ctrl+Shift+S)")
        self.act_open = A("Görsel Aç", lambda: self.open_image(), "Ctrl+O", "Raster görsel aç (Ctrl+Shift+O)")
        self.act_dxf = A("DXF Kaydet", lambda: self.save_dxf(), None,
                         "DXF R2007 olarak kaydet (ArtCAM 2008 uyumlu)")
        self.act_dxf_in = A("DXF Aç", lambda: self.import_dxf_dialog(), None,
                            "DXF dosyasını içe aktar (çizgi, polyline, yay, daire, elips, spline)")
        # Geçmiş
        self.act_undo = A("Geri Al", lambda: self.undo(), "Ctrl+Z", "Son işlemi geri al (Ctrl+Z)")
        self.act_redo = A("Yinele", lambda: self.redo(), "Ctrl+Y", "Geri alınan işlemi yinele (Ctrl+Y)")
        # Seçim ve çizim
        grp = QActionGroup(self)
        self.act_select = A("Seç", lambda: self.set_tool("select"), None, "Seçme aracı", True)
        self.act_node = A("Düğüm", lambda: self.set_tool("node"), None, "Düğüm düzenleme", True)
        self.act_split = A("Böl", lambda: self.set_tool("split"), None, "Çizgiyi bölme aracı", True)
        self.act_pan = A("Kaydır", lambda: self.set_tool("pan"), None,
                         "Kaydırma aracı (orta fare tuşu her zaman kaydırır)", True)
        self.act_poly = A("Polyline", lambda: self.set_tool("polyline"), None,
                          "Çoklu çizgi: tıkla = nokta, Space/Enter/sağ tık = bitir, Esc = iptal, Backspace = son nokta", True)
        self.act_line = self._act("Çizgi", lambda: self.set_tool("line"), None,
                                  "Düz çizgi: iki nokta tıklayın", True)
        self.act_circle = self._act("Daire", lambda: self.set_tool("circle"), None,
                                    "Daire: merkez ve yarıçap noktası", True)
        self.act_rect = self._act("Dikdörtgen", lambda: self.set_tool("rect"), None,
                                  "Dikdörtgen: iki köşe noktası", True)
        self.act_arc = self._act("Yay", lambda: self.set_tool("arc"), None,
                                 "Yay: başlangıç, üzerinden geçen ve bitiş noktası", True)
        self.act_ellipse = self._act("Elips", lambda: self.set_tool("ellipse"), None,
                                     "Elips: merkez, yatay eksen ucu ve dikey yarıçap noktası", True)
        def _mk(mode):
            return lambda: self.start_modify(mode)
        self.act_move = self._act("Taşı", _mk("move"), None, "Seçili nesneleri taşı: temel nokta, hedef nokta")
        self.act_copy = self._act("Kopyala", _mk("copy"), None, "Kopyala: temel nokta, hedef nokta (Esc bitirir)")
        self.act_rotate = self._act("Döndür", _mk("rotate"), None, "Döndür: merkez, referans, yeni yön noktası")
        self.act_scale = self._act("Ölçekle", _mk("scale"), None, "Ölçekle: merkez, referans, yeni uzaklık noktası")
        self.act_mirror = self._act("Ayna", _mk("mirror"), None, "Ayna kopyası: iki nokta eksen (orijinal kalır)")
        self.act_offset = self._act("Öteleme", _mk("offset"), None, "Öteleme: çizgiye uzaklık noktası (Esc bitirir)")
        self.act_array = self._act("Dizi", lambda: self.start_modify("array"), None, "Dikdörtgen dizi: satır, sütun, aralık")
        self.act_break = self._act("Kır", _mk("break"), None, "Kır: çizgide tıklanan noktadan böl (Esc bitirir)")
        self.act_trim = self._act("Kırp", _mk("trim"), None, "Kırp: kesilecek çizginin parçasına tıklayın (Esc bitirir)")
        self.act_extend = self._act("Uzat", _mk("extend"), None, "Uzat: uzatılacak çizginin ucuna yakın tıklayın (Esc bitirir)")
        self.act_fillet = self._act("Yuvarla", _mk("fillet"), None, "Yuvarla: köşeyi oluşturan iki çizgiye tıklayın")
        self.act_chamfer = self._act("Pah", _mk("chamfer"), None, "Pah: köşeyi oluşturan iki çizgiye tıklayın")
        self.act_stretch = self._act("Esnet", _mk("stretch"), None, "Esnet: taban ve hedef noktası; seçili düğümler kayar")
        self.act_cut_edges = self._act("Kesme Kenarı", lambda: self.set_cut_edges(), None,
                                       "Seçili nesneleri Kırp/Uzat sınırı yap. Boş seçimle sınır temizlenir.")
        self.act_explode = self._act("Patlat", lambda: self.start_modify("explode"), None,
                                     "Seçili nesneyi temel parçalarına ayır")
        self.act_measure = self._act("Ölçü", lambda: self.start_measure("dist"), None,
                                     "Ölçü: mesafe. Yanındaki oktan alan ya da açı seçin.", True)
        self.measure_menu = QMenu(self)
        mg = QActionGroup(self)
        self.act_m_dist = self._act("Mesafe", lambda: self.start_measure("dist"), None, "İki nokta arası mesafe", True)
        self.act_m_area = self._act("Alan", lambda: self.start_measure("area"), None,
                                    "Kapalı şeklin alanı: şeklin içine tıklayın", True)
        self.act_m_angle = self._act("Açı", lambda: self.start_measure("angle"), None,
                                     "Açı: başlangıç, köşe, bitiş noktası", True)
        for a in (self.act_m_dist, self.act_m_area, self.act_m_angle):
            mg.addAction(a)
            self.measure_menu.addAction(a)
        self.act_catline = self._act("Catline", lambda: self.set_tool("catline"), None,
                                     "Catline: noktalar arasında merkezcil Catmull-Rom eğrisi (Space/Enter/sağ tık bitirir)", True)
        self.act_hline = self._act("Yatay", lambda: self.set_tool("hline"), None, "Yatay çizgi: iki nokta, X ekseni", True)
        self.act_vline = self._act("Dikey", lambda: self.set_tool("vline"), None, "Dikey çizgi: iki nokta, Y ekseni", True)
        self.act_polygon = self._act("Çokgen", lambda: self.start_polygon(), None,
                                     "Çokgen: kenar sayısı, merkez, köşe noktası", True)
        self.act_osnap = self._act("OSNAP", lambda: self.toggle_osnap(), "F3",
                                   "Nesne yakalama: uç, orta, merkez (F3)", True)
        self.act_guides = self._act("Kılavuz", lambda: self.toggle_guides(), None,
                                    "Yardımcı çizgiler: tıkla = yatay ve dikey kılavuz ekle", True)
        self.act_guide_clear = self._act("Kılavuzları sil", lambda: self.view.clear_guides(), None,
                                         "Tüm yardımcı çizgileri sil")
        for x in (self.act_select, self.act_node, self.act_split, self.act_pan, self.act_poly,
                  self.act_line, self.act_circle, self.act_rect, self.act_arc, self.act_ellipse,
                  self.act_measure, self.act_catline, self.act_hline, self.act_vline, self.act_polygon):
            grp.addAction(x)
        self.act_select.setChecked(True)
        # Düzenleme
        self.act_delete = A("Sil", lambda: self.delete_selected(), "Delete", "Seçili parçaları sil (Delete)")
        self.act_merge = A("Birleştir", lambda: self.merge_selected(), None, "Seçili açık çizgileri uç uca birleştir")
        self.act_close = A("Kapat", lambda: self.close_selected(), None, "Seçili konturu kapat")
        self.act_openseg = A("Aç", lambda: self.open_selected(), None, "Seçili konturu aç")
        self.act_to_curve = A("Eğriye Çevir", lambda: self.to_curve_selected(), None,
                              "Seçili çizgileri Bézier eğrisine çevir (köşeler korunur)")
        self.act_to_poly = A("Çizgiye Çevir", lambda: self.to_polyline_selected(), None,
                             "Seçili eğrileri düz çizgiye çevir")
        self.act_nodedel = A("Düğüm Sil", lambda: self.delete_nodes(), None, "Seçili düğümleri sil")
        self.act_smooth = A("Yumuşat", lambda: self.smooth_selected(), None, "Seçili çizgileri yumuşat")
        self.act_simplify = A("Sadeleştir", lambda: self.simplify_selected(), None, "Düğüm sayısını azalt")
        self.act_selall = A("Tümünü Seç", lambda: self.view.select_all(), "Ctrl+A", "Tüm parçaları seç")
        self.act_invert = A("Seçimi Tersle", lambda: self.invert_selection(), "Ctrl+I", "Seçimi tersine çevir")
        self.act_short = A("Kısa Parça Sil", lambda: self.delete_short_dialog(), None,
                           "Belirtilen uzunluktan kısa parçaları sil")
        self.act_doubles = A("Çift Çizgiler", lambda: self.find_doubles(), None,
                             "Üst üste binen çizgileri bul ve seç")
        self.act_clean = A("Otomatik Temizle", lambda: self.auto_clean(), None,
                           "Kısa ve tekrar eden parçaları temizle")
        # Görünüm
        self.act_fit = A("Sığdır", lambda: self.view.fit(), "Ctrl+0", "Tümünü ekrana sığdır (Ctrl+0)")
        self.act_zin = A("+", lambda: self.view.zoom_by(1.25), "Ctrl+=", "Yakınlaştır (Ctrl+=)")
        self.act_zout = A("−", lambda: self.view.zoom_by(0.8), "Ctrl+-", "Uzaklaştır (Ctrl+-)")
        self.act_rulers = A("Cetveller", lambda: self.toggle_rulers(), None, "Cetvelleri göster/gizle", True)
        self.act_rulers.setChecked(True)
        self.act_bg = A("Arka Plan", lambda: self.toggle_bg(), None, "Kaynak görseli soluk göster/gizle", True)
        self.act_bg.setChecked(True)
        self.act_final = A("Son Hal", lambda: self.toggle_final(), None,
                           "DXF'e gidecek son çizimi siyah olarak göster", True)
        self.act_grid = A("Izgara", lambda: self.toggle_grid(), "F7", "Izgarayı göster/gizle (F7)", True)
        self.act_snap = A("Yakalama", lambda: self.toggle_snap(), "F9",
                          "Nokta yakalamayı ızgaraya aç/kapat (F9)", True)
        # Vektörleştirme ve CNC
        self.act_vec = A("Vektörleştir", lambda: self.vectorize(), None, "Açık görseli seçili modla vektörleştir")
        self.act_cmp = A("Modları Karşılaştır", lambda: self.compare_modes(), None,
                         "Merkez çizgisi, kontur ve otomatik sonuçları yan yana göster")
        self.act_cnc = A("CNC Kontrolü", lambda: self.run_cnc_check(), None,
                         "Geometri ve takım yolu uygunluk raporu")


    def reset_layout(self):
        reset_strips(self)
        self.settings.remove("layout_state_v38")

    def _hint(self, msg):
        """Durum çubuğu ipucu ve Komut yardımı sekmesi."""
        self.status.showMessage(msg)
        if hasattr(self, "lbl_help"):
            self.lbl_help.setText(msg or "Komut seçilmedi.")

    def _restore_layout(self):
        st = self.settings.value("layout_state_v38")
        if st:
            self.restoreState(st)

    def _build_report_dock(self):
        w = QWidget()
        v = QVBoxLayout(w)
        self.txt_summary = QPlainTextEdit()
        self.txt_summary.setReadOnly(True)
        self.txt_summary.setMaximumHeight(240)
        self.txt_summary.setStyleSheet("font-family:Consolas,monospace")
        self.lst_issues = QListWidget()
        self.lst_issues.itemDoubleClicked.connect(self.goto_issue)
        v.addWidget(self.txt_summary)
        v.addWidget(QLabel("Bulgular (çift tıkla: git ve seç)"))
        v.addWidget(self.lst_issues)
        b = QPushButton("Raporu metin dosyası olarak kaydet…")
        b.clicked.connect(self.save_report)
        v.addWidget(b)
        b2 = QPushButton("İşaretçileri temizle")
        b2.clicked.connect(lambda: (self.view.set_markers([]), self.view.clear_hilite()))
        v.addWidget(b2)
        tabs = QTabWidget()
        help_page = QWidget()
        hv = QVBoxLayout(help_page)
        self.lbl_help = QLabel("Komut seçilmedi.")
        self.lbl_help.setWordWrap(True)
        hv.addWidget(self.lbl_help)
        hv.addStretch(1)
        tabs.addTab(help_page, "Komut yardımı")
        tabs.addTab(w, "CNC raporu / işlem günlüğü")
        dock = QDockWidget("Komut yardımı ve CNC raporu", self)
        dock.setObjectName("dock_rapor")
        dock.setWidget(tabs)
        self.addDockWidget(Qt.BottomDockWidgetArea, dock)
        self.resizeDocks([dock], [190], Qt.Vertical)

    # ====================================================== yardımcılar
    def get_params(self) -> Params:
        mode = "auto" if self.rb_auto.isChecked() else ("centerline" if self.rb_center.isChecked() else "outline")
        prep = ["auto", "otsu", "adaptive", "photo"][self.cb_prep.currentIndex()]
        return Params(mode=mode, prep=prep, threshold=self.sp_thr.value(), invert=self.ck_inv.isChecked(),
                      tol_mm=self.sp_tol.value(), smooth_mm=self.sp_smooth.value(),
                      min_len_mm=self.sp_minlen.value(), spur_mm=self.sp_spur.value(),
                      speck_mm2=self.sp_speck.value(), close_tol_mm=self.sp_close.value(),
                      work_w=self.sp_w.value(), work_h=self.sp_h.value(), margin=self.sp_m.value(),
                      lazer=self.ck_lazer.isChecked())

    def log(self, lines):
        if isinstance(lines, str):
            lines = [lines]
        self.txt_summary.appendPlainText("\n".join(lines))

    def _busy(self, on):
        self.progress.setVisible(on)
        for w in (self.btn_vec, self.btn_cmp, self.btn_save):
            w.setEnabled(not on)

    def _update_stats(self):
        self._update_history()
        self._on_view_changed()
        self._title()
        self.update_node_panel()
        s = self.doc.stats()
        self.lbl_stats.setText(f"Çizim: {s['parca']} parça ({s['kapali']} kapalı, {s['acik']} açık)\n"
                               f"{s['dugum']} düğüm — toplam {s['uzunluk']:.0f} mm")

    def _update_history(self):
        d = self.doc
        self.act_undo.setEnabled(d.can_undo)
        self.act_redo.setEnabled(d.can_redo)
        self.act_undo.setToolTip(f"Geri al: {d.undo_label} (Ctrl+Z)" if d.can_undo else "Geri alınacak işlem yok")
        self.act_redo.setToolTip(f"Yinele: {d.redo_label} (Ctrl+Y)" if d.can_redo else "Yinelenecek işlem yok")
        self.lbl_hist.setText(f"Geri al: {d.undo_label or '—'}     Yinele: {d.redo_label or '—'}")

    def _on_view_changed(self):
        self.lbl_zoom.setText(f"Ölçek: {self.view.transform().m11():.2f} px/mm")
        self.lbl_ws.setText(f"Çalışma alanı: {self.doc.work_w:g} × {self.doc.work_h:g} mm")
        self.lbl_grid.setText(f"Izgara: {'açık' if self.view.show_grid else 'kapalı'} {self.view.grid_mm:g} mm · "
                              f"Yakalama: {'açık' if self.view.snap_on else 'kapalı'}")
        self.ruler_h.update()
        self.ruler_v.update()

    def _on_cursor(self, x, y):
        self.lbl_xy.setText(f"X: {x:.1f}   Y: {self.doc.work_h - y:.1f} mm")

    def toggle_rulers(self):
        on = self.act_rulers.isChecked()
        for w_ in (self.ruler_h, self.ruler_v, self.corner):
            w_.setVisible(on)

    def _reset_settings(self):
        self.sp_w.setValue(450)
        self.sp_h.setValue(450)
        self.sp_m.setValue(0)
        self.rb_auto.setChecked(True)
        self.cb_prep.setCurrentIndex(0)
        self.sp_thr.setValue(0)
        self.ck_inv.setChecked(False)
        self.ck_frame.setChecked(False)
        self.sp_tool.setValue(2.0)
        self.sp_grid.setValue(10)
        self.act_grid.setChecked(False)
        self.act_snap.setChecked(False)
        self.toggle_grid()
        self.toggle_snap()

    def new_project(self, ask=True):
        """Tek tıkla yeni proje: çizimi ve görseli temizler, ayarları varsayılana döndürür (450 × 450 mm)."""
        if self.thread is not None and self.thread.isRunning():
            self.status.showMessage("Vektörleştirme sürüyor; bitince yeni proje açabilirsiniz.")
            return
        if ask and not self._confirm_discard("Yeni proje açmadan"):
            return
        self.project_path = ""
        self._reset_settings()
        self.doc.set_entities([])
        self.doc.modified = False
        self.doc.work_w, self.doc.work_h = self.sp_w.value(), self.sp_h.value()
        self.prep = None
        self.img_path = ""
        self.last_result = None
        self.report = None
        self.lbl_img.setText("Görsel yüklenmedi\nJPG, PNG, BMP, TIFF, WEBP")
        self.lbl_auto.setText("")
        self.txt_summary.clear()
        self.lst_issues.clear()
        self.view.set_markers([])
        self.view.set_background(None, (0.0, 0.0, self.doc.work_w, self.doc.work_h))
        self.refresh(keep_selection=False)
        self.view.fit()
        self.status.showMessage("Yeni proje: 450 × 450 mm. Görsel açın veya çizim yapın.")

    def delete_short_dialog(self):
        v, ok = QInputDialog.getDouble(self, "Kısa parçaları sil",
                                       "Bu uzunluktan kısa parçalar silinsin (mm):",
                                       self.sp_short.value(), 0.1, 200, 1)
        if ok:
            self.sp_short.setValue(v)
            self.delete_short()

    def show_shortcuts(self):
        QMessageBox.information(self, "Kısayollar",
                                "Ctrl+N   Yeni proje\n"
                                "Ctrl+O   Proje aç\n"
                                "Ctrl+S   Kaydet\n"
                                "Ctrl+Shift+O   Görsel aç\n"
                                "F7 / F9   Izgara / yakalama\n"
                                "Ctrl+Z   Geri al\n"
                                "Ctrl+Y   Yinele\n"
                                "Ctrl+A   Tümünü seç\n"
                                "Delete   Seçili parçaları sil\n"
                                "Ctrl+0   Sığdır\n"
                                "Ctrl+= / Ctrl+-   Yakınlaştır / uzaklaştır\n"
                                "Fare tekerleği: yakınlaştır, orta tuş: kaydır")

    def show_about(self):
        QMessageBox.information(self, "Hakkında", f"{APP_NAME} v{APP_VERSION}\nGörselden CNC DXF hazırlama.")

    # ---------------- Düzenleme (Modify)
    _mod = None
    cut_edges = frozenset()
    MOD_NEED = {"move": 2, "copy": 2, "rotate": 3, "scale": 3, "mirror": 2, "offset": 1, "break": 1,
                "trim": 1, "extend": 1, "fillet": 2, "chamfer": 2, "stretch": 2}
    NO_SELECTION = ("trim", "extend", "fillet", "chamfer")
    PICK_TOL_MM = 10.0
    MOD_HINT = {
        "move": "Taşı — temel nokta, sonra hedef nokta. Sağ tık veya Esc bitirir.",
        "copy": "Kopyala — temel nokta, sonra hedef nokta (tekrar eder). Sağ tık veya Esc bitirir.",
        "rotate": "Döndür — merkez, referans nokta, yeni yön noktası.",
        "scale": "Ölçekle — merkez, referans nokta, yeni uzaklık noktası.",
        "mirror": "Ayna — ayna ekseninin iki ucunu tıklayın (orijinal kalır).",
        "offset": "Öteleme — çizginin hangi tarafına ve hangi uzaklığa kopya istediğinizi tıklayın.",
        "break": "Kır — çizgide kırılacak noktaya tıklayın. Sağ tık veya Esc bitirir.",
        "trim": "Kırp — kesilecek parçanın üzerine tıklayın. Sağ tık veya Esc bitirir.",
        "extend": "Uzat — uzatılacak çizginin ucuna yakın tıklayın. Sağ tık veya Esc bitirir.",
        "fillet": "Yuvarla — köşeyi oluşturan birinci çizgiye tıklayın, sonra ikinciye.",
        "chamfer": "Pah — köşeyi oluşturan birinci çizgiye tıklayın, sonra ikinciye.",
        "stretch": "Esnet — taban noktası, sonra hedef nokta. Seçili nesnelerin taban yakınındaki düğümleri kayar.",
    }

    def _sel_entities(self):
        ids = set(self.view.selected_uids())
        return [e for e in self.doc.entities if e.uid in ids]

    def start_modify(self, mode):
        sel = self._sel_entities()
        if mode not in self.NO_SELECTION and not sel:
            self.status.showMessage("Önce düzenlenecek nesneleri seçin (Seç aracı).")
            return
        if mode == "explode":
            self.explode_selected()
            return
        if mode == "array":
            self.array_selected()
            return
        self._mod = {"mode": mode, "pts": [], "val": None, "first": None}
        if mode in ("fillet", "chamfer"):
            if mode == "fillet":
                v, ok = QInputDialog.getDouble(self, "Yuvarla", "Yarıçap (mm):", 10.0, 0.1, 5000.0, 2)
            else:
                v, ok = QInputDialog.getDouble(self, "Pah", "Pah mesafesi (mm):", 10.0, 0.1, 5000.0, 2)
            if not ok:
                self._mod = None
                return
            self._mod["val"] = v
        if mode == "offset" and len(sel) != 1:
            self.status.showMessage("Öteleme için tek bir çizgi ya da kapalı şekil seçin.")
            return
        self.view.set_tool("modify")
        self._hint(self.MOD_HINT[mode])

    def modify_end(self):
        self._mod = None
        self.view.clear_ghost()
        if self.view.tool == "modify":
            self.act_select.setChecked(True)
            self.set_tool("select")

    def modify_click(self, x, y):
        m = getattr(self, "_mod", None)
        if not m:
            return
        if m["mode"] == "break":
            sel = self._sel_entities()
            best = min(sel, key=lambda e: edit_ops.nearest_on_entity(e, (x, y))[3])
            self.do_split(best.uid, x, y)
            return
        if m["mode"] in ("trim", "extend"):
            self._trim_or_extend(m["mode"], x, y)
            return
        if m["mode"] in ("fillet", "chamfer"):
            self._fillet_or_chamfer(m, x, y)
            return
        m["pts"].append((x, y))
        if len(m["pts"]) < self.MOD_NEED[m["mode"]]:
            self.status.showMessage(self.MOD_HINT[m["mode"]] + f"  ({len(m['pts'])}. nokta)")
            return
        pts = list(m["pts"])
        mode = m["mode"]
        if mode in ("move", "copy"):
            b, t = pts
            dx, dy = t[0] - b[0], t[1] - b[1]
            if mode == "copy" and abs(dx) + abs(dy) < 1e-9:
                m["pts"] = [b]
                self.status.showMessage("Hedef temel noktayla aynı; kopya oluşturulmadı.")
                return
            self._apply_transform("Taşı" if mode == "move" else "Kopyala",
                                  lambda e: T.translate(e, dx, dy), keep=(mode == "copy"))
            m["pts"] = [b] if mode == "copy" else []
            if mode == "move":
                self.modify_end()
        elif mode == "rotate":
            c, r, t = pts
            a1 = math.atan2(r[1] - c[1], r[0] - c[0])
            a2 = math.atan2(t[1] - c[1], t[0] - c[0])
            deg = math.degrees(a2 - a1)
            self._apply_transform("Döndür", lambda e: T.rotate(e, c, deg), keep=False)
            self.modify_end()
        elif mode == "scale":
            c, r, t = pts
            ra = math.hypot(r[0] - c[0], r[1] - c[1])
            rb = math.hypot(t[0] - c[0], t[1] - c[1])
            if ra < 1e-9:
                self.status.showMessage("Referans noktası merkezle aynı; ölçek alınamadı.")
                return
            f = rb / ra
            self._apply_transform("Ölçekle", lambda e: T.scale(e, c, f), keep=False)
            self.modify_end()
        elif mode == "mirror":
            p, q = pts
            if math.hypot(q[0] - p[0], q[1] - p[1]) < 1e-9:
                self.status.showMessage("Ayna ekseni için iki farklı nokta seçin.")
                return
            self._apply_transform("Ayna", lambda e: T.mirror(e, p, q), keep=True)
            self.modify_end()
        elif mode == "stretch":
            b, t = pts
            ids = {e.uid for e in self._sel_entities()}
            changed = {}
            for e in self._sel_entities():
                c = X.stretch(e, b, t)
                if c is not None:
                    changed[e.uid] = c
            if not changed:
                self.status.showMessage("Taban noktasının yakınında düzenlenecek düğüm yok.")
                return
            self.doc.checkpoint("Esnet")
            self.doc.entities = [changed.get(e.uid, e) for e in self.doc.entities]
            self.refresh(select_uids=list(ids))
            self.modify_end()
        elif mode == "offset":
            e = self._sel_entities()[0]
            res = T.offset_entity(e, pts[0])
            if res is None:
                self.status.showMessage("Bu uzaklıkta öteleme oluşturulamadı.")
            else:
                self.doc.checkpoint("Öteleme")
                self.doc.entities.append(bezier_engine.to_curve(res))
                self.refresh(keep_selection=False)
                self.status.showMessage("Öteleme eklendi. Başka bir nokta tıklayın ya da Esc.")
            m["pts"] = []

    def set_cut_edges(self):
        ids = frozenset(e.uid for e in self._sel_entities())
        self.cut_edges = ids
        if ids:
            self.status.showMessage(f"Kesme kenarı: {len(ids)} nesne. Kırp ve Uzat yalnızca bunlara göre sınır alır.")
        else:
            self.status.showMessage("Kesme kenarı temizlendi: Kırp ve Uzat tüm çizgileri sınır kabul eder.")

    def _cut_others(self, target):
        return [e for e in self.doc.entities
                if e.uid != target.uid and (not self.cut_edges or e.uid in self.cut_edges)]

    def _pick(self, x, y, exclude=()):
        best = None
        for e in self.doc.entities:
            if e.uid in exclude or len(e.pts) < 2:
                continue
            d = edit_ops.nearest_on_entity(e, (x, y))[3]
            if best is None or d < best[0]:
                best = (d, e)
        if best is None or best[0] > self.PICK_TOL_MM:
            return None
        return best[1]

    def _replace_entities(self, remove_uids, new_list):
        out, placed = [], False
        for e in self.doc.entities:
            if e.uid in remove_uids:
                if not placed:
                    out.extend(new_list)
                    placed = True
                continue
            out.append(e)
        if not placed:
            out.extend(new_list)
        self.doc.entities = out

    def _trim_or_extend(self, mode, x, y):
        target = self._pick(x, y)
        if target is None:
            self.status.showMessage("Yakında çizgi yok; çizginin üzerine tıklayın.")
            return
        others = self._cut_others(target)
        res = X.trim(target, (x, y), others) if mode == "trim" else X.extend(target, (x, y), others)
        if not res:
            self.status.showMessage("Bu işlem için sınır bulunamadı (kesişen çizgi yok).")
            return
        label = "Kırp" if mode == "trim" else "Uzat"
        self.doc.checkpoint(label)
        res[0].uid = target.uid              # ilk parça hedefin kimliğini korur
        self._replace_entities({target.uid}, res)
        self.refresh(keep_selection=False)
        self.status.showMessage(f"{label} tamam. Devam edin ya da Esc.")

    def _fillet_or_chamfer(self, m, x, y):
        e = self._pick(x, y, exclude=(m["first"].uid,) if m["first"] else ())
        if e is None or e.closed:
            self.status.showMessage("Açık bir çizgiye tıklayın.")
            return
        if m["first"] is None:
            m["first"] = e
            self.status.showMessage(self.MOD_HINT[m["mode"]] + "  (2. çizgi)")
            return
        e1, e2 = m["first"], e
        res = X.fillet(e1, e2, m["val"]) if m["mode"] == "fillet" else X.chamfer(e1, e2, m["val"])
        m["first"] = None
        if res is None:
            self.status.showMessage("Bu iki çizgi köşede birleşmiyor ya da paralel; işlem yapılamadı.")
            return
        label = "Yuvarla" if m["mode"] == "fillet" else "Pah"
        self.doc.checkpoint(label)
        res[0].uid, res[1].uid = e1.uid, e2.uid
        self._replace_entities({e1.uid, e2.uid}, res)
        self.refresh(keep_selection=False)
        self.modify_end()
        self.status.showMessage(f"{label} tamam.")

    def _apply_transform(self, label, fn, keep):
        ids = {e.uid for e in self._sel_entities()}
        self.doc.checkpoint(label)
        if keep:
            copies = []
            for e in self.doc.entities:
                if e.uid in ids:
                    c = fn(e)
                    c.uid = new_uid()
                    copies.append(c)
            self.doc.entities.extend(copies)
            new_ids = [c.uid for c in copies]
            self.refresh(select_uids=new_ids)
        else:
            self.doc.entities = [fn(e) if e.uid in ids else e for e in self.doc.entities]
            self.refresh(select_uids=list(ids))
        self.status.showMessage(f"{label} tamam.")

    def explode_selected(self):
        ids = {e.uid for e in self._sel_entities()}
        self.doc.checkpoint("Patlat")
        out = []
        new_ids = []
        for e in self.doc.entities:
            if e.uid in ids:
                for piece in T.explode(e):
                    out.append(piece)
                    new_ids.append(piece.uid)
            else:
                out.append(e)
        self.doc.entities = out
        self.refresh(select_uids=new_ids)
        self.status.showMessage(f"Patlatıldı: {len(new_ids)} parça.")

    def array_selected(self):
        sel = self._sel_entities()
        if not sel:
            self.status.showMessage("Önce diziye eklenecek nesneleri seçin.")
            return
        rows, ok = QInputDialog.getInt(self, "Dizi", "Satır sayısı:", 2, 1, 200)
        if not ok:
            return
        cols, ok = QInputDialog.getInt(self, "Dizi", "Sütun sayısı:", 2, 1, 200)
        if not ok:
            return
        dx, ok = QInputDialog.getDouble(self, "Dizi", "Sütun aralığı (mm):", 50.0, -5000, 5000, 2)
        if not ok:
            return
        dy, ok = QInputDialog.getDouble(self, "Dizi", "Satır aralığı (mm):", 50.0, -5000, 5000, 2)
        if not ok:
            return
        if rows * cols <= 1:
            self.status.showMessage("Dizi için en az 2 öğe gerekir.")
            return
        copies = []
        for i in range(rows):
            for j in range(cols):
                if i == 0 and j == 0:
                    continue
                for e in sel:
                    c = T.translate(e, j * dx, i * dy)
                    c.uid = new_uid()
                    copies.append(c)
        self.doc.checkpoint("Dizi")
        self.doc.entities.extend(copies)
        self.refresh(keep_selection=True)
        self.status.showMessage(f"Dizi: {len(copies)} kopya eklendi.")

    def start_measure(self, mode):
        """Ölçü aracı: çizimi değiştirmez. mode: dist | area | angle"""
        self.view.measure_mode = mode
        self.act_measure.setChecked(True)
        for a, m in ((self.act_m_dist, "dist"), (self.act_m_area, "area"), (self.act_m_angle, "angle")):
            a.setChecked(m == mode)
        self.set_tool("measure")
        self._hint({
            "dist": "Ölçü — mesafe: iki nokta tıklayın. Esc sonuçları temizler.",
            "area": "Ölçü — alan: kapalı şeklin içine tıklayın. Esc sonuçları temizler.",
            "angle": "Ölçü — açı: başlangıç, köşe, bitiş noktasını tıklayın. Esc temizler.",
        }[mode])

    def add_shape(self, kind, pts):
        """Şekil tamamlandı: şekli üretir. Komut kalıcıdır; araç değişmez."""
        label = {"line": "Çizgi", "circle": "Daire", "rect": "Dikdörtgen", "arc": "Yay", "ellipse": "Elips",
                 "hline": "Yatay çizgi", "vline": "Dikey çizgi", "polygon": "Çokgen"}.get(kind, kind)
        ent = shapes.build(kind, pts, sides=self.view.shape_sides)
        if ent is None:
            self.status.showMessage(f"{label} oluşturulamadı: noktalar çok yakın ya da doğrusal.")
            return
        self.doc.checkpoint(label)
        self.doc.entities.append(ent)
        self.view.persist_uid = ent.uid
        self.refresh(keep_selection=False)
        self.status.showMessage(f"{label} eklendi. Yeni şekle başlayabilirsiniz (Esc seçime döner).")

    def add_polyline(self, pts):
        """Çizgi komutu bitti: en az 2 nokta varsa çizgi eklenir. Komut kalıcıdır; araç değişmez."""
        if len(pts) < 2:
            self.status.showMessage("Çizgi iptal edildi (en az 2 nokta gerekir).")
            return
        if self.view.tool == "catline":
            ent = shapes.build("catline", pts)
            label = "Catline"
        else:
            ent = bezier_engine.to_curve(Entity(np.array(pts, float), False))
            label = "Çoklu çizgi"
        if ent is None:
            self.status.showMessage(f"{label} oluşturulamadı.")
            return
        self.doc.checkpoint(label)
        self.doc.entities.append(ent)
        self.view.persist_uid = ent.uid
        self.refresh(keep_selection=False)
        self.status.showMessage(f"{label} eklendi: {len(pts)} nokta.")

    IMAGE_EXT = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp")
    DROP_EXT = IMAGE_EXT + (".dxf", ".ariv")

    def dragEnterEvent(self, ev):
        if any(u.isLocalFile() and u.toLocalFile().lower().endswith(self.DROP_EXT) for u in ev.mimeData().urls()):
            ev.acceptProposedAction()
        else:
            ev.ignore()

    def dragMoveEvent(self, ev):
        ev.acceptProposedAction()

    def dropEvent(self, ev):
        paths = [u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()]
        ev.acceptProposedAction()
        self.open_paths(paths)

    def open_paths(self, paths):
        """Bırakılan ya da komut satırından verilen dosyaları türüne göre açar."""
        for path in paths:
            low = path.lower()
            if low.endswith(".ariv"):
                self.open_project(path)
            elif low.endswith(".dxf"):
                self.import_dxf_path(path)
            elif low.endswith(self.IMAGE_EXT):
                self.open_image(path)
            else:
                self.status.showMessage(f"Desteklenmeyen dosya: {os.path.basename(path)}")

    def import_dxf_dialog(self):
        path, _ = QFileDialog.getOpenFileName(self, "DXF aç", self.last_dir, "DXF (*.dxf)")
        if path:
            self.import_dxf_path(path)

    def import_dxf_path(self, path):
        try:
            ents, skipped = import_dxf(path, self.doc.work_h)
        except ValueError as ex:
            QMessageBox.critical(self, "DXF açılamadı", str(ex))
            return
        if not ents:
            self.status.showMessage("DXF içinde desteklenen çizim öğesi bulunamadı.")
            return
        self.doc.checkpoint("DXF Aç")
        self.doc.entities.extend(ents)
        self.refresh(keep_selection=False)
        msg = f"DXF içe aktarıldı: {len(ents)} parça"
        if skipped:
            msg += f" ({skipped} öğe desteklenmiyor, atlandı)"
        self.status.showMessage(msg + ".")

    def _title(self):
        name = os.path.basename(self.project_path) if self.project_path else "Yeni proje"
        mark = " *" if self.doc.modified else ""
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION} — {name}{mark}")

    def _confirm_discard(self, action_text):
        """Kaydedilmemiş değişiklik varsa kullanıcıya sorar. True dönerse işlem sürebilir."""
        if not (self.doc.modified and self.doc.entities):
            return True
        r = QMessageBox.question(self, "Kaydedilmemiş değişiklikler",
                                 f"Kaydedilmemiş değişiklikler var. {action_text} önce kaydedilsin mi?",
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
                                 QMessageBox.Save)
        if r == QMessageBox.Save:
            return self.save_project()
        return r == QMessageBox.Discard

    def collect_settings(self) -> dict:
        d = {k: float(getattr(self, k).value()) for k in self.SPIN_KEYS}
        d.update({k: bool(getattr(self, k).isChecked()) for k in self.CHECK_KEYS})
        d["cb_prep"] = self.cb_prep.currentIndex()
        d["mode"] = "auto" if self.rb_auto.isChecked() else ("centerline" if self.rb_center.isChecked() else "outline")
        d["grid"] = bool(self.act_grid.isChecked())
        d["snap"] = bool(self.act_snap.isChecked())
        return d

    def apply_settings(self, d: dict):
        for k in self.SPIN_KEYS:
            if k in d:
                getattr(self, k).setValue(int(d[k]) if k == "sp_thr" else d[k])
        for k in self.CHECK_KEYS:
            if k in d:
                getattr(self, k).setChecked(bool(d[k]))
        if "cb_prep" in d:
            self.cb_prep.setCurrentIndex(int(d["cb_prep"]))
        {"auto": self.rb_auto, "centerline": self.rb_center, "outline": self.rb_outline}.get(
            d.get("mode", "auto"), self.rb_auto).setChecked(True)
        self.act_grid.setChecked(bool(d.get("grid", False)))
        self.act_snap.setChecked(bool(d.get("snap", False)))
        self.toggle_grid()
        self.toggle_snap()

    def save_project(self, as_new=False) -> bool:
        path = self.project_path
        if as_new or not path:
            path, _ = QFileDialog.getSaveFileName(self, "Projeyi kaydet",
                                                  os.path.join(self.last_dir, "proje" + project_io.EXT),
                                                  "ARI Proje (*.ariv)")
            if not path:
                return False
            if not path.lower().endswith(project_io.EXT):
                path += project_io.EXT
        try:
            project_io.save_project(path, self.doc, self.prep, self.collect_settings())
        except Exception as ex:
            QMessageBox.critical(self, "Kaydedilemedi", f"{path}\n\n{ex}")
            return False
        self.project_path = path
        self.last_dir = os.path.dirname(path)
        self.doc.modified = False
        self._update_stats()
        self.status.showMessage(f"Proje kaydedildi: {os.path.basename(path)}")
        return True

    def open_project(self, path=None):
        if self.thread is not None and self.thread.isRunning():
            return
        if not self._confirm_discard("Projeyi açmadan"):
            return
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "Proje aç", self.last_dir, "ARI Proje (*.ariv)")
        if not path:
            return
        try:
            data = project_io.load_project(path)
        except ValueError as ex:
            QMessageBox.critical(self, "Proje açılamadı", str(ex))
            return
        self._apply_project(data, path)

    def _apply_project(self, data, path):
        self.apply_settings(data["settings"])
        self.doc.work_w, self.doc.work_h = data["work_w"], data["work_h"]
        self.prep = data["prep"]
        self.doc.set_entities(data["entities"])
        self.doc.modified = False
        self.project_path = path
        self.last_dir = os.path.dirname(path)
        if self.prep is not None:
            ow, oh = self.prep.orig_size
            self.lbl_img.setText(f"{self.prep.path or 'görsel'}\n{ow} × {oh} piksel")
            self._set_background(self.doc.work_w, self.doc.work_h)
        else:
            self.lbl_img.setText("Görsel yüklenmedi\nJPG, PNG, BMP, TIFF, WEBP")
            self.view.set_background(None, (0.0, 0.0, self.doc.work_w, self.doc.work_h))
        self.view.set_markers([])
        self.refresh(keep_selection=False)
        self.view.fit()
        self.status.showMessage(f"Proje açıldı: {os.path.basename(path)}")

    def _exit_to_select(self):
        self.act_select.setChecked(True)
        self.set_tool("select")

    def start_polygon(self):
        n, ok = QInputDialog.getInt(self, "Çokgen", "Kenar sayısı:", self.view.shape_sides, 3, 64)
        if not ok:
            return
        self.view.shape_sides = n
        self.set_tool("polygon")

    def toggle_osnap(self):
        self.view.osnap_on = self.act_osnap.isChecked()
        self.view.viewport().update()

    def toggle_guides(self):
        self.view.guides_on = self.act_guides.isChecked()
        self.view.viewport().update()

    def modify_hover(self, x, y):
        """Canlı taşıma/kopyalama: temel nokta seçildikten sonra imleci izleyen hayalet önizleme."""
        m = getattr(self, "_mod", None)
        if not m or m["mode"] not in ("move", "copy") or len(m["pts"]) != 1:
            self.view.clear_ghost()
            return
        b = m["pts"][0]
        dx, dy = x - b[0], y - b[1]
        self.view.set_ghost([T.translate(e, dx, dy) for e in self._sel_entities()])

    def toggle_grid(self):
        self.view.show_grid = self.act_grid.isChecked()
        self.view.viewport().update()
        self._on_view_changed()

    def toggle_snap(self):
        self.view.snap_on = self.act_snap.isChecked()
        self._on_view_changed()

    def set_grid(self, v):
        self.view.grid_mm = float(v)
        self.view.viewport().update()
        self._on_view_changed()

    def to_curve_selected(self):
        ids = set(self.view.selected_uids())
        todo = [e for e in self.doc.entities if e.uid in ids and not e.curve]
        if not todo:
            self.status.showMessage("Eğriye çevrilecek çizgi seçili değil.")
            return
        self.doc.checkpoint("Eğriye çevir")
        for e in todo:
            bezier_engine.to_curve(e)
        self.refresh(select_uids=list(ids))
        self.status.showMessage(f"{len(todo)} çizgi eğriye çevrildi.")

    def to_polyline_selected(self):
        ids = set(self.view.selected_uids())
        todo = [e for e in self.doc.entities if e.uid in ids and e.curve]
        if not todo:
            self.status.showMessage("Çizgiye çevrilecek eğri seçili değil.")
            return
        self.doc.checkpoint("Çizgiye çevir")
        for e in todo:
            bezier_engine.to_polyline(e)
        self.refresh(select_uids=list(ids))
        self.status.showMessage(f"{len(todo)} eğri çizgiye çevrildi.")

    def _single_node(self):
        hs = [h for h in self.view.selected_handles() if h.kind == "a"]
        if len(hs) != 1:
            return None
        e = self.doc.by_uid(hs[0].uid)
        if e is None or not e.curve or e.anchors is None:
            return None
        return e, hs[0].idx

    @staticmethod
    def _spin_radius(r):
        if r == 0:
            return 0.0
        return 99999.0 if math.isinf(r) else min(r, 99999.0)

    @staticmethod
    def _radius_text(r):
        if math.isinf(r):
            return "düz / uç"
        if r == 0:
            return "keskin"
        return f"{r:.2f} mm"

    def update_node_panel(self):
        sel = self._single_node()
        self._node_panel_busy = True
        try:
            for w_ in (self.cb_ntype, self.sp_angle, self.sp_rad_out, self.sp_rad_in):
                w_.setEnabled(sel is not None)
            if sel is None:
                self.lbl_node.setText("Düğüm özelliği için Düğüm aracıyla eğri çizginin tek bir düğümünü seçin.")
                return
            e, i = sel
            bezier_engine.ensure(e)
            self.cb_ntype.setCurrentIndex(int(e.ntype[i]))
            out = e.hout[i]
            ang = math.degrees(math.atan2(out[1], out[0])) if np.linalg.norm(out) > 1e-9 else 0.0
            self.sp_angle.setValue(ang)
            ro = bezier_engine.radius(e, i, "out")
            ri = bezier_engine.radius(e, i, "in")
            self.sp_rad_out.setValue(self._spin_radius(ro))
            self.sp_rad_in.setValue(self._spin_radius(ri))
            self.lbl_node.setText(f"Düğüm {i + 1} / {len(e.anchors)} · yarıçap giden: {self._radius_text(ro)}, "
                                  f"gelen: {self._radius_text(ri)}")
        finally:
            self._node_panel_busy = False

    def node_panel_edited(self, what):
        if self._node_panel_busy:
            return
        sel = self._single_node()
        if sel is None:
            return
        e, i = sel
        self.doc.checkpoint("Düğüm özelliği")
        try:
            if what == "type":
                bezier_engine.set_ntype(e, i, self.cb_ntype.currentIndex())
            elif what == "angle":
                bezier_engine.set_angle(e, i, self.sp_angle.value())
            elif what in ("rad_out", "rad_in"):
                side = "out" if what == "rad_out" else "in"
                v = self.sp_rad_out.value() if side == "out" else self.sp_rad_in.value()
                if v <= 0.001:
                    bezier_engine.set_handle(e, i, "o" if side == "out" else "i", (0.0, 0.0))
                else:
                    bezier_engine.set_radius(e, i, side, v)
        except ValueError as ex:
            self.status.showMessage(str(ex))
        self.view.refresh_entity(e.uid)

    def _on_selection(self, uids):
        self.sel_label.setText(f"Seçili: {len(uids)}")

    def refresh(self, **kw):
        self.view.refresh(**kw)
        self._update_stats()

    # ====================================================== görsel aç / vektörleştir
    def open_image(self, path=None):
        if not path:
            flt = "Görseller (*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp);;Tüm dosyalar (*.*)"
            path, _ = QFileDialog.getOpenFileName(self, "Görsel seç", self.last_dir, flt)
        if not path:
            return False
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            self.prep = load_image(path)
        except Exception as ex:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "Görsel açılamadı", f"{path}\n\n{ex}")
            return False
        QApplication.restoreOverrideCursor()
        self.img_path = path
        self.last_dir = os.path.dirname(path)
        self.settings.setValue("last_dir", self.last_dir)
        ow, oh = self.prep.orig_size
        self.lbl_img.setText(f"{os.path.basename(path)}\n{ow} × {oh} piksel"
                             + (" (şeffaf)" if self.prep.alpha is not None else ""))
        self._set_background(self.sp_w.value(), self.sp_h.value())
        self.refresh(keep_selection=False)
        self.view.fit()
        self.status.showMessage("Görsel yüklendi. 'Vektörleştir' düğmesine basın.")
        return True

    def _set_background(self, W, H):
        if self.prep is None:
            return
        h, w = self.prep.rgb.shape[:2]
        m = self.sp_m.value()
        s = min((W - 2 * m) / w, (H - 2 * m) / h)
        rect = ((W - w * s) / 2, (H - h * s) / 2, w * s, h * s)
        img = QImage(self.prep.rgb.data, w, h, 3 * w, QImage.Format_RGB888).copy()
        self.doc.work_w, self.doc.work_h = W, H
        self.doc.image_rect = rect
        self.view.set_background(QPixmap.fromImage(img), rect)

    def vectorize(self, sync=False):
        if self.prep is None:
            QMessageBox.information(self, "Görsel yok", "Önce bir görsel açın.")
            return
        p = self.get_params()
        self._busy(True)
        self.status.showMessage("Vektörleştiriliyor… (büyük/fotoğraf görsellerde 10-20 sn sürebilir)")
        self.thread = VectorizeThread(self.prep, p, self)
        self.thread.done.connect(self._vec_done)
        self.thread.failed.connect(self._vec_failed)
        self.thread.start()
        if sync:
            self.thread.wait()
            QApplication.processEvents()

    def _vec_failed(self, tb):
        self._busy(False)
        self.status.showMessage("Vektörleştirme başarısız.")
        QMessageBox.critical(self, "Hata", tb[-1500:])

    def _vec_done(self, r):
        self._busy(False)
        self.last_result = r
        self.apply_entities(r.entities, r)
        self.lbl_auto.setText(f"Kullanılan yöntem: {r.mode_used}\n{r.reason}")
        self.log([f"— {os.path.basename(self.img_path)} → {r.mode_used} ({r.seconds:.1f} sn)"] + r.log)
        self.status.showMessage(f"Tamamlandı: {len(r.entities)} parça ({r.mode_used}). "
                                f"Önizlemede düzenleyip DXF kaydedebilirsiniz.")

    def apply_entities(self, ents, r=None):
        p = self.get_params()
        self.doc.work_w, self.doc.work_h = p.work_w, p.work_h
        self._set_background(p.work_w, p.work_h)
        self.doc.checkpoint("Vektörleştir")
        self.doc.entities.extend([bezier_engine.to_curve(e.copy()) for e in ents])
        self.view.set_markers([])
        self.refresh(keep_selection=False)
        self.view.fit()

    def compare_modes(self):
        if self.prep is None:
            QMessageBox.information(self, "Görsel yok", "Önce bir görsel açın.")
            return
        self._busy(True)
        self.status.showMessage("Üç mod karşılaştırma için işleniyor…")
        self.cmp_thread = MultiThread(self.prep, self.get_params(), self)
        self.cmp_thread.done.connect(self._cmp_done)
        self.cmp_thread.failed.connect(self._vec_failed)
        self.cmp_thread.start()

    def _cmp_done(self, res):
        self._busy(False)
        p = self.get_params()
        dlg = CompareDialog(res, p.work_w, p.work_h, self)
        self.compare_dialog = dlg
        if dlg.exec() and dlg.chosen:
            r = res[dlg.chosen]
            self.last_result = r
            self.apply_entities(r.entities, r)
            self.lbl_auto.setText(f"Kullanılan yöntem: {r.mode_used}")
            self.log([f"Karşılaştırmadan seçildi: {dlg.chosen} → {r.mode_used}"] + r.log)

    # ====================================================== düzenleme
    def set_tool(self, t):
        self.view.set_tool(t)
        self._hint({"select": "Seçme: tıkla veya çerçeve çiz. Shift ile ekle.",
                                 "node": "Düğüm: bir çizgiyi seç, kırmızı noktaları sürükle; Düğüm sil ile kaldır.",
                                 "split": "Böl: bir çizginin üzerinde bölmek istediğin yere tıkla.",
                                 "pan": "Kaydır: sürükle. (Orta fare tuşu her zaman kaydırır.)",
                                 "polyline": "Çoklu çizgi: tıklayarak nokta ekleyin. Space/Enter veya sağ tık bitirir, Esc iptal eder.",
                                 "line": "Düz çizgi: iki nokta tıklayın. Esc iptal eder.",
                                 "circle": "Daire: merkezi, sonra yarıçap noktasını tıklayın.",
                                 "rect": "Dikdörtgen: iki köşe noktasını tıklayın.",
                                 "arc": "Yay: başlangıç, üzerinden geçen ve bitiş noktasını tıklayın.",
                                 "ellipse": "Elips: merkez, yatay eksen ucu, sonra dikey yarıçap noktasını tıklayın.",
                                 "measure": "Ölçü: nokta tıklayın. Esc sonuçları temizler.",
                                 "catline": "Catline: noktaları tıklayın. Space/Enter/sağ tık bitirir, Esc iptal eder.",
                                 "hline": "Yatay çizgi: başlangıç ve bitiş noktasını tıklayın (Esc iptal).",
                                 "vline": "Dikey çizgi: başlangıç ve bitiş noktasını tıklayın (Esc iptal).",
                                 "polygon": "Çokgen: merkezi, sonra köşe noktasını tıklayın (Esc iptal)."}.get(t, ""))

    def delete_selected(self):
        if self.view.tool == "node" and self.view.selected_handles():
            return self.delete_nodes()
        uids = self.view.selected_uids()
        if not uids:
            self.status.showMessage("Silinecek bir şey seçili değil.")
            return
        self.doc.delete(uids)
        self.refresh(keep_selection=False)
        self.status.showMessage(f"{len(uids)} parça silindi (Ctrl+Z ile geri alınır).")

    def undo(self):
        if self.doc.undo():
            self.refresh(keep_selection=False)
            self.status.showMessage("Geri alındı.")
        else:
            self.status.showMessage("Geri alınacak işlem yok.")

    def redo(self):
        if self.doc.redo():
            self.refresh(keep_selection=False)
            self.status.showMessage("Yinelendi.")
        else:
            self.status.showMessage("Yinelenecek işlem yok.")

    def _sel_entities(self):
        ids = set(self.view.selected_uids())
        return [e for e in self.doc.entities if e.uid in ids]

    def delete_nodes(self):
        hs = self.view.selected_handles()
        if not hs:
            self.status.showMessage("Düğüm aracında silinecek kırmızı noktaları seçin.")
            return
        self.doc.checkpoint("Düğüm sil")
        by = {}
        for h in hs:
            if h.kind == "a":
                by.setdefault(h.uid, []).append(h.idx)
        n = 0
        for uid, idxs in by.items():
            e = self.doc.by_uid(uid)
            for i in sorted(idxs, reverse=True):
                if edit_ops.delete_node(e, i):
                    n += 1
        self.refresh(select_uids=list(by))
        self.status.showMessage(f"{n} düğüm silindi.")

    def do_split(self, uid, x, y):
        e = self.doc.by_uid(uid)
        if e is None:
            return
        parts = edit_ops.split_entity(e, (x, y))
        if len(parts) == 1 and parts[0] is e:
            self.status.showMessage("Bu noktadan bölünemez (uç nokta).")
            return
        if e.curve:
            parts = [bezier_engine.to_curve(q) for q in parts]
        self.doc.checkpoint("Böl")
        i = next(k for k, x in enumerate(self.doc.entities) if x is e)
        self.doc.entities[i:i + 1] = parts
        self.refresh(select_uids=[p.uid for p in parts])
        self.status.showMessage("Çizgi bölündü." if len(parts) > 1 else "Kapalı kontur bu noktadan açıldı.")

    def merge_selected(self):
        sel = self._sel_entities()
        if len(sel) < 2:
            self.status.showMessage("Birleştirmek için en az 2 açık çizgi seçin.")
            return
        new, n = edit_ops.merge_entities(sel, tol=2.0)
        if any(q.curve for q in sel):
            new = [bezier_engine.to_curve(q) for q in new]
        if n == 0:
            self.status.showMessage("Seçili çizgilerin uçları birbirine 2 mm'den yakın değil. "
                                    "(Tam 2 çizgi seçerseniz mesafeye bakılmaz.)")
            return
        self.doc.checkpoint("Birleştir")
        ids = {e.uid for e in sel}
        keep = [e for e in self.doc.entities if e.uid not in ids]
        self.doc.entities = keep + new
        self.refresh(select_uids=[e.uid for e in new])
        self.status.showMessage(f"{n} birleştirme yapıldı.")

    def close_selected(self):
        sel = [e for e in self._sel_entities() if not e.closed]
        if not sel:
            self.status.showMessage("Kapatılacak açık çizgi seçili değil.")
            return
        self.doc.checkpoint("Kapat")
        n = sum(edit_ops.close_entity(e) for e in self.doc.entities if e.uid in {s.uid for s in sel})
        self.refresh()
        self.status.showMessage(f"{n} kontur kapatıldı.")

    def open_selected(self):
        ids = {e.uid for e in self._sel_entities() if e.closed}
        if not ids:
            self.status.showMessage("Açılacak kapalı kontur seçili değil.")
            return
        self.doc.checkpoint("Aç")
        n = sum(edit_ops.open_entity(e) for e in self.doc.entities if e.uid in ids)
        self.refresh()
        self.status.showMessage(f"{n} kontur açıldı.")

    def smooth_selected(self):
        ids = {e.uid for e in self._sel_entities()}
        if not ids:
            self.status.showMessage("Yumuşatılacak çizgi seçin.")
            return
        self.doc.checkpoint("Yumuşat")
        for e in self.doc.entities:
            if e.uid in ids:
                edit_ops.smooth_entity(e, max(0.2, self.sp_smooth.value()))
                edit_ops.simplify_entity(e, self.sp_tol.value())
        self.refresh()
        self.status.showMessage(f"{len(ids)} parça yumuşatıldı.")

    def simplify_selected(self):
        ids = {e.uid for e in self._sel_entities()}
        if not ids:
            self.status.showMessage("Sadeleştirilecek çizgi seçin.")
            return
        self.doc.checkpoint("Sadeleştir")
        before = sum(len(e.pts) for e in self.doc.entities if e.uid in ids)
        for e in self.doc.entities:
            if e.uid in ids:
                edit_ops.simplify_entity(e, max(self.sp_tol.value() * 2, 0.05))
        after = sum(len(e.pts) for e in self.doc.entities if e.uid in ids)
        self.refresh()
        self.status.showMessage(f"Düğüm sayısı {before} → {after}")

    def invert_selection(self):
        sel = set(self.view.selected_uids())
        self.view.select_uids([e.uid for e in self.doc.entities if e.uid not in sel])

    def delete_short(self):
        lim = self.sp_short.value()
        uids = [e.uid for e in self.doc.entities if e.length < lim]
        if not uids:
            self.status.showMessage(f"{lim:g} mm'den kısa parça yok.")
            return
        self.doc.delete(uids, "Kısa parça sil")
        self.refresh(keep_selection=False)
        self.status.showMessage(f"{len(uids)} kısa parça silindi.")

    def auto_clean(self):
        if not self.doc.entities:
            return
        self.doc.checkpoint("Otomatik temizle")
        p = self.get_params()
        n0 = len(self.doc.entities)
        ents, rep = cleanup.clean(self.doc.entities, p)
        self.doc.entities = ents
        self.refresh(keep_selection=False)
        self.log(["— Otomatik temizlik"] + rep)
        self.status.showMessage(f"Temizlik: {n0} → {len(ents)} parça")

    def find_doubles(self):
        if not self.doc.entities:
            return
        tol = self.sp_dbl.value()
        red = cleanup.find_redundant(self.doc.entities, tol, 0.85)
        uids = [self.doc.entities[i].uid for i in sorted(red)]
        if not uids:
            self.status.showMessage(f"{tol:g} mm içinde çift/üst üste çizgi bulunamadı.")
            self.view.select_uids([])
            return
        self.view.select_uids(uids)
        self.status.showMessage(f"{len(uids)} çift/üst üste çizgi seçildi (fazlalık olan kısalar). "
                                f"Silmek için Del tuşuna basın.")
        self.log(f"Çift çizgi taraması ({tol:g} mm): {len(uids)} parça seçildi")

    def toggle_bg(self):
        self.view.show_background = self.act_bg.isChecked()
        self.view.refresh()

    def toggle_final(self):
        self.view.final_preview = self.act_final.isChecked()
        self.view.refresh()

    # ====================================================== CNC raporu
    def run_cnc_check(self):
        if not self.doc.entities:
            QMessageBox.information(self, "Boş çizim", "Önce bir görseli vektörleştirin.")
            return None
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            rep = cnc_check.run_check(self.doc.entities, self.sp_tool.value())
        finally:
            QApplication.restoreOverrideCursor()
        self.report = rep
        self.txt_summary.setPlainText("\n".join(rep.summary))
        self.lst_issues.clear()
        marks = []
        icons = {"hata": "⛔", "uyarı": "⚠", "bilgi": "ℹ"}
        for i in rep.issues:
            it = QListWidgetItem(f"{icons[i.severity]} [{i.group}] {i.msg}")
            it.setData(Qt.UserRole, i)
            self.lst_issues.addItem(it)
            if i.xy:
                marks.append((i.xy[0], i.xy[1], i.severity))
        self.view.set_markers(marks)
        self.status.showMessage(f"CNC kontrolü tamam: {len(rep.issues)} bulgu.")
        return rep

    def goto_issue(self, item):
        i = item.data(Qt.UserRole)
        if i.xy:
            self.view.zoom_to(*i.xy, size_mm=40)
        self.view.select_uids(list(i.uids))

    def save_report(self):
        if not self.report:
            self.run_cnc_check()
        if not self.report:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Raporu kaydet", os.path.join(self.last_dir, "cnc_rapor.txt"),
                                              "Metin (*.txt)")
        if path:
            lines = list(self.report.summary) + [""] + [f"[{i.group}/{i.severity}] {i.msg}"
                                                       + (f" @({i.xy[0]:.1f},{i.xy[1]:.1f})" if i.xy else "")
                                                       for i in self.report.issues]
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))

    # ====================================================== DXF
    def save_dxf(self, path=None, interactive=True):
        if not self.doc.entities:
            QMessageBox.information(self, "Boş çizim", "Kaydedilecek çizim yok.")
            return None
        rep = cnc_check.run_check(self.doc.entities, self.sp_tool.value())
        self.report = rep
        n_dup = rep.count("tekrar")
        n_geo = sum(1 for i in rep.issues if i.group == "geometri")
        n_tool = sum(1 for i in rep.issues if i.group == "takim")
        if interactive:
            msg = (f"Son kontrol:\n• {len(self.doc.entities)} parça\n• Geometrik bulgu: {n_geo} "
                   f"(tekrar eden çizgi: {n_dup})\n• Takım yolu uyarısı: {n_tool}\n\n"
                   "Önizlemede gördüğünüz çizim DXF'e yazılacak. Devam edilsin mi?")
            if n_dup:
                msg += "\n\nUyarı: Üst üste binen çizgiler var. 'Otomatik temizle' ile giderebilirsiniz."
            if QMessageBox.question(self, "DXF kaydet", msg) != QMessageBox.Yes:
                return None
        if path is None:
            suggested = default_name(self.last_dir)
            path, _ = QFileDialog.getSaveFileName(self, "DXF kaydet", suggested, "DXF (*.dxf)", "",
                                                  QFileDialog.DontConfirmOverwrite)
            if not path:
                return None
        if not path.lower().endswith(".dxf"):
            path += ".dxf"
        out = export_dxf(self.doc.entities, path, self.doc.work_w, self.doc.work_h, self.ck_frame.isChecked(),
                         "R2007" if self.cb_ver.currentIndex() == 0 else "R2000",
                         splines=self.ck_spline.isChecked())
        self.last_dir = os.path.dirname(out)
        self.settings.setValue("last_dir", self.last_dir)
        v = verify_dxf(out)
        txt = (f"Kaydedildi: {out}\nSürüm: {v['version']} ({v['acadver']}), birim kodu: {v['insunits']} (4 = mm)\n"
               f"{v['entities']} parça, çizim boyutu {v.get('width', 0):.2f} × {v.get('height', 0):.2f} mm "
               f"(çalışma alanı {self.doc.work_w:g} × {self.doc.work_h:g} mm)")
        self.log("— " + txt)
        self.status.showMessage("DXF kaydedildi: " + os.path.basename(out))
        if interactive:
            QMessageBox.information(self, "DXF kaydedildi", txt)
        return out

    def closeEvent(self, ev):
        if not self._confirm_discard("Programdan çıkmadan"):
            ev.ignore()
            return
        self.settings.setValue("layout_state_v38", self.saveState())
        for t in (self.thread, getattr(self, "cmp_thread", None)):
            if t is not None and t.isRunning():
                t.wait(3000)
        super().closeEvent(ev)
