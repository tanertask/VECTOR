"""Shapely tabanlı geometri temizleme (mm uzayında)."""
from __future__ import annotations
import numpy as np
from shapely.geometry import LineString
from shapely.ops import unary_union
from shapely.strtree import STRtree
from .model import Entity


def dedupe_points(pts: np.ndarray, eps=1e-6):
    if len(pts) < 2:
        return pts
    d = np.hypot(*np.diff(pts, axis=0).T)
    keep = np.concatenate([[True], d > eps])
    return pts[keep]


def polygon_area(pts):
    x, y = pts[:, 0], pts[:, 1]
    return 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def to_line(e: Entity) -> LineString:
    return LineString(e.coords_closed())


def find_redundant(ents, tol, frac=0.9):
    """Daha uzun bir çizginin tol mesafesi içinde kalan (üst üste binen / çift) çizgilerin
    indeks kümesini döndürür. Kısa olan silinmek üzere işaretlenir."""
    n = len(ents)
    if n < 2:
        return set()
    geoms = [to_line(e) for e in ents]
    lens = np.array([g.length for g in geoms])
    order = np.argsort(-lens)
    tree = STRtree(geoms)
    kept = np.ones(n, bool)
    red = set()
    for rank, i in enumerate(order):
        g = geoms[i]
        if g.length <= 1e-9:
            continue
        cand = tree.query(g, predicate="dwithin", distance=tol)
        cand = [j for j in cand if j != i and kept[j] and (lens[j] > lens[i] or (lens[j] == lens[i] and j < i))]
        if not cand:
            continue
        cover = unary_union([geoms[j] for j in cand]).buffer(tol)
        inside = g.intersection(cover).length
        if inside / g.length >= frac:
            kept[i] = False
            red.add(int(i))
    return red


def clean(ents, p):
    rep = []
    out = []
    dropped_short = 0
    closed_now = 0
    for e in ents:
        pts = dedupe_points(e.pts)
        if e.closed and len(pts) > 2 and np.hypot(*(pts[0] - pts[-1])) < 1e-6:
            pts = pts[:-1]
        if len(pts) < 2:
            dropped_short += 1
            continue
        e = e.copy()
        e.pts = pts
        if e.closed:
            if len(pts) < 3 or polygon_area(pts) < p.speck_mm2 or e.length < p.min_len_mm:
                dropped_short += 1
                continue
        else:
            if e.length < p.min_len_mm:
                dropped_short += 1
                continue
            gap = float(np.hypot(*(pts[0] - pts[-1])))
            if len(pts) >= 4 and gap < p.close_tol_mm and e.length > 6 * max(gap, 1e-3):
                e.closed = True
                closed_now += 1
        out.append(e)
    rep.append(f"Kısa/küçük parça temizliği: {dropped_short} parça silindi")
    if closed_now:
        rep.append(f"Boşluğu {p.close_tol_mm} mm'den küçük {closed_now} çizgi kapatıldı")
    red = find_redundant(out, p.dup_tol_mm, 0.9)
    if red:
        out = [e for i, e in enumerate(out) if i not in red]
    rep.append(f"Üst üste binen/tekrarlanan çizgi: {len(red)} parça silindi")
    return out, rep
