"""Kırp, Uzat, Yuvarla, Pah ve Esnet işlemlerinin geometrisi.

Kapsam: açık çizgiler (düz ya da eğri; eğriler örneklenmiş çizgi olarak işlenir ve yeniden eğriye çevrilir).
Yuvarla/Pah iki çizginin uç noktalarında birleştiği köşeler için çalışır.
Döndürülen değer None ise işlem yapılamadı demektir.
"""
from __future__ import annotations
import math
import numpy as np
from shapely.geometry import LineString, Point
from shapely.ops import substring
from .model import Entity
from . import bezier_engine as be
from . import shapes

EPS = 1e-7


def _geom(e):
    P = np.asarray(e.pts, float)
    if e.closed and len(P) >= 3:
        return LineString(np.vstack([P, P[:1]]))
    return LineString(P) if len(P) >= 2 else None


def _points(g):
    if g.is_empty:
        return []
    if g.geom_type == "Point":
        return [g]
    if hasattr(g, "geoms"):
        out = []
        for h in g.geoms:
            out += _points(h)
        return out
    c = list(g.coords)
    return [Point(c[0]), Point(c[-1])]


def _as_entity(P, closed=False):
    """Noktalardan yeni çizgi üretir; eğri ise eğriye çevirir."""
    P = np.asarray(P, float)
    if len(P) < 2:
        return None
    return be.to_curve(Entity(P, closed))


def trim_closed(target: Entity, click, others):
    """Kapalı şekil: tıklanan yayı en yakın iki kesişim arasında siler; kalan yay açık çizgi olur.
    En az iki kesişim gerekir."""
    ring = _geom(target)
    if ring is None:
        return None
    L = ring.length
    sc = ring.project(Point(click))
    ds = []
    for o in others:
        g = _geom(o)
        if g is None:
            continue
        for p in _points(ring.intersection(g)):
            ds.append(ring.project(p))
    ds = sorted(set(round(d, 9) for d in ds))
    if len(ds) < 2:
        return None
    before = [d for d in ds if d < sc - EPS]
    after = [d for d in ds if d > sc + EPS]
    lo = max(before) if before else ds[-1]     # silinen yayın başı
    hi = min(after) if after else ds[0]        # silinen yayın sonu
    if abs(hi - lo) < EPS:
        return None
    if lo < hi:                                 # kalan: [hi..L] + [0..lo]
        a = list(substring(ring, hi, L).coords)
        b = list(substring(ring, 0, lo).coords)
        pts = a + b[1:]
    else:                                       # kalan: [hi..lo]
        pts = list(substring(ring, hi, lo).coords)
    if len(pts) < 2:
        return None
    return [_as_entity(np.asarray(pts))]


def trim(target: Entity, click, others):
    """target'ın tıklanan parçasını, en yakın iki kesişim (ya da uç) arasında siler.
    Dönüş: yeni çizgi parçalarının listesi, ya da None."""
    if target.closed:
        return trim_closed(target, click, others)
    line = _geom(target)
    if line is None:
        return None
    L = line.length
    sc = line.project(Point(click))
    ds = []
    for o in others:
        g = _geom(o)
        if g is None:
            continue
        for p in _points(line.intersection(g)):
            ds.append(line.project(p))
    if not ds:
        return None
    lo = max([d for d in ds if d < sc - EPS], default=0.0)
    hi = min([d for d in ds if d > sc + EPS], default=L)
    if hi - lo < EPS or (lo <= EPS and hi >= L - EPS):
        return None
    out = []
    if lo > EPS:
        out.append(_as_entity(np.asarray(substring(line, 0, lo).coords)))
    if hi < L - EPS:
        out.append(_as_entity(np.asarray(substring(line, hi, L).coords)))
    return [e for e in out if e is not None]


def extend(target: Entity, click, others):
    """Uç nokta (tıklamaya yakın uç) doğrultusunda en yakın sınıra kadar uzatır."""
    if target.closed or len(target.pts) < 2:
        return None
    P = np.asarray(target.pts, float)
    use_end = (np.linalg.norm(P[-1] - np.asarray(click)) < np.linalg.norm(P[0] - np.asarray(click)))
    if use_end:
        a, b = P[-1], P[-2]
    else:
        a, b = P[0], P[1]
    d = a - b
    n = np.linalg.norm(d)
    if n < EPS:
        return None
    d = d / n
    ray = LineString([a, a + d * 1e5])
    best = None
    for o in others:
        g = _geom(o)
        if g is None:
            continue
        for p in _points(ray.intersection(g)):
            t = np.hypot(p.x - a[0], p.y - a[1])
            if t > 1e-6 and (best is None or t < best[0]):
                best = (t, np.array([p.x, p.y]))
    if best is None:
        return None
    hit = best[1]
    Q = np.vstack([P, hit]) if use_end else np.vstack([hit, P])
    return [_as_entity(Q)]


def _corner(e1, e2, ends1, ends2):
    """İki çizginin uçlarından en yakın çifti seçer; köşe, her çizginin köşe ucu ve gövde yönü."""
    best = None
    for i1, p1 in ends1:
        for i2, p2 in ends2:
            d = np.linalg.norm(p1 - p2)
            if best is None or d < best[0]:
                best = (d, i1, i2)
    _, i1, i2 = best
    P1 = np.asarray(e1.pts, float)
    P2 = np.asarray(e2.pts, float)
    C = (P1[0] if i1 == 0 else P1[-1]) + (P2[0] if i2 == 0 else P2[-1])
    C = C / 2.0
    far1 = P1[-1] if i1 == 0 else P1[0]
    far2 = P2[-1] if i2 == 0 else P2[0]
    return C, i1, i2, far1, far2


def _corner_geometry(e1, e2):
    if e1.closed or e2.closed or len(e1.pts) < 2 or len(e2.pts) < 2:
        return None
    ends1 = [(0, np.asarray(e1.pts[0], float)), (1, np.asarray(e1.pts[-1], float))]
    ends2 = [(0, np.asarray(e2.pts[0], float)), (1, np.asarray(e2.pts[-1], float))]
    best = None
    for i1, p1 in ends1:
        for i2, p2 in ends2:
            d = np.linalg.norm(p1 - p2)
            if best is None or d < best[0]:
                best = (d, i1, i2)
    _, i1, i2 = best
    P1 = np.asarray(e1.pts, float)
    P2 = np.asarray(e2.pts, float)
    corner1 = P1[0] if i1 == 0 else P1[-1]
    corner2 = P2[0] if i2 == 0 else P2[-1]
    P = (corner1 + corner2) / 2.0
    far1 = P1[-1] if i1 == 0 else P1[0]
    far2 = P2[-1] if i2 == 0 else P2[0]
    u1 = far1 - P
    u2 = far2 - P
    n1, n2 = np.linalg.norm(u1), np.linalg.norm(u2)
    if n1 < EPS or n2 < EPS:
        return None
    u1, u2 = u1 / n1, u2 / n2
    cos = float(np.clip(np.dot(u1, u2), -1, 1))
    theta = math.acos(cos)
    if theta < math.radians(3) or theta > math.radians(177):
        return None
    return P, u1, u2, theta, i1, i2, P1, P2


def _replace_end(P_arr, which, T):
    P = np.array(P_arr, float)
    if which == 0:
        P[0] = T
    else:
        P[-1] = T
    return P


def fillet(e1: Entity, e2: Entity, r: float):
    """İki çizginin köşesini r yarıçaplı yayla birleştirir. Dönüş: [çizgi1, çizgi2, yay] ya da None."""
    g = _corner_geometry(e1, e2)
    if g is None or r <= 0:
        return None
    P, u1, u2, theta, i1, i2, P1, P2 = g
    t = r / math.tan(theta / 2.0)
    T1 = P + u1 * t
    T2 = P + u2 * t
    bis = u1 + u2
    bn = np.linalg.norm(bis)
    if bn < EPS:
        return None
    C = P + (bis / bn) * (r / math.sin(theta / 2.0))
    M = C + (P - C) / np.linalg.norm(P - C) * r
    arc = shapes.build("arc", [T1, M, T2])
    if arc is None:
        return None
    n1 = _as_entity(_replace_end(P1, i1, T1))
    n2 = _as_entity(_replace_end(P2, i2, T2))
    return [n1, n2, arc]


def chamfer(e1: Entity, e2: Entity, d: float):
    """İki çizginin köşesini, her çizgiden d mesafede düz bir çizgiyle keser."""
    g = _corner_geometry(e1, e2)
    if g is None or d <= 0:
        return None
    P, u1, u2, theta, i1, i2, P1, P2 = g
    T1 = P + u1 * d
    T2 = P + u2 * d
    n1 = _as_entity(_replace_end(P1, i1, T1))
    n2 = _as_entity(_replace_end(P2, i2, T2))
    ch = _as_entity(np.array([T1, T2]))
    return [n1, n2, ch]


def stretch(e: Entity, base, target, window: float = 10.0):
    """Taban noktasına window mm'den yakın düğümleri (uç ya da köşe) hedef vektörü kadar kaydırır."""
    base = np.asarray(base, float)
    delta = np.asarray(target, float) - base
    if np.linalg.norm(delta) < EPS:
        return None
    c = e.copy()
    if c.curve and c.anchors is not None:
        idx = [i for i, A in enumerate(c.anchors) if np.linalg.norm(A - base) <= window]
        if not idx:
            return None
        for i in idx:
            c.anchors[i] = c.anchors[i] + delta
        be.rebuild(c)
        return c
    P = np.array(c.pts, float)
    idx = [i for i, A in enumerate(P) if np.linalg.norm(A - base) <= window]
    if not idx:
        return None
    for i in idx:
        P[i] = P[i] + delta
    c.pts = P
    return c
