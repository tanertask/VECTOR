"""Bézier eğri motoru.

Veri modeli (Entity alanları):
  curve   : True ise çizgi kübik Bézier eğrisidir.
  anchors : (N,2) düğüm noktaları (mm).
  hin     : (N,2) gelen yön tutamacı (düğümden göreli vektör).
  hout    : (N,2) giden yön tutamacı (düğümden göreli vektör).
  ntype   : (N,) düğüm türü: 0 Keskin, 1 Yumuşak, 2 Simetrik.
Entity.pts her zaman örneklenmiş çizgidir; DXF, ölçü ve CNC kontrolü bunu kullanır.

Eğrilik yarıçapı (segment başında): R = 1/κ, κ = (2/3)·|u × (F − A)| / d²
  A: düğüm, u: tutamaç yönü (birim), d: tutamaç uzunluğu, F: segmentin öteki kontrol noktası.
Bu yüzden istenen R için tutamaç uzunluğu d = sqrt((2/3)·|u × (F − A)|·R) olarak bulunur.
"""
from __future__ import annotations
import math
import numpy as np
import cv2

KESKIN, YUMUSAK, SIMETRIK = 0, 1, 2
NTYPE_NAMES = ("Keskin", "Yumuşak", "Simetrik")
CORNER_DEG = 40.0          # bu açıdan keskin dönen düğüm köşe kabul edilir
SAMPLE_STEP_MM = 0.4       # örnekleme aralığı (DXF ve CNC için)


def _cross(a, b):
    return float(a[0] * b[1] - a[1] * b[0])


def auto_handles(A, closed):
    """Catmull-Rom benzeri otomatik tutamaçlar."""
    A = np.asarray(A, float).reshape(-1, 2)
    n = len(A)
    hin = np.zeros((n, 2))
    hout = np.zeros((n, 2))
    if n < 2:
        return hin, hout
    if closed and n >= 3:
        for i in range(n):
            t = (A[(i + 1) % n] - A[i - 1]) / 6.0
            hout[i] = t
            hin[i] = -t
    else:
        for i in range(n):
            if i == 0:
                t = (A[1] - A[0]) / 3.0
            elif i == n - 1:
                t = (A[n - 1] - A[n - 2]) / 3.0
            else:
                t = (A[i + 1] - A[i - 1]) / 6.0
            if i < n - 1:
                hout[i] = t
            if i > 0:
                hin[i] = -t
    # Tutamaçlar komşu segmentin üçte birini geçmesin: eğri çizim sınırlarının dışına taşmasın
    for i in range(n):
        j = (i + 1) % n if closed else i + 1
        if j < n or closed:
            cap = np.linalg.norm(A[j] - A[i]) / 3.0
            L = np.linalg.norm(hout[i])
            if L > cap > 0:
                hout[i] *= cap / L
        k = (i - 1) % n if closed else i - 1
        if k >= 0 or closed:
            cap = np.linalg.norm(A[i] - A[k]) / 3.0
            L = np.linalg.norm(hin[i])
            if L > cap > 0:
                hin[i] *= cap / L
    return hin, hout


def ensure(e):
    n = len(e.anchors)
    if e.hin is None or len(e.hin) != n:
        e.hin = np.zeros((n, 2))
    if e.hout is None or len(e.hout) != n:
        e.hout = np.zeros((n, 2))
    if e.ntype is None or len(e.ntype) != n:
        e.ntype = np.zeros(n, int)


def segments(e):
    A = e.anchors
    n = len(A)
    m = n if e.closed else n - 1
    for i in range(m):
        j = (i + 1) % n
        yield i, j, A[i], A[i] + e.hout[i], A[j] + e.hin[j], A[j]


def sample(e) -> np.ndarray:
    out = []
    for (_, _, P0, P1, P2, P3) in segments(e):
        L = np.linalg.norm(P1 - P0) + np.linalg.norm(P2 - P1) + np.linalg.norm(P3 - P2)
        ns = int(np.clip(L / SAMPLE_STEP_MM + 2, 6, 400))
        t = np.linspace(0, 1, ns, endpoint=False)[:, None]
        out.append((1 - t) ** 3 * P0 + 3 * (1 - t) ** 2 * t * P1 + 3 * (1 - t) * t ** 2 * P2 + t ** 3 * P3)
    if not e.closed:
        out.append(e.anchors[-1:].copy())
    if not out:
        return e.anchors.copy()
    return np.vstack(out)


def rebuild(e):
    """Örneklenmiş çizgiyi (pts) anchor + tutamaçlardan yeniden üretir."""
    if e.anchors is None:
        return e
    ensure(e)
    e.pts = sample(e) if len(e.anchors) >= 2 else e.anchors.copy()
    return e


# ------------------------------------------------------------ yarıçap
def _geom(e, i, side):
    """(tutamaç vektörü, öteki kontrol noktası F, uzak düğüm) ya da None (uç nokta)."""
    A = e.anchors
    n = len(A)
    if side == "out":
        if e.closed:
            j = (i + 1) % n
        elif i >= n - 1:
            return None
        else:
            j = i + 1
        return e.hout[i], A[j] + e.hin[j], A[j]
    if e.closed:
        p = (i - 1) % n
    elif i <= 0:
        return None
    else:
        p = i - 1
    return e.hin[i], A[p] + e.hout[p], A[p]


def _unit(vec, far, A):
    d = float(np.linalg.norm(vec))
    if d > 1e-9:
        return vec / d, d
    dv = far - A
    dl = float(np.linalg.norm(dv))
    return (dv / dl if dl > 1e-12 else np.array([1.0, 0.0])), 0.0


def radius(e, i, side="out") -> float:
    """Eğrilik yarıçapı (mm). 0 = keskin köşe, inf = düz ya da uç nokta."""
    ensure(e)
    g = _geom(e, i, side)
    if g is None:
        return math.inf
    vec, F, _ = g
    d = float(np.linalg.norm(vec))
    if d < 1e-9:
        return 0.0
    c = abs(_cross(vec / d, F - e.anchors[i]))
    if c < 1e-9:
        return math.inf
    return 1.0 / ((2.0 / 3.0) * c / d ** 2)


def set_radius(e, i, side, R):
    ensure(e)
    if not (R > 0) or math.isinf(R):
        raise ValueError("Yarıçap pozitif bir sayı olmalı.")
    g = _geom(e, i, side)
    if g is None:
        raise ValueError("Uç düğümde yarıçap ayarlanamaz.")
    vec, F, far = g
    u, _ = _unit(vec, far, e.anchors[i])
    c = abs(_cross(u, F - e.anchors[i]))
    if c < 1e-9:
        raise ValueError("Bu bölüm düz; eğrilik yarıçapı tanımsız.")
    d = math.sqrt((2.0 / 3.0) * c * R)
    if side == "out":
        e.hout[i] = u * d
    else:
        e.hin[i] = u * d
    _constrain(e, i, side)
    rebuild(e)


# ------------------------------------------------------------ tutamaç kısıtları
def _constrain(e, i, which):
    """Düğüm türüne göre öteki tutamacı ayarlar.
    Yumuşak: yönü ters ve doğrusal, kendi uzunluğu korunur.
    Simetrik: yönü ters ve uzunluğu eşit.  Keskin: serbest."""
    nt = int(e.ntype[i])
    if nt == KESKIN:
        return
    src = e.hout[i] if which == "out" else e.hin[i]
    sd = float(np.linalg.norm(src))
    if sd < 1e-9:
        return
    other = e.hin[i] if which == "out" else e.hout[i]
    other_len = float(np.linalg.norm(other))
    if nt == SIMETRIK or other_len < 1e-9:
        other_len = sd   # karşı tutamaç yoksa (köşeden dönüşen düğüm) yönü ve uzunluğu aynala
    new = -src / sd * other_len
    if which == "out":
        e.hin[i] = new
    else:
        e.hout[i] = new


def set_handle(e, i, kind, offset):
    """kind: 'i' (gelen) veya 'o' (giden). offset düğümden göreli vektör."""
    ensure(e)
    which = "in" if kind in ("i", "in") else "out"
    vec = np.array([float(offset[0]), float(offset[1])])
    if which == "in":
        e.hin[i] = vec
    else:
        e.hout[i] = vec
    _constrain(e, i, which)
    rebuild(e)


def set_angle(e, i, deg):
    """Giden tutamacın yönünü ayarlar (uzunluğu korunur)."""
    ensure(e)
    n = len(e.anchors)
    L = float(np.linalg.norm(e.hout[i]))
    if L < 1e-9 and (e.closed or i < n - 1):
        j = (i + 1) % n
        L = float(np.linalg.norm(e.anchors[j] - e.anchors[i])) / 3.0
    r = math.radians(deg)
    e.hout[i] = L * np.array([math.cos(r), math.sin(r)])
    _constrain(e, i, "out")
    rebuild(e)


def set_ntype(e, i, t):
    ensure(e)
    e.ntype[i] = int(t)
    if int(t) != KESKIN:
        which = "out" if np.linalg.norm(e.hout[i]) >= np.linalg.norm(e.hin[i]) else "in"
        _constrain(e, i, which)
    rebuild(e)


# ------------------------------------------------------------ düğüm işlemleri
def move_anchor(e, i, xy):
    ensure(e)
    e.anchors[i] = (float(xy[0]), float(xy[1]))
    rebuild(e)


def delete_anchor(e, i) -> bool:
    ensure(e)
    n = len(e.anchors)
    if n <= (3 if e.closed else 2):
        return False
    e.anchors = np.delete(e.anchors, i, axis=0)
    e.hin = np.delete(e.hin, i, axis=0)
    e.hout = np.delete(e.hout, i, axis=0)
    e.ntype = np.delete(e.ntype, i, axis=0)
    rebuild(e)
    return True


def trim_closing(e):
    """Son düğüm ilk düğümle aynıysa kaldırır (kapatmadan önce)."""
    ensure(e)
    if len(e.anchors) > 2 and np.hypot(*(e.anchors[0] - e.anchors[-1])) < 1e-6:
        e.anchors = e.anchors[:-1].copy()
        e.hin = e.hin[:-1].copy()
        e.hout = e.hout[:-1].copy()
        e.ntype = e.ntype[:-1].copy()


def reset_handles(e):
    """Tutamaçları açık/kapalı duruma göre yeniden hesaplar (keskin düğümler sıfır kalır)."""
    A = np.asarray(e.anchors, float).reshape(-1, 2)
    n = len(A)
    old = e.ntype if (e.ntype is not None and len(e.ntype) == n) else np.zeros(n, int)
    hin, hout = auto_handles(A, e.closed)
    for i in range(n):
        if int(old[i]) == KESKIN:
            hin[i] = 0.0
            hout[i] = 0.0
    e.anchors = A
    e.hin, e.hout = hin, hout
    e.ntype = np.asarray(old, int).copy()
    e.curve = True
    rebuild(e)


# ------------------------------------------------------------ dönüşüm
def to_curve(e, corner_deg=CORNER_DEG, tol=0.05):
    """Çizgiyi Bézier eğrisine çevirir. Keskin dönüşler (köşeler) korunur."""
    if getattr(e, "curve", False) and e.anchors is not None:
        return rebuild(e)
    P = np.asarray(e.pts, float).reshape(-1, 2)
    if len(P) < 2:
        return e
    closed = bool(e.closed) and len(P) >= 3
    if closed and np.hypot(*(P[0] - P[-1])) < 1e-6:
        P = P[:-1]
    A = cv2.approxPolyDP(P.astype(np.float32).reshape(-1, 1, 2), float(tol), closed)
    A = A.reshape(-1, 2).astype(float)
    if closed and len(A) < 3:
        closed = False
        A = cv2.approxPolyDP(P.astype(np.float32).reshape(-1, 1, 2), float(tol), False).reshape(-1, 2).astype(float)
    if len(A) < 2:
        A = P[[0, -1]].astype(float)
    n = len(A)
    hin, hout = auto_handles(A, closed)
    ntype = np.zeros(n, int)
    for i in range(n):
        if closed:
            prev, nxt = A[(i - 1) % n], A[(i + 1) % n]
        elif 0 < i < n - 1:
            prev, nxt = A[i - 1], A[i + 1]
        else:
            continue
        v1, v2 = A[i] - prev, nxt - A[i]
        l1, l2 = np.linalg.norm(v1), np.linalg.norm(v2)
        if l1 < 1e-9 or l2 < 1e-9:
            continue
        c = float(np.clip(np.dot(v1, v2) / (l1 * l2), -1, 1))
        if math.degrees(math.acos(c)) > corner_deg:
            hin[i] = 0.0
            hout[i] = 0.0
            ntype[i] = KESKIN
    e.curve = True
    e.closed = closed
    e.anchors = A
    e.hin, e.hout, e.ntype = hin, hout, ntype
    return rebuild(e)


def to_polyline(e):
    e.curve = False
    e.anchors = None
    e.hin = None
    e.hout = None
    e.ntype = None
    return e
