"""Elle düzenleme işlemleri (arayüzden bağımsız, test edilebilir)."""
from __future__ import annotations
import numpy as np
import cv2
from .model import Entity, new_uid
from .pipeline import smooth_path
from . import bezier_engine


def close_entity(e: Entity) -> bool:
    if e.closed or len(e.pts) < 3:
        return False
    if getattr(e, "curve", False) and e.anchors is not None:
        bezier_engine.trim_closing(e)
        e.closed = True
        bezier_engine.reset_handles(e)
        return True
    if np.hypot(*(e.pts[0] - e.pts[-1])) < 1e-6:
        e.pts = e.pts[:-1]
    e.closed = True
    return True


def open_entity(e: Entity) -> bool:
    """Kapalı konturu açar: kapanış segmenti kaldırılır."""
    if not e.closed:
        return False
    e.closed = False
    if getattr(e, "curve", False) and e.anchors is not None:
        bezier_engine.reset_handles(e)
    return True


def delete_node(e: Entity, idx: int) -> bool:
    if getattr(e, "curve", False) and e.anchors is not None:
        return bezier_engine.delete_anchor(e, idx)
    min_pts = 3 if e.closed else 2
    if len(e.pts) <= min_pts:
        return False
    e.pts = np.delete(e.pts, idx, axis=0)
    return True


def nearest_on_entity(e: Entity, xy):
    """(parça indeksi i, t, nokta, mesafe): i. ile i+1. nokta arası segmentte en yakın nokta."""
    P = e.coords_closed()
    a, b = P[:-1], P[1:]
    ab = b - a
    L2 = np.maximum((ab ** 2).sum(1), 1e-12)
    t = np.clip(((np.asarray(xy) - a) * ab).sum(1) / L2, 0, 1)
    proj = a + ab * t[:, None]
    d = np.hypot(*(proj - np.asarray(xy)).T)
    i = int(np.argmin(d))
    return i, float(t[i]), proj[i], float(d[i])


def split_entity(e: Entity, xy):
    """Çizgiyi tıklanan noktada böler. Döner: yeni Entity listesi (e yerine)."""
    i, t, q, d = nearest_on_entity(e, xy)
    P = e.pts
    n = len(P)
    if e.closed:
        # kapalı kontur: q noktasından açılan tek bir açık çizgi olur
        ring = np.vstack([P, P[:1]])
        pts = np.vstack([q[None], ring[i + 1:], ring[1:i + 1], q[None]]) if t < 1 else None
        if pts is None:
            return [e]
        return [Entity(_dd(pts), False, new_uid())]
    if t <= 1e-9 and i == 0 or (t >= 1 - 1e-9 and i == n - 2):
        return [e]
    a = np.vstack([P[:i + 1], q[None]])
    b = np.vstack([q[None], P[i + 1:]])
    out = []
    for pts in (a, b):
        pts = _dd(pts)
        if len(pts) >= 2:
            out.append(Entity(pts, False, new_uid()))
    return out or [e]


def _dd(pts):
    if len(pts) < 2:
        return pts
    d = np.hypot(*np.diff(pts, axis=0).T)
    return pts[np.concatenate([[True], d > 1e-9])]


def merge_entities(ents, tol=2.0):
    """Seçilen açık çizgileri uç uca birleştirir. İki parça seçiliyse mesafe sınırı yoktur.
    Döner: (yeni_liste, birleştirme_sayısı)."""
    work = [e.copy() for e in ents if not e.closed]
    closed_ones = [e for e in ents if e.closed]
    unlimited = len(ents) == 2
    merges = 0
    while True:
        best = None
        for i in range(len(work)):
            for j in range(i + 1, len(work)):
                A, B = work[i].pts, work[j].pts
                for ea in (0, -1):
                    for eb in (0, -1):
                        d = float(np.hypot(*(A[ea] - B[eb])))
                        if best is None or d < best[0]:
                            best = (d, i, j, ea, eb)
        if best is None or (best[0] > tol and not unlimited):
            break
        d, i, j, ea, eb = best
        A, B = work[i].pts, work[j].pts
        if ea == 0:
            A = A[::-1]
        if eb == -1:
            B = B[::-1]
        pts = np.vstack([A, B[1:]]) if d < 1e-6 else np.vstack([A, B])
        m = Entity(pts, False, work[i].uid)
        work = [w for k, w in enumerate(work) if k not in (i, j)] + [m]
        merges += 1
        unlimited = False
    res = []
    for e in work:
        if len(e.pts) >= 4 and np.hypot(*(e.pts[0] - e.pts[-1])) < 1e-6:
            e.pts = e.pts[:-1]
            e.closed = True
        res.append(e)
    return closed_ones + res, merges


def simplify_entity(e: Entity, tol: float):
    if getattr(e, "curve", False) and e.anchors is not None:
        if len(e.anchors) >= 4:
            a = cv2.approxPolyDP(e.anchors.astype(np.float32).reshape(-1, 1, 2), float(tol), bool(e.closed))
            a = a.reshape(-1, 2).astype(float)
            if len(a) >= (3 if e.closed else 2):
                e.anchors = a
                bezier_engine.reset_handles(e)
        return
    if len(e.pts) < 4:
        return
    a = cv2.approxPolyDP(e.pts.astype(np.float32).reshape(-1, 1, 2), float(tol), bool(e.closed))
    a = a.reshape(-1, 2).astype(float)
    if len(a) >= (3 if e.closed else 2):
        e.pts = a


def smooth_entity(e: Entity, sigma_mm: float, step_mm=0.15):
    if getattr(e, "curve", False):
        return  # eğriler zaten yumuşaktır; düğüm tutamaçlarıyla düzenlenir
    """Eğriyi eşit aralıklı örnekleyip köşeleri koruyarak yumuşatır."""
    P = e.coords_closed()
    seg = np.hypot(*np.diff(P, axis=0).T)
    L = np.concatenate([[0], np.cumsum(seg)])
    if L[-1] < 1e-6:
        return
    n = max(8, int(L[-1] / step_mm))
    tt = np.linspace(0, L[-1], n + (0 if e.closed else 1), endpoint=not e.closed)
    R = np.stack([np.interp(tt, L, P[:, 0]), np.interp(tt, L, P[:, 1])], 1)
    S = smooth_path(R, sigma_mm / step_mm, e.closed)
    e.pts = S
