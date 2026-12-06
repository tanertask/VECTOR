from __future__ import annotations
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QGroupBox)
from .view import entity_path
from PySide6.QtGui import QPixmap, QImage, QPainter, QPen, QColor


def render_entities(ents, W, H, size=440):
    k = size / max(W, H)
    img = QImage(int(W * k), int(H * k), QImage.Format_ARGB32)
    img.fill(QColor("#ffffff"))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.scale(k, k)
    pen = QPen(QColor("#111111"), 1.1)
    pen.setCosmetic(True)
    p.setPen(pen)
    for e in ents:
        p.drawPath(entity_path(e))
    p.end()
    return QPixmap.fromImage(img)


class CompareDialog(QDialog):
    def __init__(self, results: dict, W, H, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Mod karşılaştırma")
        self.chosen = None
        lay = QHBoxLayout(self)
        titles = {"centerline": "Merkez çizgisi (Centerline)", "outline": "Kapalı kontur (Outline)",
                  "auto": "Otomatik"}
        for key in ("centerline", "outline", "auto"):
            r = results[key]
            box = QGroupBox(titles[key] + (f"  →  {r.mode_used}" if key == "auto" else ""))
            v = QVBoxLayout(box)
            lab = QLabel()
            lab.setPixmap(render_entities(r.entities, W, H))
            v.addWidget(lab)
            n = len(r.entities)
            nodes = sum(len(e.pts) for e in r.entities)
            ln = sum(e.length for e in r.entities)
            closed = sum(1 for e in r.entities if e.closed)
            v.addWidget(QLabel(f"{n} parça ({closed} kapalı / {n-closed} açık)\n"
                               f"{nodes} düğüm — toplam {ln:.0f} mm\nSüre: {r.seconds:.1f} sn"))
            if key == "auto":
                s = QLabel(r.reason)
                s.setWordWrap(True)
                s.setMaximumWidth(440)
                v.addWidget(s)
            b = QPushButton("Bu sonucu kullan")
            b.clicked.connect(lambda _=False, k=key: self._pick(k))
            v.addWidget(b)
            lay.addWidget(box)

    def _pick(self, key):
        self.chosen = key
        self.accept()
