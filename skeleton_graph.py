"""İskeletten (1 piksel kalınlıkta çizgi) kavşak bilgisi korunmuş yol listesi çıkarır."""
from __future__ import annotations
import numpy as np
from scipy import ndimage as ndi

_N8 = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def _neighbors(skel, y, x):
    h, w = skel.shape
    out = []
    for dy, dx in _N8:
        yy, xx = y + dy, x + dx
        if 0 <= yy < h and 0 <= xx < w and skel[yy, xx]:
            out.append((yy, xx))
    return out


class _Edge:
    __slots__ = ("pts", "a", "b")

    def __init__(self, pts, a, b):
        self.pts, self.a, self.b = pts, a, b


def skeleton_to_paths(skel: np.ndarray, dt: np.ndarray | None = None,
                      spur_px: float = 0.0, extend_ends: bool = True):
    """Döner: [(pts (N,2) x,y piksel-merkezi koordinatı, closed_bool), ...]"""
    skel = skel.astype(bool)
    if not skel.any():
        return []
    k = np.ones((3, 3), int)
    deg = ndi.convolve(skel.astype(int), k, mode="constant") - 1
    deg = np.where(skel, deg, 0)
    junc = skel & (deg >= 3)
    jlab, nj = ndi.label(junc, structure=np.ones((3, 3)))
    centroids = {}
    if nj:
        idx = np.arange(1, nj + 1)
        cs = ndi.center_of_mass(junc, jlab, idx)
        for i, c in zip(idx, cs):
            centroids[int(i)] = (c[1], c[0])  # x,y
    chain = skel & ~junc
    clab, nc = ndi.label(chain, structure=np.ones((3, 3)))
    edges: list[_Edge] = []
    loops = []
    endcount = 0
    objs = ndi.find_objects(clab)
    for ci, sl in enumerate(objs, start=1):
        if sl is None:
            continue
        ys, xs = np.nonzero(clab[sl] == ci)
        ys = ys + sl[0].start
        xs = xs + sl[1].start
        pix = set(zip(ys.tolist(), xs.tolist()))
        # uç pikseli bul (bileşen içinde <=1 komşu)
        start = None
        for p in pix:
            nb = [q for q in _neighbors(chain, *p) if q in pix]
            if len(nb) <= 1:
                start = p
                break
        closed = start is None
        if closed:
            start = next(iter(pix))
        order = [start]
        seen = {start}
        cur = start
        while True:
            nb = [q for q in _neighbors(chain, *cur) if q in pix and q not in seen]
            if not nb:
                break
            # ortogonal komşuyu tercih et
            nb.sort(key=lambda q: abs(q[0] - cur[0]) + abs(q[1] - cur[1]))
            cur = nb[0]
            order.append(cur)
            seen.add(cur)
        pts = [(x, y) for (y, x) in order]
        if closed and len(order) >= 3:
            loops.append(np.array(pts, float))
            continue

        def junc_labels(p):
            y, x = p
            labs = []
            for dy, dx in _N8:
                yy, xx = y + dy, x + dx
                if 0 <= yy < jlab.shape[0] and 0 <= xx < jlab.shape[1] and jlab[yy, xx]:
                    if jlab[yy, xx] not in labs:
                        labs.append(int(jlab[yy, xx]))
            return labs

        la = junc_labels(order[0])
        lb = junc_labels(order[-1])
        pts_l = list(pts)
        if len(order) == 1:
            # tek piksel: iki ayrı kümeye bağlanabilir
            a = la[0] if la else None
            b = lb[1] if len(lb) > 1 else None
        else:
            a = la[0] if la else None
            b = lb[0] if lb else None
        if a is not None:
            pts_l.insert(0, centroids[a])
            na = ("j", a)
        else:
            endcount += 1
            na = ("e", endcount)
        if b is not None:
            pts_l.append(centroids[b])
            nb_ = ("j", b)
        else:
            endcount += 1
            nb_ = ("e", endcount)
        edges.append(_Edge(np.array(pts_l, float), na, nb_))

    # --- kısa dalları (spur) buda ---
    def edge_len(e):
        d = np.diff(e.pts, axis=0)
        return float(np.hypot(d[:, 0], d[:, 1]).sum())

    if spur_px > 0:
        for _ in range(4):
            degs = {}
            for e in edges:
                degs[e.a] = degs.get(e.a, 0) + 1
                degs[e.b] = degs.get(e.b, 0) + 1
            rm = []
            for i, e in enumerate(edges):
                ea, eb = e.a[0] == "e", e.b[0] == "e"
                if ea != eb:  # tek ucu serbest
                    other = e.b if ea else e.a
                    if degs[other] >= 3 and edge_len(e) < spur_px:
                        rm.append(i)
            if not rm:
                break
            edges = [e for i, e in enumerate(edges) if i not in set(rm)]

    # --- derece-2 düğümleri birleştir (sahte kavşakları ortadan kaldırır) ---
    changed = True
    while changed:
        changed = False
        inc = {}
        for i, e in enumerate(edges):
            inc.setdefault(e.a, []).append(i)
            inc.setdefault(e.b, []).append(i)
        for node, lst in inc.items():
            if node[0] != "j" or len(lst) != 2 and not (len(lst) == 2):
                continue
            if len(lst) != 2:
                continue
            i, j = lst
            if i == j:
                continue
            e1, e2 = edges[i], edges[j]
            p1 = e1.pts if e1.b == node else e1.pts[::-1]
            n1 = e1.a if e1.b == node else e1.b
            p2 = e2.pts if e2.a == node else e2.pts[::-1]
            n2 = e2.b if e2.a == node else e2.a
            merged = _Edge(np.vstack([p1, p2[1:]]), n1, n2)
            edges = [e for t, e in enumerate(edges) if t not in (i, j)] + [merged]
            changed = True
            break
        # kendi üzerine dönen kenar (a==b) kapalı yola dönüşür
    paths = []
    for e in edges:
        if e.a == e.b and len(e.pts) >= 4:
            paths.append((e.pts[:-1] if np.allclose(e.pts[0], e.pts[-1]) else e.pts, True, e))
        else:
            paths.append((e.pts, False, e))
    for lp in loops:
        paths.append((lp, True, None))

    out = []
    for pts, closed, e in paths:
        pts = np.asarray(pts, float)
        if extend_ends and dt is not None and not closed and e is not None:
            pts = _extend(pts, e, dt)
        out.append((pts, closed))
    return out


def _extend(pts, e, dt):
    """Serbest uçları, yerel çizgi yarı kalınlığı kadar uzat (iskelet ucu kısaltır)."""
    pts = pts.copy()
    for end in (0, -1):
        node = e.a if end == 0 else e.b
        if node[0] != "e" or len(pts) < 3:
            continue
        p = pts[end]
        q = pts[min(len(pts) - 1, 6)] if end == 0 else pts[max(0, len(pts) - 7)]
        v = p - q
        n = np.hypot(*v)
        if n < 1e-6:
            continue
        r = float(dt[int(round(p[1])), int(round(p[0]))])
        r = max(0.0, r - 0.5) * 0.9
        newp = p + v / n * r
        pts = np.vstack([newp, pts]) if end == 0 else np.vstack([pts, newp])
    return pts
