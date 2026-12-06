"""Temel şekiller: Çizgi, Daire, Dikdörtgen, Yay, Elips.

Daire, yay ve elips Bézier eğrisi olarak üretilir (çeyrek daire yaklaşımı).
Her şekil kendi noktalarından (mm) üretilir; ekran ölçeği etkilemez.
"""
from __future__ import annotations
import math
import numpy as np
from .model import Entity
from . import bezier_engine as be

REQUIRED = {"line": 2, "circle": 2, "rect": 2, "arc": 3, "ellipse": 3, "hline": 2, "vline": 2, "polygon": 2}
MIN_MM = 1e-3


def _ellipse_curve(c, rx, ry, rot, a0, sweep, closed):
    """Eksen hizalı elips yayını (rot ile döndürülmüş) kübik Bézier düğümleriyle üretir."""
    c = np.asarray(c, float)
    n_seg = max(1, int(math.ceil(abs(sweep) / (math.pi / 2) - 1e-9)))
    d = sweep / n_seg
    count = n_seg if closed else n_seg + 1
    t = a0 + d * np.arange(count)
    cr, sr = math.cos(rot), math.sin(rot)

    def rot_v(x, y):
        return np.stack([x * cr - y * sr, x * sr + y * cr], axis=1)

    anchors = rot_v(rx * np.cos(t), ry * np.sin(t)) + c
    tang = rot_v(-rx * np.sin(t), ry * np.cos(t))
    h = 4.0 / 3.0 * math.tan(d / 4.0)
    hout = h * tang
    hin = -h * tang
    if not closed:
        hout[-1] = 0.0
        hin[0] = 0.0
    e = Entity(np.zeros((count, 2)), closed, 0, True, anchors, hin, hout, np.zeros(count, int))
    return be.rebuild(e)


def _fit_circle(p0, p1, p2):
    ax, ay = p0
    bx, by = p1
    cx, cy = p2
    d = 2.0 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-9:
        return None
    a2, b2, c2 = ax * ax + ay * ay, bx * bx + by * by, cx * cx + cy * cy
    ux = (a2 * (by - cy) + b2 * (cy - ay) + c2 * (ay - by)) / d
    uy = (a2 * (cx - bx) + b2 * (ax - cx) + c2 * (bx - ax)) / d
    c = np.array([ux, uy])
    return c, float(np.hypot(ax - ux, ay - uy))


def catmull_centripetal(P, per_seg: int = 24):
    """Merkezcil (centripetal, alpha=0.5) Catmull-Rom: noktalardan pürüzsüz, teğet bağlı örnekler."""
    P = np.asarray(P, float).reshape(-1, 2)
    n = len(P)
    if n <= 2:
        return P
    Q = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    out = [P[0]]
    for k in range(n - 1):
        p0, p1, p2, p3 = Q[k], Q[k + 1], Q[k + 2], Q[k + 3]
        t0 = 0.0
        t1 = t0 + max(np.linalg.norm(p1 - p0), 1e-6) ** 0.5
        t2 = t1 + max(np.linalg.norm(p2 - p1), 1e-6) ** 0.5
        t3 = t2 + max(np.linalg.norm(p3 - p2), 1e-6) ** 0.5
        for t in np.linspace(t1, t2, per_seg + 1)[1:]:
            A1 = (t1 - t) / (t1 - t0) * p0 + (t - t0) / (t1 - t0) * p1
            A2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
            A3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
            B1 = (t2 - t) / (t2 - t0) * A1 + (t - t0) / (t2 - t0) * A2
            B2 = (t3 - t) / (t3 - t1) * A2 + (t - t1) / (t3 - t1) * A3
            out.append((t2 - t) / (t2 - t1) * B1 + (t - t1) / (t2 - t1) * B2)
    return np.array(out, float)


def build(kind, pts, sides: int = 6):
    """pts: mm cinsinden nokta listesi. Geçersiz (çok küçük ya da doğrusal) durumda None."""
    P = [np.asarray(p, float) for p in pts]
    if kind == "line":
        if len(P) < 2 or np.linalg.norm(P[1] - P[0]) < MIN_MM:
            return None
        return be.to_curve(Entity(np.array(P[:2]), False))
    if kind == "circle":
        if len(P) < 2:
            return None
        r = float(np.linalg.norm(P[1] - P[0]))
        if r < MIN_MM:
            return None
        return _ellipse_curve(P[0], r, r, 0.0, 0.0, 2 * math.pi, True)
    if kind == "hline":
        if len(P) < 2 or abs(P[1][0] - P[0][0]) < MIN_MM:
            return None
        return be.to_curve(Entity(np.array([P[0], (P[1][0], P[0][1])]), False))
    if kind == "vline":
        if len(P) < 2 or abs(P[1][1] - P[0][1]) < MIN_MM:
            return None
        return be.to_curve(Entity(np.array([P[0], (P[0][0], P[1][1])]), False))
    if kind == "polygon":
        if len(P) < 2:
            return None
        r = float(np.linalg.norm(P[1] - P[0]))
        if r < MIN_MM:
            return None
        a0 = math.atan2(P[1][1] - P[0][1], P[1][0] - P[0][0])
        verts = [(P[0][0] + r * math.cos(a0 + 2 * math.pi * k / sides),
                  P[0][1] + r * math.sin(a0 + 2 * math.pi * k / sides)) for k in range(sides)]
        return Entity(np.array(verts, float), True)
    if kind == "catline":
        if len(P) < 2:
            return None
        return be.to_curve(Entity(catmull_centripetal(P), False))
    if kind == "rect":
        if len(P) < 2:
            return None
        (x0, y0), (x1, y1) = P[0], P[1]
        if abs(x1 - x0) < MIN_MM or abs(y1 - y0) < MIN_MM:
            return None
        return Entity(np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], float), True)
    if kind == "arc":
        if len(P) < 3:
            return None
        fit = _fit_circle(P[0], P[1], P[2])
        if fit is None:
            return None
        c, r = fit
        if r < MIN_MM:
            return None
        a0 = math.atan2(P[0][1] - c[1], P[0][0] - c[0])
        a1 = math.atan2(P[2][1] - c[1], P[2][0] - c[0])
        am = math.atan2(P[1][1] - c[1], P[1][0] - c[0])
        ccw = (a1 - a0) % (2 * math.pi)
        to_m = (am - a0) % (2 * math.pi)
        sweep = ccw if to_m < ccw else ccw - 2 * math.pi
        return _ellipse_curve(c, r, r, 0.0, a0, sweep, False)
    if kind == "ellipse":
        if len(P) < 3:
            return None
        v = P[1] - P[0]
        ax = float(np.linalg.norm(v))
        if ax < MIN_MM:
            return None
        rot = math.atan2(v[1], v[0])
        nrm = np.array([-math.sin(rot), math.cos(rot)])
        ay = abs(float(np.dot(P[2] - P[0], nrm)))
        if ay < MIN_MM:
            return None
        return _ellipse_curve(P[0], ax, ay, rot, 0.0, 2 * math.pi, True)
    return None
