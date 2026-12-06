"""DXF içe aktarma: çizgi, polyline, yay, daire, elips, spline -> çizim parçaları (mm, Y aşağı).

Eğriler örneklenip Bézier çizgisine çevrilir. Birim: $INSUNITS okunur (mm, cm, m, inç);
bilinmiyorsa mm kabul edilir. DXF'te Y yukarı, modelde Y aşağı olduğu için çevrilir.
"""
from __future__ import annotations
import math
import numpy as np
import ezdxf
from .model import Entity
from . import bezier_engine as be

_UNIT_SCALE = {1: 25.4, 4: 1.0, 5: 10.0, 6: 1000.0}   # inç, mm, cm, m
FLAT_MM = 0.05


def _scale(doc) -> float:
    try:
        return _UNIT_SCALE.get(int(doc.header.get("$INSUNITS", 4)), 1.0)
    except (TypeError, ValueError):
        return 1.0


def _pts(v) -> np.ndarray:
    return np.array([(float(p.x), float(p.y)) for p in v], float)


def _bulge_pts(verts, closed: bool, step_mm: float = 0.2) -> np.ndarray:
    """(x, y, bulge) köşelerinden nokta dizisi. bulge: yay segmentleri (DXF tanımı, pozitif = saat tersi)."""
    out = []
    n = len(verts)
    if n < 2:
        return np.array(verts, float).reshape(-1, 2)
    segs = n if closed else n - 1
    for i in range(segs):
        x0, y0, b = verts[i][0], verts[i][1], float(verts[i][2]) if len(verts[i]) > 2 else 0.0
        x1, y1 = verts[(i + 1) % n][0], verts[(i + 1) % n][1]
        out.append((x0, y0))
        if abs(b) < 1e-12:
            continue
        chord = math.hypot(x1 - x0, y1 - y0)
        if chord < 1e-12:
            continue
        ux, uy = (x1 - x0) / chord, (y1 - y0) / chord
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        off = (chord / 2) * (1 - b * b) / (2 * b)          # merkezin orta noktadan sol normal yönünde uzaklığı
        cx, cy = mx + (-uy) * off, my + ux * off
        R = abs((chord / 2) * (1 + b * b) / (2 * b))
        a0 = math.atan2(y0 - cy, x0 - cx)
        sweep = 4 * math.atan(b)
        k = max(2, int(abs(sweep) * R / step_mm))
        for t in range(1, k):
            ang = a0 + sweep * t / k
            out.append((cx + R * math.cos(ang), cy + R * math.sin(ang)))
    if not closed:
        out.append((verts[-1][0], verts[-1][1]))
    return np.array(out, float).reshape(-1, 2)


def import_dxf(path: str, work_h: float):
    """Döndürür: (entities, atlanan_sayısı). Hata durumunda ValueError."""
    try:
        doc = ezdxf.readfile(path)
    except (IOError, ezdxf.DXFError) as ex:
        raise ValueError(f"DXF okunamadı: {ex}")
    k = _scale(doc)
    out, skipped = [], 0
    for e in doc.modelspace():
        t = e.dxftype()
        try:
            if t == "LINE":
                P = np.array([(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)], float)
                closed = False
            elif t in ("LWPOLYLINE", "POLYLINE", "ARC", "CIRCLE", "ELLIPSE", "SPLINE"):
                if t == "ELLIPSE":
                    closed = abs((e.dxf.end_param - e.dxf.start_param) - 2 * np.pi) < 1e-6 or \
                        abs(e.dxf.end_param - e.dxf.start_param) >= 2 * np.pi - 1e-6
                elif t == "CIRCLE":
                    closed = True
                elif t == "SPLINE":
                    closed = bool(e.closed)
                elif t == "POLYLINE":
                    closed = bool(e.is_closed)
                else:
                    closed = bool(getattr(e, "closed", False))
                if t == "LWPOLYLINE":
                    P = _bulge_pts([tuple(v) for v in e.get_points("xyb")], closed)
                elif t == "POLYLINE":
                    P = _bulge_pts([(v.dxf.location.x, v.dxf.location.y, getattr(v.dxf, "bulge", 0.0))
                                    for v in e.vertices], closed)
                else:
                    P = _pts(e.flattening(FLAT_MM))
            else:
                skipped += 1
                continue
            if len(P) < 2:
                skipped += 1
                continue
            if closed and len(P) > 2 and np.allclose(P[0], P[-1]):
                P = P[:-1]
            if len(P) < 2:
                skipped += 1
                continue
            P = P * k
            P[:, 1] = work_h - P[:, 1]
            if closed and len(P) >= 3:
                out.append(be.to_curve(Entity(P, True)))
            else:
                out.append(be.to_curve(Entity(P, False)))
        except Exception:
            skipped += 1
    return out, skipped
