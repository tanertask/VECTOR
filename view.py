"""Vektör önizleme ve düzenleme görünümü (PySide6 QGraphicsView)."""
from __future__ import annotations
import math
import numpy as np
from .. import bezier_engine
from .. import shapes
from .. import measure as M

DRAW_TOOLS = {"polyline", "catline", "line", "circle", "rect", "arc", "ellipse", "hline", "vline", "polygon"}
POLY_TOOLS = {"polyline", "catline"}     # noktalar sonunda Space/Enter/sağ tık ile bitirilenler


def selection_mode_for(dx: float):
    """Sağdan sola (dx<0): Crossing, sınıra değen nesneler. Soldan sağa (dx>0): Window, tamamen içindekiler."""
    return Qt.ContainsItemShape if dx > 0 else Qt.IntersectsItemShape
SHAPE_REQ = shapes.REQUIRED
from PySide6.QtCore import Qt, QPointF, QRectF, Signal, QEvent
from PySide6.QtGui import (QPainter, QPainterPath, QPen, QColor, QBrush, QPixmap, QImage,
                           QMouseEvent, QPainterPathStroker)
from PySide6.QtWidgets import (QGraphicsLineItem, QGraphicsSimpleTextItem, QGraphicsView, QGraphicsScene, QGraphicsPathItem, QGraphicsRectItem,
                               QGraphicsPixmapItem, QGraphicsEllipseItem, QGraphicsItem)

C_NORMAL = QColor("#1A73E8")
C_SEL = QColor("#FF2A4D")
C_HILITE = QColor("#4285F4")
C_FINAL = QColor("#F3F4F6")


def entity_path(ent) -> QPainterPath:
    p = QPainterPath()
    if (getattr(ent, "curve", False) and ent.anchors is not None and ent.hin is not None
            and len(ent.anchors) >= 2):
        A = ent.anchors
        n = len(A)
        p.moveTo(float(A[0][0]), float(A[0][1]))
        for i in range(n if ent.closed else n - 1):
            j = (i + 1) % n
            P1 = A[i] + ent.hout[i]
            P2 = A[j] + ent.hin[j]
            p.cubicTo(QPointF(P1[0], P1[1]), QPointF(P2[0], P2[1]), QPointF(A[j][0], A[j][1]))
        if ent.closed:
            p.closeSubpath()
        return p
    pts = ent.pts
    if len(pts) == 0:
        return p
    p.moveTo(float(pts[0][0]), float(pts[0][1]))
    for x, y in pts[1:]:
        p.lineTo(float(x), float(y))
    if ent.closed:
        p.closeSubpath()
    return p


class EntityItem(QGraphicsPathItem):
    def __init__(self, ent, view):
        super().__init__(entity_path(ent))
        self.ent, self.view = ent, view
        self.hilite = False
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setCursor(Qt.PointingHandCursor)

    def shape(self):
        sc = max(self.view.transform().m11(), 1e-6)
        st = QPainterPathStroker()
        st.setWidth(9.0 / sc)
        return st.createStroke(self.path())

    def boundingRect(self):
        sc = max(self.view.transform().m11(), 1e-6)
        return self.path().boundingRect().adjusted(-6 / sc, -6 / sc, 6 / sc, 6 / sc)

    def paint(self, painter, option, widget=None):
        if self.view.final_preview:
            col, w = C_FINAL, 1.6
        elif self.isSelected():
            col, w = C_SEL, 2.4
        elif self.hilite:
            col, w = C_HILITE, 2.4
        else:
            col, w = C_NORMAL, 1.4
        pen = QPen(col, w)
        pen.setCosmetic(True)
        pen.setJoinStyle(Qt.RoundJoin)
        pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.drawPath(self.path())
        ent = self.ent
        if (self.view.tool == "node" and self.isSelected() and getattr(ent, "curve", False)
                and ent.anchors is not None and ent.hin is not None):
            gp = QPen(QColor("#4285F4"), 1.0)
            gp.setCosmetic(True)
            painter.setPen(gp)
            for i, A in enumerate(ent.anchors):
                for vec in (ent.hin[i], ent.hout[i]):
                    if np.linalg.norm(vec) > 1e-9:
                        painter.drawLine(QPointF(A[0], A[1]), QPointF(A[0] + vec[0], A[1] + vec[1]))


class NodeHandle(QGraphicsRectItem):
    """kind: 'a' düğüm (kare), 'i' gelen tutamaç, 'o' giden tutamaç (küçük daire)."""

    def __init__(self, view, uid, idx, x, y, kind="a"):
        r = 4 if kind == "a" else 3
        super().__init__(-r, -r, 2 * r, 2 * r)
        self.view, self.uid, self.idx, self.kind = view, uid, idx, kind
        self.setPos(x, y)
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemIsSelectable |
                      QGraphicsItem.ItemIgnoresTransformations | QGraphicsItem.ItemSendsGeometryChanges)
        self._base_brush = QColor("#FFFFFF") if kind == "a" else QColor("#2F333B")
        self.setBrush(QBrush(self._base_brush))
        self.setPen(QPen(QColor("#FF2A4D") if kind == "a" else QColor("#4285F4"), 1.5))
        self.setZValue(50)
        self.setCursor(Qt.SizeAllCursor)

    def mousePressEvent(self, ev):
        self.view.begin_node_drag()
        super().mousePressEvent(ev)

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemSelectedHasChanged:
            self.setBrush(QBrush(QColor("#FF2A4D") if value and self.kind == "a"
                                 else (QColor("#4285F4") if value else self._base_brush)))
            self.view.node_sel_changed()
        if change == QGraphicsItem.ItemPositionHasChanged:
            self.view.node_moved(self)
        return super().itemChange(change, value)


class VectorView(QGraphicsView):
    selectionUidsChanged = Signal(list)
    viewChanged = Signal()
    polylineFinished = Signal(list)
    shapeFinished = Signal(str, list)
    nodeSelectionChanged = Signal()
    measureDone = Signal(str, str)
    measurePreview = Signal(str)
    modifyClick = Signal(float, float)
    modifyEnd = Signal()
    modifyHover = Signal(float, float)
    toolExit = Signal()
    filesDropped = Signal(list)
    cursorMoved = Signal(float, float)
    splitRequested = Signal(int, float, float)
    documentEdited = Signal()

    def __init__(self, doc, parent=None):
        super().__init__(parent)
        self.doc = doc
        self.scene_ = QGraphicsScene(self)
        self.setScene(self.scene_)
        self.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setBackgroundBrush(QBrush(QColor("#24272C")))
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        self.setMouseTracking(True)
        self.tool = "select"
        self._pl_pts = []
        self._pl_cursor = None
        self._pl_preview = None
        self.show_grid = False
        self._syncing = False
        self.measure_mode = "dist"
        self._m_preview = []
        self.persist_uid = None      # son çizilen şeklin tutamaçları görünür kalır
        self.shape_sides = 6         # çokgen kenar sayısı
        self.osnap_on = False
        self.guides_on = False
        self._guides = []            # sonsuz yardımcı çizgiler: ("h", y) / ("v", x)
        self._cursor_scene = None
        self._ghost_items = []
        self._snap_item = None
        self._press_vp = None
        self.setAcceptDrops(True)
        self._m_pts = []
        self._m_items = []
        self.snap_on = False
        self.grid_mm = 10.0
        self.final_preview = False
        self.show_background = True
        self.bg_item = None
        self.bg_pix = None
        self.items_by_uid: dict[int, EntityItem] = {}
        self.handles: list[NodeHandle] = []
        self.markers: list = []
        self._marker_data = []
        self._panning = False
        self._rebuilding = False
        self.scene_.selectionChanged.connect(self._on_sel)
        self.set_tool("select")

    # ---------------- araçlar
    def set_tool(self, tool):
        if self.tool in DRAW_TOOLS and tool != self.tool:
            self.cancel_polyline()
        self.tool = tool
        self.clear_ghost()
        if tool in ("measure", "modify"):
            self.setDragMode(QGraphicsView.NoDrag)
            self.viewport().setCursor(Qt.CrossCursor)
            self._m_pts = []
            self.rebuild_handles()
            return
        if tool in DRAW_TOOLS:
            self.setDragMode(QGraphicsView.NoDrag)
            self.viewport().setCursor(Qt.CrossCursor)
            self.setFocus()
            self.rebuild_handles()
            return
        if tool == "pan":
            self.setDragMode(QGraphicsView.ScrollHandDrag)
        elif tool == "split":
            self.setDragMode(QGraphicsView.NoDrag)
            self.viewport().setCursor(Qt.CrossCursor)
        else:
            self.setDragMode(QGraphicsView.RubberBandDrag)
            self.viewport().unsetCursor()
        self.rebuild_handles()

    # ---------------- sahne
    def set_background(self, pixmap: QPixmap | None, rect):
        self.bg_pix = (pixmap, rect)
        self.refresh()

    # ---------------- çoklu çizgi (polyline)
    def _remove_preview(self):
        if self._pl_preview is not None:
            try:
                if self._pl_preview.scene() is self.scene_:
                    self.scene_.removeItem(self._pl_preview)
            except RuntimeError:
                pass
        self._pl_preview = None

    def _draw_preview(self):
        self._remove_preview()
        if self.tool not in DRAW_TOOLS or not self._pl_pts:
            return
        pts = list(self._pl_pts)
        cur = self._pl_cursor
        path = QPainterPath()
        req = SHAPE_REQ.get(self.tool)
        if req is not None and len(pts) == req - 1 and cur is not None:
            ent = shapes.build(self.tool, pts + [cur], sides=self.shape_sides)
            if ent is not None:
                path = entity_path(ent)
            else:
                path.moveTo(pts[-1][0], pts[-1][1])
                path.lineTo(cur[0], cur[1])
        elif self.tool == "catline":
            seq = pts + ([cur] if cur is not None else [])
            if len(seq) >= 2:
                S = shapes.catmull_centripetal(seq)
                path.moveTo(S[0][0], S[0][1])
                for x, y in S[1:]:
                    path.lineTo(x, y)
        else:
            seq = pts + ([cur] if cur is not None else [])
            path.moveTo(seq[0][0], seq[0][1])
            for x, y in seq[1:]:
                path.lineTo(x, y)
        if self.tool in ("circle", "ellipse") and pts:      # merkez işaretçisi (yalnızca önizleme)
            c = pts[0]
            sz = 3.0
            cross = QPainterPath()
            cross.moveTo(c[0] - sz, c[1])
            cross.lineTo(c[0] + sz, c[1])
            cross.moveTo(c[0], c[1] - sz)
            cross.lineTo(c[0], c[1] + sz)
            path.addPath(cross)
        item = QGraphicsPathItem(path)
        pen = QPen(QColor("#4285F4"), 1.6, Qt.DashLine)
        pen.setCosmetic(True)
        item.setPen(pen)
        item.setZValue(60)
        self.scene_.addItem(item)
        self._pl_preview = item

    def snap_point(self, x, y):
        cand = self._osnap_candidate(x, y)
        if cand is not None:
            return cand[0], cand[1]
        if self.snap_on:
            g = self.grid_mm
            return round(x / g) * g, round(y / g) * g
        return x, y

    def _osnap_candidate(self, x, y):
        """OSNAP: uç, orta, merkez noktası. Yakında bulunan en iyi aday (x, y, tür) ya da None."""
        if not self.osnap_on:
            return None
        tol = 12.0 / max(self.transform().m11(), 1e-6)
        best = None

        def consider(px, py, kind):
            nonlocal best
            d = math.hypot(px - x, py - y)
            if d <= tol and (best is None or d < best[0]):
                best = (d, float(px), float(py), kind)

        for e in self.doc.entities:
            if len(e.pts) < 2:
                continue
            if not e.closed:
                consider(e.pts[0][0], e.pts[0][1], "end")
                consider(e.pts[-1][0], e.pts[-1][1], "end")
                if not e.curve and len(e.pts) == 2:
                    m = (e.pts[0] + e.pts[1]) / 2
                    consider(m[0], m[1], "mid")
            if e.closed and e.curve and e.anchors is not None and len(e.anchors) == 4:
                c = e.anchors.mean(axis=0)
                consider(c[0], c[1], "center")
        return None if best is None else (best[1], best[2], best[3])

    def _update_osnap_marker(self, x, y):
        if self._snap_item is not None:
            try:
                if self._snap_item.scene() is self.scene_:
                    self.scene_.removeItem(self._snap_item)
            except RuntimeError:
                pass
            self._snap_item = None
        if not self.osnap_on:
            return
        cand = self._osnap_candidate(x, y)
        if cand is None:
            return
        it = QGraphicsRectItem(-4, -4, 8, 8)
        it.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
        it.setPen(QPen(QColor("#1A73E8"), 2))
        it.setBrush(QBrush(Qt.NoBrush))
        it.setPos(cand[0], cand[1])
        it.setZValue(80)
        self.scene_.addItem(it)
        self._snap_item = it

    # ---------------- kılavuz çizgileri (yalnızca görünüm; DXF'e yazılmaz)
    def add_guide(self, x, y):
        self._guides.append(("h", float(y)))
        self._guides.append(("v", float(x)))
        self.viewport().update()

    def clear_guides(self):
        self._guides = []
        self.viewport().update()

    def _draw_guides(self, painter, rect):
        pen = QPen(QColor("#4285F4"), 1)
        pen.setCosmetic(True)
        pen.setStyle(Qt.DashLine)
        painter.setPen(pen)
        for kind, v in self._guides:
            if kind == "h":
                painter.drawLine(QPointF(rect.left(), v), QPointF(rect.right(), v))
            else:
                painter.drawLine(QPointF(v, rect.top()), QPointF(v, rect.bottom()))
        if self.guides_on and self._cursor_scene is not None:
            cx, cy = self._cursor_scene
            solid = QPen(QColor("#4285F4"), 1)
            solid.setCosmetic(True)
            painter.setPen(solid)
            painter.drawLine(QPointF(rect.left(), cy), QPointF(rect.right(), cy))
            painter.drawLine(QPointF(cx, rect.top()), QPointF(cx, rect.bottom()))

    # ---------------- canlı taşıma (hayalet önizleme)
    def set_ghost(self, ents):
        self.clear_ghost()
        for e in ents:
            item = QGraphicsPathItem(entity_path(e))
            pen = QPen(QColor("#4285F4"), 1.4, Qt.DashLine)
            pen.setCosmetic(True)
            item.setPen(pen)
            item.setZValue(65)
            self.scene_.addItem(item)
            self._ghost_items.append(item)

    def clear_ghost(self):
        for it in self._ghost_items:
            try:
                if it.scene() is self.scene_:
                    self.scene_.removeItem(it)
            except RuntimeError:
                pass
        self._ghost_items = []

    # ---------------- sürükle-bırak (dosyalar pencereye ya da çizim alanına bırakılabilir)
    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()
        else:
            super().dragEnterEvent(ev)

    def dragMoveEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()
        else:
            super().dragMoveEvent(ev)

    def dropEvent(self, ev):
        paths = [u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()]
        if paths:
            ev.acceptProposedAction()
            self.filesDropped.emit(paths)
        else:
            super().dropEvent(ev)

    def drawForeground(self, painter, rect):
        super().drawForeground(painter, rect)
        self._draw_guides(painter, rect)
        if not self.show_grid:
            return
        g = self.grid_mm
        W, H = self.doc.work_w, self.doc.work_h
        pen = QPen(QColor("#343840"), 0)
        pen.setCosmetic(True)
        painter.setPen(pen)
        x = max(0.0, math.floor(rect.left() / g) * g)
        while x <= min(W, rect.right()):
            painter.drawLine(QPointF(x, max(0.0, rect.top())), QPointF(x, min(H, rect.bottom())))
            x += g
        y = max(0.0, math.floor(rect.top() / g) * g)
        while y <= min(H, rect.bottom()):
            painter.drawLine(QPointF(max(0.0, rect.left()), y), QPointF(min(W, rect.right()), y))
            y += g

    def polyline_add_point(self, x, y):
        x, y = self.snap_point(x, y)
        if not self._pl_pts and self.persist_uid is not None:
            self.persist_uid = None          # yeni çizim başladı: önceki şeklin tutamaçları gizlenir
            self.rebuild_handles()
        self._pl_pts.append((float(x), float(y)))
        if self.tool in SHAPE_REQ and len(self._pl_pts) == SHAPE_REQ[self.tool]:
            kind, pts = self.tool, [list(q) for q in self._pl_pts]
            self.cancel_polyline()
            self.shapeFinished.emit(kind, pts)
            return
        self._draw_preview()

    def finish_polyline(self):
        """Çizgiyi bitirir. Nokta sayısı 2'den azsa boş liste gönderilir (iptal)."""
        if self.tool in SHAPE_REQ:          # şekiller yalnızca tamamlanınca oluşur; Enter/sağ tık iptal eder
            self.cancel_polyline()
            self.polylineFinished.emit([])
            return
        pts = self._pl_pts
        self._pl_pts = []
        self._pl_cursor = None
        self._remove_preview()
        self.polylineFinished.emit([list(q) for q in pts] if len(pts) >= 2 else [])

    def cancel_polyline(self):
        self._pl_pts = []
        self._pl_cursor = None
        self._remove_preview()

    def undo_polyline_point(self):
        if self._pl_pts:
            self._pl_pts.pop()
            self._draw_preview()

    def keyPressEvent(self, ev):
        k = ev.key()
        if self.tool == "measure" and k == Qt.Key_Escape:
            self._m_pts = []
            self.clear_measure()
            ev.accept()
            return
        if self.tool == "modify" and k == Qt.Key_Escape:
            self.modifyEnd.emit()
            ev.accept()
            return
        if self.tool in DRAW_TOOLS:
            if k in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter) and self.tool in POLY_TOOLS and self._pl_pts:
                self.finish_polyline()          # çizgi sırasında Space/Enter bitirir
                ev.accept()
                return
            if k == Qt.Key_Escape:
                self.cancel_polyline()
                self.toolExit.emit()
                ev.accept()
                return
            if k == Qt.Key_Backspace:
                self.undo_polyline_point()
                ev.accept()
                return
        if k == Qt.Key_Space:                    # bu dışındaki durumlarda Space her zaman Seç'i açar
            self.toolExit.emit()
            ev.accept()
            return
        super().keyPressEvent(ev)

    # ---------------- ölçüm (çizimi değiştirmez; sonuçlar geçici)
    MEASURE_NEED = {"dist": 2, "angle": 3, "area": 1}

    def _clear_preview(self):
        for it in self._m_preview:
            try:
                if it.scene() is self.scene_:
                    self.scene_.removeItem(it)
            except RuntimeError:
                pass
        self._m_preview = []

    def clear_measure(self):
        self._clear_preview()
        for it in self._m_items:
            try:
                if it.scene() is self.scene_:
                    self.scene_.removeItem(it)
            except RuntimeError:
                pass
        self._m_items = []

    def _measure_hover(self, x, y):
        """İmleç hareketinde canlı ölçü: mesafe (1. nokta sonrası), açı (2. nokta sonrası), alan (şekil üstünde)."""
        self._clear_preview()
        saved = self._m_items
        self._m_items = self._m_preview
        try:
            if self.measure_mode == "dist" and len(self._m_pts) == 1:
                p0 = self._m_pts[0]
                d, dx, dy = M.distance(p0, (x, y))
                self._m_line(p0, (x, y))
                self._m_text((p0[0] + x) / 2, (p0[1] + y) / 2, f"{d:.2f} mm")
                self.measurePreview.emit(f"Mesafe (canlı): {d:.2f} mm  (Δx {dx:.2f}, Δy {dy:.2f})")
            elif self.measure_mode == "angle" and len(self._m_pts) == 2:
                p0, p1 = self._m_pts
                a = M.angle(p0, p1, (x, y))
                if a is not None:
                    self._m_line(p1, p0)
                    self._m_line(p1, (x, y))
                    self._m_text(p1[0], p1[1], f"{a:.2f}°")
                    self.measurePreview.emit(f"Açı (canlı): {a:.2f}°")
            elif self.measure_mode == "area" and not self._m_pts:
                hit = M.closed_shape_at(self.doc.entities, (x, y))
                if hit is not None:
                    e, area, per = hit
                    item = QGraphicsPathItem(entity_path(e))
                    pen = QPen(QColor("#4285F4"), 1.4, Qt.DashLine)
                    pen.setCosmetic(True)
                    item.setPen(pen)
                    item.setZValue(70)
                    self.scene_.addItem(item)
                    self._m_items.append(item)
                    self._m_text(x, y, f"{area:.2f} mm²")
                    self.measurePreview.emit(f"Alan (canlı): {area:.2f} mm²  Çevre: {per:.2f} mm")
        finally:
            self._m_items = saved

    def measure_add_point(self, x, y):
        self._clear_preview()
        if not self._m_pts:
            self.clear_measure()
        self._m_pts.append((float(x), float(y)))
        if len(self._m_pts) < self.MEASURE_NEED[self.measure_mode]:
            return
        pts = self._m_pts
        self._m_pts = []
        self._show_measure(self.measure_mode, pts)

    def _m_text(self, x, y, text):
        t = QGraphicsSimpleTextItem(text)
        t.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
        t.setBrush(QBrush(QColor("#4285F4")))
        f = t.font()
        f.setPointSize(9)
        t.setFont(f)
        t.setPos(x, y)
        t.setZValue(70)
        self.scene_.addItem(t)
        self._m_items.append(t)

    def _m_line(self, a, b):
        ln = QGraphicsLineItem(a[0], a[1], b[0], b[1])
        pen = QPen(QColor("#4285F4"), 1.4)
        pen.setCosmetic(True)
        ln.setPen(pen)
        ln.setZValue(70)
        self.scene_.addItem(ln)
        self._m_items.append(ln)

    def _show_measure(self, mode, pts):
        self._clear_preview()
        if mode == "dist":
            d, dx, dy = M.distance(pts[0], pts[1])
            self._m_line(pts[0], pts[1])
            self._m_text((pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2, f"{d:.2f} mm")
            text = f"Mesafe: {d:.2f} mm  (Δx {dx:.2f}, Δy {dy:.2f})"
        elif mode == "angle":
            a = M.angle(pts[0], pts[1], pts[2])
            if a is None:
                text = "Açı hesaplanamadı: noktalar çakışık."
            else:
                self._m_line(pts[1], pts[0])
                self._m_line(pts[1], pts[2])
                self._m_text(pts[1][0], pts[1][1], f"{a:.2f}°")
                text = f"Açı: {a:.2f}°"
        else:
            hit = M.closed_shape_at(self.doc.entities, pts[0])
            if hit is None:
                text = "Bu noktada kapalı şekil yok."
                self._m_text(pts[0][0], pts[0][1], "kapalı şekil yok")
            else:
                e, area, per = hit
                item = QGraphicsPathItem(entity_path(e))
                pen = QPen(QColor("#4285F4"), 1.4, Qt.DashLine)
                pen.setCosmetic(True)
                item.setPen(pen)
                item.setZValue(70)
                self.scene_.addItem(item)
                self._m_items.append(item)
                self._m_text(pts[0][0], pts[0][1], f"{area:.2f} mm²")
                text = f"Alan: {area:.2f} mm²  Çevre: {per:.2f} mm"
        self.measureDone.emit(mode, text)

    def selected_uids(self):
        return [it.ent.uid for it in self.scene_.selectedItems() if isinstance(it, EntityItem)]

    def selected_handles(self):
        return [it for it in self.scene_.selectedItems() if isinstance(it, NodeHandle)]

    def refresh(self, keep_selection=True, select_uids=None):
        sel = set(self.selected_uids()) if keep_selection else set()
        if select_uids is not None:
            sel = set(select_uids)
        hil = {u for u, it in self.items_by_uid.items() if it.hilite}
        self._rebuilding = True
        self.scene_.clear()
        self._m_items = []
        self._m_preview = []
        self._ghost_items = []
        self._snap_item = None
        self.items_by_uid.clear()
        self.handles = []
        self.markers = []
        self.bg_item = None
        W, H = self.doc.work_w, self.doc.work_h
        frame = self.scene_.addRect(QRectF(0, 0, W, H), QPen(QColor("#8A909B"), 0, Qt.DashLine),
                                    QBrush(QColor("#24272C")))
        frame.setZValue(-20)
        if self.bg_pix and self.bg_pix[0] is not None and self.show_background and not self.final_preview:
            pm, (x, y, w, h) = self.bg_pix
            item = QGraphicsPixmapItem(pm)
            item.setTransformationMode(Qt.SmoothTransformation)
            item.setPos(x, y)
            item.setTransform(item.transform().scale(w / pm.width(), h / pm.height()))
            item.setOpacity(0.28)
            item.setZValue(-10)
            self.bg_item = item
            self.scene_.addItem(item)
        for e in self.doc.entities:
            it = EntityItem(e, self)
            it.hilite = e.uid in hil
            it.setZValue(1)
            self.scene_.addItem(it)
            self.items_by_uid[e.uid] = it
            if e.uid in sel:
                it.setSelected(True)
        self._rebuilding = False
        self._draw_markers()
        self._draw_preview()
        self.rebuild_handles()
        self.scene_.setSceneRect(QRectF(-20, -20, W + 40, H + 40))
        self.viewport().update()
        self._on_sel()

    def clear_hilite(self):
        for it in self.items_by_uid.values():
            it.hilite = False
        self.viewport().update()

    def hilite(self, uids):
        for it in self.items_by_uid.values():
            it.hilite = False
        for u in uids:
            if u in self.items_by_uid:
                self.items_by_uid[u].hilite = True
        self.viewport().update()

    def select_uids(self, uids):
        self._rebuilding = True
        self.scene_.clearSelection()
        for u in uids:
            it = self.items_by_uid.get(u)
            if it:
                it.setSelected(True)
        self._rebuilding = False
        self._on_sel()

    def select_all(self):
        self.select_uids([e.uid for e in self.doc.entities])

    def _on_sel(self):
        if self._rebuilding:
            return
        self.selectionUidsChanged.emit(self.selected_uids())
        if self.tool == "node" and not any(isinstance(i, NodeHandle) for i in self.scene_.selectedItems()):
            self.rebuild_handles()

    # ---------------- düğüm düzenleme
    def rebuild_handles(self):
        for h in self.handles:
            if h.scene():
                self.scene_.removeItem(h)
        self.handles = []
        if self.tool == "node":
            keep = [it.ent for it in self.scene_.selectedItems() if isinstance(it, EntityItem)]
        else:
            keep = [e for e in self.doc.entities if e.uid == self.persist_uid] if self.persist_uid else []
        total = sum(len(e.anchors) if getattr(e, "curve", False) and e.anchors is not None else len(e.pts)
                    for e in keep)
        if total * 3 > 4000:
            return
        for e in keep:
            if getattr(e, "curve", False) and e.anchors is not None:
                bezier_engine.ensure(e)
                n = len(e.anchors)
                for i, (x, y) in enumerate(e.anchors):
                    self._add_handle(e.uid, i, x, y, "a")
                for i in range(n):
                    A = e.anchors[i]
                    if e.closed or i > 0:
                        self._add_handle(e.uid, i, A[0] + e.hin[i][0], A[1] + e.hin[i][1], "i")
                    if e.closed or i < n - 1:
                        self._add_handle(e.uid, i, A[0] + e.hout[i][0], A[1] + e.hout[i][1], "o")
            else:
                for i, (x, y) in enumerate(e.pts):
                    self._add_handle(e.uid, i, x, y, "a")

    def _add_handle(self, uid, idx, x, y, kind):
        h = NodeHandle(self, uid, idx, float(x), float(y), kind)
        self.scene_.addItem(h)
        self.handles.append(h)

    def node_sel_changed(self):
        if not self._rebuilding:
            self.nodeSelectionChanged.emit()

    def _handle_target(self, e, h):
        if getattr(e, "curve", False) and e.anchors is not None:
            if h.idx >= len(e.anchors):
                return None
            A = e.anchors[h.idx]
            if h.kind == "a":
                return A
            vec = e.hin[h.idx] if h.kind == "i" else e.hout[h.idx]
            return A + vec
        if h.idx >= len(e.pts):
            return None
        return e.pts[h.idx]

    def _sync_handles(self, uid):
        """Aynı çizgiye ait tutamaç öğelerini modele göre konumlandırır."""
        e = self.doc.by_uid(uid)
        if e is None:
            return
        self._syncing = True
        try:
            for h in self.handles:
                if h.uid != uid:
                    continue
                t = self._handle_target(e, h)
                if t is None:
                    continue
                p = h.pos()
                if abs(p.x() - t[0]) > 1e-9 or abs(p.y() - t[1]) > 1e-9:
                    h.setPos(float(t[0]), float(t[1]))
        finally:
            self._syncing = False

    def refresh_entity(self, uid):
        """Bir çizgi değiştiğinde yalnızca o çizgiyi ve tutamaçlarını günceller."""
        e = self.doc.by_uid(uid)
        it = self.items_by_uid.get(uid)
        if e is None or it is None:
            return
        it.prepareGeometryChange()
        it.setPath(entity_path(e))
        it.update()
        self._sync_handles(uid)
        self.documentEdited.emit()

    def begin_node_drag(self):
        self.doc.checkpoint("Düğüm taşıma")
        self._drag_cp = True

    def node_moved(self, h: NodeHandle):
        if self._rebuilding or self._syncing:
            return
        e = self.doc.by_uid(h.uid)
        it = self.items_by_uid.get(h.uid)
        if e is None or it is None:
            return
        p = h.pos()
        x, y = p.x(), p.y()
        if getattr(e, "curve", False) and e.anchors is not None:
            bezier_engine.ensure(e)
            if h.kind == "a":
                bezier_engine.move_anchor(e, h.idx, (x, y))
            else:
                A = e.anchors[h.idx]
                bezier_engine.set_handle(e, h.idx, h.kind, (x - A[0], y - A[1]))
        else:
            e.pts[h.idx] = (x, y)
        it.prepareGeometryChange()
        it.setPath(entity_path(e))
        it.update()
        self._sync_handles(h.uid)
        self.documentEdited.emit()

    # ---------------- işaretçiler (CNC raporu)
    def set_markers(self, data):
        """data: [(x, y, severity)]"""
        self._marker_data = list(data)
        self._draw_markers()

    def _draw_markers(self):
        for m in self.markers:
            if m.scene():
                self.scene_.removeItem(m)
        self.markers = []
        cols = {"hata": "#d00000", "uyarı": "#ff8c00", "bilgi": "#0a8ac8"}
        for x, y, sev in self._marker_data:
            m = QGraphicsEllipseItem(-9, -9, 18, 18)
            m.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
            m.setPen(QPen(QColor(cols.get(sev, "#d00000")), 2.2))
            m.setBrush(Qt.NoBrush)
            m.setPos(x, y)
            m.setZValue(40)
            self.scene_.addItem(m)
            self.markers.append(m)

    def zoom_to(self, x, y, size_mm=30):
        self.fitInView(QRectF(x - size_mm / 2, y - size_mm / 2, size_mm, size_mm), Qt.KeepAspectRatio)

    # ---------------- yakınlaştırma / kaydırma
    def fit(self):
        self._fit()
        self.viewChanged.emit()

    def _fit(self):
        self.fitInView(QRectF(-5, -5, self.doc.work_w + 10, self.doc.work_h + 10), Qt.KeepAspectRatio)

    def zoom_by(self, f):
        self.scale(f, f)
        self.viewChanged.emit()

    def scrollContentsBy(self, dx, dy):
        super().scrollContentsBy(dx, dy)
        self.viewChanged.emit()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.viewChanged.emit()

    def mouseMoveEvent(self, ev):
        p = self.mapToScene(ev.position().toPoint())
        self.cursorMoved.emit(p.x(), p.y())
        if self.tool == "select" and self._press_vp is not None and (ev.buttons() & Qt.LeftButton):
            self.setRubberBandSelectionMode(selection_mode_for(ev.position().toPoint().x() - self._press_vp.x()))
        self._update_osnap_marker(p.x(), p.y())
        if self.guides_on:
            self._cursor_scene = (p.x(), p.y())
            self.viewport().update()
        if self.tool == "modify":
            sx, sy = self.snap_point(p.x(), p.y())
            self.modifyHover.emit(float(sx), float(sy))
        if self.tool == "measure":
            self._measure_hover(p.x(), p.y())
        if self.tool in DRAW_TOOLS and self._pl_pts:
            self._pl_cursor = self.snap_point(p.x(), p.y())
            self._draw_preview()
        super().mouseMoveEvent(ev)

    def wheelEvent(self, ev):
        f = 1.25 if ev.angleDelta().y() > 0 else 1 / 1.25
        self.scale(f, f)
        self.viewChanged.emit()

    def mousePressEvent(self, ev: QMouseEvent):
        if ev.button() == Qt.MiddleButton:
            self._panning = True
            self.setDragMode(QGraphicsView.ScrollHandDrag)
            fake = QMouseEvent(QEvent.MouseButtonPress, ev.position(), ev.globalPosition(), Qt.LeftButton,
                               Qt.LeftButton, ev.modifiers())
            super().mousePressEvent(fake)
            return
        if self.guides_on and self.tool == "select" and ev.button() == Qt.LeftButton:
            p = self.mapToScene(ev.position().toPoint())
            x, y = self.snap_point(p.x(), p.y())
            self.add_guide(x, y)
            return
        if self.tool == "select" and ev.button() == Qt.LeftButton:
            self._press_vp = ev.position().toPoint()
        if self.tool == "modify":
            if ev.button() == Qt.LeftButton:
                p = self.mapToScene(ev.position().toPoint())
                x, y = self.snap_point(p.x(), p.y())
                self.modifyClick.emit(float(x), float(y))
            elif ev.button() == Qt.RightButton:
                self.modifyEnd.emit()
            return
        if self.tool == "measure":
            if ev.button() == Qt.LeftButton:
                p = self.mapToScene(ev.position().toPoint())
                x, y = self.snap_point(p.x(), p.y())
                self.measure_add_point(x, y)
            elif ev.button() == Qt.RightButton:
                self._m_pts = []
            return
        if self.tool in DRAW_TOOLS:
            if ev.button() == Qt.LeftButton:
                p = self.mapToScene(ev.position().toPoint())
                self.polyline_add_point(p.x(), p.y())
            elif ev.button() == Qt.RightButton:
                if self._pl_pts:
                    self.finish_polyline()
                else:
                    self.toolExit.emit()
            return
        if self.tool == "split" and ev.button() == Qt.LeftButton:
            pos = self.mapToScene(ev.position().toPoint())
            sc = max(self.transform().m11(), 1e-6)
            best = None
            from ..edit_ops import nearest_on_entity
            for e in self.doc.entities:
                _, _, q, d = nearest_on_entity(e, (pos.x(), pos.y()))
                if d < 10 / sc and (best is None or d < best[0]):
                    best = (d, e.uid, q)
            if best:
                self.splitRequested.emit(best[1], float(best[2][0]), float(best[2][1]))
            return
        super().mousePressEvent(ev)

    def mouseReleaseEvent(self, ev):
        self._press_vp = None
        if self._panning and ev.button() == Qt.MiddleButton:
            fake = QMouseEvent(QEvent.MouseButtonRelease, ev.position(), ev.globalPosition(), Qt.LeftButton,
                               Qt.NoButton, ev.modifiers())
            super().mouseReleaseEvent(fake)
            self._panning = False
            self.set_tool(self.tool)
            return
        super().mouseReleaseEvent(ev)

    def render_pixmap(self, size=480, entities=None, bg=True) -> QPixmap:
        """Verilen çizimi (varsayılan: mevcut) küçük bir QPixmap olarak çizer (karşılaştırma için)."""
        ents = self.doc.entities if entities is None else entities
        W, H = self.doc.work_w, self.doc.work_h
        k = size / max(W, H)
        img = QImage(int(W * k), int(H * k), QImage.Format_ARGB32)
        img.fill(QColor("#ffffff"))
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(QColor("#000000"), 1.2)
        p.setPen(pen)
        p.scale(k, k)
        pen.setCosmetic(True)
        p.setPen(pen)
        for e in ents:
            p.drawPath(entity_path(e))
        p.end()
        return QPixmap.fromImage(img)
