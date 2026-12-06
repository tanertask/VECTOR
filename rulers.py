"""Yatay ve dikey mm cetvelleri. Değerler çalışma alanı koordinatıdır (sol-alt köşe = 0,0)."""
from __future__ import annotations
import math
from PySide6.QtCore import Qt, QPoint, QPointF
from PySide6.QtGui import QPainter, QColor, QFont, QPen
from PySide6.QtWidgets import QWidget

STEPS = [0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000]
MIN_MAJOR_PX = 70


def nice_step(px_per_mm: float) -> float:
    for s in STEPS:
        if s * px_per_mm >= MIN_MAJOR_PX:
            return s
    return STEPS[-1]


class Ruler(QWidget):
    THICK = 22

    def __init__(self, view, horizontal: bool):
        super().__init__()
        self.view = view
        self.horizontal = horizontal
        if horizontal:
            self.setFixedHeight(self.THICK)
            self.setMinimumWidth(60)
        else:
            self.setFixedWidth(self.THICK)
            self.setMinimumHeight(60)
        self.setToolTip("Cetvel (mm)")

    def _offset(self):
        """Cetvel koordinatı ile görünüm viewport koordinatı arasındaki fark."""
        return self.view.viewport().mapToGlobal(QPoint(0, 0)) - self.mapToGlobal(QPoint(0, 0))

    @staticmethod
    def _fmt(v, step):
        return f"{v:.1f}" if step < 1 else f"{v:.0f}"

    def paintEvent(self, ev):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#1B1D21"))
        sc = self.view.transform().m11()
        if sc <= 0:
            p.end()
            return
        d = self._offset()
        H = self.view.doc.work_h
        step = nice_step(sc)
        minor = step / 5.0
        font = QFont()
        font.setPointSize(7)
        p.setFont(font)
        p.setPen(QPen(QColor("#B8BDC6"), 1))
        if self.horizontal:
            a = self.view.mapToScene(QPoint(-d.x(), 0)).x()
            b = self.view.mapToScene(QPoint(self.width() - d.x(), 0)).x()

            def pos(v):
                return self.view.mapFromScene(QPointF(v, 0)).x() - d.x()
        else:
            a = H - self.view.mapToScene(QPoint(0, -d.y())).y()
            b = H - self.view.mapToScene(QPoint(0, self.height() - d.y())).y()

            def pos(v):
                return self.view.mapFromScene(QPointF(0, H - v)).y() - d.y()
        lo, hi = min(a, b), max(a, b)
        draw_minor = minor * sc >= 6
        for k in range(math.floor(lo / minor) - 1, math.ceil(hi / minor) + 2):
            major = k % 5 == 0
            if not major and not draw_minor:
                continue
            v = k * minor
            px = int(round(pos(v)))
            ln = 9 if major else 4
            if self.horizontal:
                if px < 0 or px > self.width():
                    continue
                p.drawLine(px, self.height() - ln, px, self.height())
                if major:
                    p.drawText(px + 2, 1, 40, 12, Qt.AlignLeft, self._fmt(v, step))
            else:
                if px < 0 or px > self.height():
                    continue
                p.drawLine(self.width() - ln, px, self.width(), px)
                if major:
                    p.drawText(1, px + 1, self.width() - 2, 12, Qt.AlignLeft, self._fmt(v, step))
        p.end()
