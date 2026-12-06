"""Ölçüm fonksiyonları. Çizimi değiştirmez; yalnızca sonuç döndürür (mm, mm², derece)."""
from __future__ import annotations
import math
from shapely.geometry import Point, Polygon


def distance(p, q):
    """(mesafe, dx, dy) mm cinsinden."""
    dx = q[0] - p[0]
    dy = q[1] - p[1]
    return math.hypot(dx, dy), dx, dy


def angle(a, b, c):
    """b köşesindeki açı (derece, 0..180). Noktalar çakışıksa None."""
    v1 = (a[0] - b[0], a[1] - b[1])
    v2 = (c[0] - b[0], c[1] - b[1])
    n1 = math.hypot(*v1)
    n2 = math.hypot(*v2)
    if n1 < 1e-9 or n2 < 1e-9:
        return None
    cos = (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2)
    return math.degrees(math.acos(max(-1.0, min(1.0, cos))))


def closed_shape_at(entities, pt):
    """pt noktasını içeren en küçük kapalı şekil: (çizgi, alan mm², çevre mm) ya da None."""
    best = None
    for e in entities:
        if not e.closed or len(e.pts) < 3:
            continue
        poly = Polygon(e.pts)
        if not poly.is_valid:
            poly = poly.buffer(0)
        if poly.is_empty or not poly.contains(Point(pt)):
            continue
        if best is None or poly.area < best[1]:
            best = (e, poly.area, poly.length)
    return best
