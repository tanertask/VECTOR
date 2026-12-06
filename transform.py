"""Düzenleme dönüşümleri: taşı, döndür, ölçekle, ayna, öteleme, patlat.

Eğriler için düğümler ve tutamaçlar birlikte dönüşür (lineer dönüşüm; tutamaçlar yön vektörü olduğundan
doğru kalır). Çizgiler için noktalar dönüştürülür.
"""
from __future__ import annotations
import math
import numpy as np
from shapely.geometry import LineString, Point, Polygon
from .model import Entity
from . import bezier_engine as be

I2 = np.eye(2)


def apply_affine(e: Entity, M, t) -> Entity:
    """p' = M·p + t. Yeni bir Entity döndürür (uid korunur)."""
    e = e.copy()
    M = np.asarray(M, float)
    t = np.asarray(t, float)
    if e.curve and e.anchors is not None:
        e.anchors = e.anchors @ M.T + t
        e.hin = e.hin @ M.T
        e.hout = e.hout @ M.T
        be.rebuild(e)
    else:
        e.pts = e.pts @ M.T + t
    return e


def translate(e, dx, dy):
    return apply_affine(e, I2, (dx, dy))


def rotate(e, c, deg):
    r = math.radians(deg)
    R = np.array([[math.cos(r), -math.sin(r)], [math.sin(r), math.cos(r)]])
    c = np.asarray(c, float)
    return apply_affine(e, R, c - R @ c)


def scale(e, c, f):
    c = np.asarray(c, float)
    return apply_affine(e, f * I2, c - f * c)


def mirror(e, p, q):
    """p-q doğrusuna göre ayna görüntüsü."""
    p = np.asarray(p, float)
    u = np.asarray(q, float) - p
    n = np.linalg.norm(u)
    if n < 1e-12:
        return None
    u = u / n
    M = 2 * np.outer(u, u) - I2
    return apply_affine(e, M, p - M @ p)


def offset_entity(e, pt):
    """Çizgiyi/kapalı şekli, pt noktasının uzaklığı kadar paralel öteler.
    Kapalı şekilde pt içerideyse içe, dışarıdaysa dışa. Sonuç yeni bir Entity veya None."""
    P = np.asarray(e.pts, float)
    q = Point(pt)
    if e.closed and len(P) >= 3:
        poly = Polygon(P)
        if not poly.is_valid:
            poly = poly.buffer(0)
        if poly.is_empty:
            return None
        d = poly.exterior.distance(q)
        if d < 1e-9:
            return None
        inside = poly.contains(q)
        res = poly.buffer(-d) if inside else poly.buffer(d)
        if res.is_empty:
            return None
        if res.geom_type != "Polygon":
            res = max(res.geoms, key=lambda g: g.area)
        coords = np.asarray(res.exterior.coords)[:-1]
        if len(coords) < 3:
            return None
        return Entity(coords, True)
    line = LineString(P)
    d = line.distance(q)
    if d < 1e-9:
        return None
    s = line.project(q)
    a = np.asarray(line.interpolate(max(0.0, s - 0.5)).coords[0])
    b = np.asarray(line.interpolate(min(line.length, s + 0.5)).coords[0])
    tangent = b - a
    tn = np.linalg.norm(tangent)
    if tn < 1e-12:
        return None
    tangent /= tn
    left_normal = np.array([-tangent[1], tangent[0]])
    side = "left" if np.dot(np.asarray(pt, float) - np.asarray(line.interpolate(s).coords[0]), left_normal) > 0 else "right"
    off = line.parallel_offset(d, side, join_style=2)
    if off.is_empty:
        return None
    if off.geom_type != "LineString":
        off = max(off.geoms, key=lambda g: g.length)
    coords = np.asarray(off.coords)
    if len(coords) < 2:
        return None
    return Entity(coords, False)


def explode(e: Entity):
    """Bütünleşik nesneyi en temel parçalarına ayırır.
    Eğri: her segment ayrı açık eğri. Çizgi/çokgen: her kenar ayrı çizgi."""
    out = []
    if e.curve and e.anchors is not None:
        A = e.anchors
        n = len(A)
        m = n if e.closed else n - 1
        for i in range(m):
            j = (i + 1) % n
            anchors = np.array([A[i], A[j]], float)
            hout = np.array([e.hout[i], np.zeros(2)], float)
            hin = np.array([np.zeros(2), e.hin[j]], float)
            piece = Entity(np.zeros((2, 2)), False, 0, True, anchors, hin, hout, np.zeros(2, int))
            out.append(be.rebuild(piece))
        return out
    P = np.asarray(e.pts, float)
    edges = [(P[k], P[k + 1]) for k in range(len(P) - 1)]
    if e.closed and len(P) >= 3:
        edges.append((P[-1], P[0]))
    for a, b in edges:
        if np.linalg.norm(b - a) > 1e-9:
            out.append(Entity(np.array([a, b]), False))
    return out
