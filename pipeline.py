"""Vektörleştirme hattı: ön işleme -> (otomatik analiz) -> centerline / outline / fotoğraf."""
from __future__ import annotations
import time
from dataclasses import dataclass, field, asdict
import numpy as np
import cv2
from scipy import ndimage as ndi
from skimage.morphology import skeletonize

from .imageio import Prepared
from .model import Entity
from .skeleton_graph import skeleton_to_paths
from . import cleanup


@dataclass
class Params:
    mode: str = "auto"          # auto | centerline | outline
    prep: str = "auto"          # auto | otsu | adaptive | photo
    threshold: int = 0          # 0 = otomatik (Otsu)
    invert: bool = False
    tol_mm: float = 0.03        # sadeleştirme toleransı
    smooth_mm: float = 0.35     # yumuşatma (Gauss sigma)
    min_len_mm: float = 1.0     # bundan kısa çizgiler silinir
    spur_mm: float = 1.5        # bundan kısa dallar budanır (centerline)
    speck_mm2: float = 0.25     # bundan küçük lekeler silinir
    close_tol_mm: float = 0.3   # uç-uç aralığı bundan küçükse kontur kapatılır
    dup_tol_mm: float = 0.05    # üst üste binen çizgi toleransı
    work_w: float = 450.0
    work_h: float = 450.0
    margin: float = 0.0
    lazer: bool = False         # Lazer/CNC: renk sınırları tek ortak çizgi


@dataclass
class Result:
    entities: list
    mode_used: str
    reason: str
    scale: float                # mm / işlem pikseli
    offset: tuple               # (ox, oy) mm
    image_rect: tuple           # görselin çalışma alanındaki yeri (x,y,w,h) mm
    seconds: float = 0.0
    log: list = field(default_factory=list)



def remove_small_objects(mask, min_px):
    """Alanı min_px'ten küçük bağlı bileşenleri siler (skimage sürümünden bağımsız)."""
    m = mask.astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    if n <= 1:
        return mask.astype(bool)
    keep = stats[:, cv2.CC_STAT_AREA] >= min_px
    keep[0] = False
    return keep[lab]


def remove_small_holes(mask, min_px):
    inv = ~mask.astype(bool)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(inv.astype(np.uint8), connectivity=4)
    small = stats[:, cv2.CC_STAT_AREA] < min_px
    small[0] = False
    # görüntü kenarına değen arka plan bileşenleri delik değildir
    border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])).tolist())
    for b in border:
        small[b] = False
    return mask.astype(bool) | small[lab]


# ---------------------------------------------------------------- ön işleme
def fg_score(prep: Prepared, p: Params) -> np.ndarray:
    """0..255 arası 'ön plan' skoru: zemin renginden (Lab ΔE) uzaklık."""
    rgb = prep.rgb
    if prep.alpha is not None and (prep.alpha < 250).mean() > 0.02:
        score = prep.alpha.astype(np.float32)
    else:
        blur = cv2.GaussianBlur(rgb, (0, 0), 0.8)
        lab = cv2.cvtColor(blur, cv2.COLOR_RGB2LAB).astype(np.float32)
        b = max(3, min(rgb.shape[:2]) // 100)
        border = np.concatenate([lab[:b].reshape(-1, 3), lab[-b:].reshape(-1, 3),
                                 lab[:, :b].reshape(-1, 3), lab[:, -b:].reshape(-1, 3)])
        bg = np.median(border, axis=0)
        d = np.linalg.norm(lab - bg, axis=2)
        hi = max(float(np.percentile(d, 99.5)), 8.0)
        score = np.clip(d / hi * 255, 0, 255)
    if p.invert:
        score = 255 - score
    return score.astype(np.uint8)


def make_mask(score: np.ndarray, p: Params, scale_mm_px: float):
    if p.prep == "adaptive":
        bs = max(15, (score.shape[1] // 25) | 1)
        sm = cv2.GaussianBlur(score, (0, 0), 1.0)
        m = cv2.adaptiveThreshold(sm, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                  cv2.THRESH_BINARY, bs, -8) > 0
        m &= score > 25
        thr = -1
    else:
        if p.threshold > 0:
            thr = int(p.threshold)
        else:
            thr, _ = cv2.threshold(score, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            thr = int(np.clip(thr, 20, 235))
        sm = cv2.GaussianBlur(score, (0, 0), 1.0)
        m = sm > thr
    area_px = max(4, int(p.speck_mm2 / (scale_mm_px ** 2)))
    m = remove_small_objects(m, area_px)
    m = remove_small_holes(m, area_px)
    return m, thr


# ---------------------------------------------------------------- otomatik analiz
def analyze(prep: Prepared, p: Params, score: np.ndarray):
    """(mode, prep_kind, açıklama) döner."""
    mid = float(((score > 40) & (score < 215)).mean())
    gray = cv2.cvtColor(prep.rgb, cv2.COLOR_RGB2GRAY)
    ent = _entropy(gray)
    if prep.alpha is None and (mid > 0.22 or (ent > 6.2 and mid > 0.12)):
        return "centerline", "photo", (
            f"Fotoğraf algılandı (ara ton oranı %{mid*100:.0f}, entropi {ent:.1f}) -> "
            "yapay görü ile ön plan ayrıştırma + kenar çizgileri")
    m, _ = make_mask(score, p, 1.0)
    if m.sum() == 0:
        return "outline", "otsu", "Ön plan bulunamadı; eşik ayarını deneyin"
    sk = skeletonize(m)
    L = max(int(sk.sum()), 1)
    avgw = m.sum() / L
    rel = avgw / max(m.shape)
    if rel < 0.012:
        return "centerline", "otsu", (f"İnce çizgisel desen (ort. çizgi kalınlığı {avgw:.1f} px, "
                                     f"görselin %{rel*100:.2f}'si) -> merkez çizgisi")
    return "outline", "otsu", (f"Dolu / kalın şekiller (ort. kalınlık {avgw:.1f} px, "
                              f"görselin %{rel*100:.2f}'si) -> kapalı kontur")


def _entropy(gray):
    h = np.bincount(gray.ravel(), minlength=256).astype(float)
    h /= h.sum()
    h = h[h > 0]
    return float(-(h * np.log2(h)).sum())


# ---------------------------------------------------------------- yardımcılar
def _rdp(pts, tol, closed):
    if len(pts) < 4 or tol <= 0:
        return pts
    a = cv2.approxPolyDP(pts.astype(np.float32).reshape(-1, 1, 2), float(tol), bool(closed))
    return a.reshape(-1, 2).astype(float)


def _gauss_open(P, sigma):
    n = len(P)
    if n < 5 or sigma <= 0.3:
        return P
    pad = min(int(3 * sigma) + 1, n - 1)
    left = 2 * P[0] - P[pad:0:-1]
    right = 2 * P[-1] - P[-2:-pad - 2:-1]
    ext = np.vstack([left, P, right])
    f = ndi.gaussian_filter1d(ext, sigma, axis=0, mode="nearest")
    return f[pad:pad + n]


def _corner_idx(P, k, thr_deg, closed):
    n = len(P)
    if n < 2 * k + 3:
        return []
    idx = np.arange(n)
    if closed:
        a, b, c = P[(idx - k) % n], P, P[(idx + k) % n]
    else:
        ia, ic = np.clip(idx - k, 0, n - 1), np.clip(idx + k, 0, n - 1)
        a, b, c = P[ia], P, P[ic]
    v1, v2 = b - a, c - b
    n1, n2 = np.hypot(*v1.T), np.hypot(*v2.T)
    cos = np.einsum("ij,ij->i", v1, v2) / np.maximum(n1 * n2, 1e-9)
    ang = np.degrees(np.arccos(np.clip(cos, -1, 1)))
    if not closed:
        ang[:k] = 0
        ang[-k:] = 0
    out = []
    for i in np.nonzero(ang > thr_deg)[0]:
        lo, hi = max(0, i - k), min(n, i + k + 1)
        if ang[i] >= ang[lo:hi].max():
            if not out or i - out[-1] > k:
                out.append(int(i))
    return out


def smooth_path(P, sigma, closed, corner_deg=62.0):
    """Köşeleri koruyarak yumuşatır. Serbest uçlar ve kavşak noktaları sabit kalır."""
    P = np.asarray(P, float)
    n = len(P)
    if sigma <= 0.3 or n < 6:
        return P
    k = max(4, int(round(2.5 * sigma)))
    corners = _corner_idx(P, k, corner_deg, closed)
    if closed:
        if not corners:
            return ndi.gaussian_filter1d(P, sigma, axis=0, mode="wrap")
        s = corners[0]
        P = np.roll(P, -s, axis=0)
        corners = [(c - s) % n for c in corners]
        cuts = sorted(set([0] + corners + [n]))
        # n noktası = ilk noktanın tekrarı
        P = np.vstack([P, P[:1]])
        cuts = sorted(set(cuts[:-1] + [n]))
        segs = [P[a:b + 1] for a, b in zip(cuts[:-1], cuts[1:])]
        out = [_gauss_open(sg, sigma) for sg in segs]
        res = np.vstack([o[:-1] for o in out])
        return res
    cuts = sorted(set([0] + corners + [n - 1]))
    out = [_gauss_open(P[a:b + 1], sigma) for a, b in zip(cuts[:-1], cuts[1:])]
    res = [out[0]] + [o[1:] for o in out[1:]]
    return np.vstack(res)


def _to_mm(P, s, off):
    return P * s + np.array(off)


# ---------------------------------------------------------------- centerline
def centerline_paths(mask, s, p: Params):
    mask_s = cv2.GaussianBlur(mask.astype(np.float32), (0, 0), 1.2) > 0.5
    mask_s = remove_small_holes(remove_small_objects(mask_s, 12), 12)
    sk = skeletonize(mask_s)
    dt = cv2.distanceTransform(mask_s.astype(np.uint8), cv2.DIST_L2, 5)
    paths = skeleton_to_paths(sk, dt, spur_px=p.spur_mm / s, extend_ends=True)
    sigma = p.smooth_mm / s
    out = []
    for pts, closed in paths:
        pts = pts + 0.5  # piksel merkezi -> kenar koordinatı
        pts = smooth_path(pts, sigma, closed)
        out.append((pts, closed))
    return out


# ---------------------------------------------------------------- outline
def _bez(p0, p1, p2, p3, n):
    t = np.linspace(0, 1, n, endpoint=False)[:, None]
    return ((1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3)


def outline_paths(mask, s, p: Params, log):
    try:
        import potrace
        # potracer: True = ZEMİN kabul eder; ön planı izlemek için maske tersleniyor
        bm = potrace.Bitmap(~mask.astype(bool))
        plist = bm.trace(turdsize=2, turnpolicy=potrace.POTRACE_TURNPOLICY_MINORITY,
                         alphamax=1.0, opticurve=True, opttolerance=0.25)
        out = []
        for curve in plist:
            cur = np.array([curve.start_point.x, curve.start_point.y], float)
            pts = []
            for seg in curve.segments:
                end = np.array([seg.end_point.x, seg.end_point.y], float)
                if seg.is_corner:
                    c = np.array([seg.c.x, seg.c.y], float)
                    pts.append(cur[None])
                    pts.append(c[None])
                else:
                    c1 = np.array([seg.c1.x, seg.c1.y], float)
                    c2 = np.array([seg.c2.x, seg.c2.y], float)
                    ln = np.hypot(*(end - cur))
                    n = int(np.clip(ln / 1.2, 4, 48))
                    pts.append(_bez(cur, c1, c2, end, n))
                cur = end
            P = np.vstack(pts)
            out.append((P, True))
        log.append(f"Potrace: {len(out)} kontur (Bézier segmentleri örneklendi)")
        return out
    except Exception as ex:  # yedek yöntem
        log.append(f"Potrace başarısız ({ex}); OpenCV konturuna geçildi")
        cs, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
        out = []
        for c in cs:
            if len(c) < 5:
                continue
            P = c.reshape(-1, 2).astype(float) + 0.5
            P = smooth_path(P, p.smooth_mm / s, True)
            out.append((P, True))
        return out


# ---------------------------------------------------------------- fotoğraf
def photo_paths(prep: Prepared, s, p: Params, log):
    rgb = prep.rgb
    h, w = rgb.shape[:2]
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    # 1) Ön plan ayrıştırma (GrabCut)
    fg = None
    try:
        sc = 640 / max(h, w)
        small = cv2.resize(rgb, (max(1, int(w * sc)), max(1, int(h * sc))), interpolation=cv2.INTER_AREA)
        sh, sw = small.shape[:2]
        mgn = max(4, int(0.04 * min(sh, sw)))
        gm = np.zeros((sh, sw), np.uint8)
        bgd, fgd = np.zeros((1, 65)), np.zeros((1, 65))
        cv2.grabCut(cv2.cvtColor(small, cv2.COLOR_RGB2BGR), gm, (mgn, mgn, sw - 2 * mgn, sh - 2 * mgn),
                    bgd, fgd, 4, cv2.GC_INIT_WITH_RECT)
        m = np.isin(gm, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        frac = m.mean()
        if 0.04 < frac < 0.96:
            fg = cv2.resize(m, (w, h), interpolation=cv2.INTER_NEAREST).astype(bool)
            log.append(f"GrabCut ön plan oranı %{frac*100:.0f}")
        else:
            log.append("GrabCut anlamlı bir ön plan bulamadı; tüm görsel kullanıldı")
    except Exception as ex:
        log.append(f"GrabCut atlandı: {ex}")
    # 2) Kenarlar
    g = cv2.bilateralFilter(gray, 7, 40, 7)
    g = cv2.createCLAHE(2.0, (8, 8)).apply(g)
    med = float(np.median(g))
    lo, hi = int(max(0, 0.66 * med)), int(min(255, 1.33 * med + 30))
    ed = cv2.Canny(cv2.GaussianBlur(g, (0, 0), 1.4), max(10, lo // 2 + 15), max(40, hi))
    if fg is not None:
        zone = cv2.dilate(fg.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
        ed = np.where(zone, ed, 0).astype(np.uint8)
    ed = cv2.dilate(ed, np.ones((3, 3), np.uint8))
    ed = remove_small_objects(ed > 0, max(30, int(1.5 / (s * s))))
    paths = centerline_paths(ed, s, p)
    # 3) Silüet dış çizgisi
    if fg is not None:
        fgm = remove_small_objects(fg, 200)
        for pts, closed in outline_paths(fgm, s, p, log):
            paths.append((pts, closed))
    return paths


# ---------------------------------------------------------------- ana giriş
def run(prep: Prepared, p: Params, score: np.ndarray | None = None) -> Result:
    t0 = time.time()
    log: list[str] = []
    h, w = prep.rgb.shape[:2]
    avail_w, avail_h = p.work_w - 2 * p.margin, p.work_h - 2 * p.margin
    s = min(avail_w / w, avail_h / h)            # en-boy oranı korunur
    ox = (p.work_w - w * s) / 2
    oy = (p.work_h - h * s) / 2
    if score is None:
        score = fg_score(prep, p)

    mode, kind, reason = p.mode, p.prep, "Kullanıcı seçimi"
    if p.mode == "auto":
        am, ak, reason = analyze(prep, p, score)
        mode = am
        if p.prep == "auto":
            kind = ak                      # 'photo' veya 'otsu'
    elif p.prep == "auto":
        kind = "otsu"                      # kullanıcı modu seçtiyse fotoğraf yolu zorlanmaz
    log.append(reason)

    if p.lazer:
        from .lazer_mode import lazer_paths
        raw = lazer_paths(prep, s, p, log)
        mode_used = "lazer (ortak renk sınırı)"
    elif kind == "photo":
        raw = photo_paths(prep, s, p, log)
        mode_used = "fotoğraf (kenar+silüet)"
    else:
        mask, thr = make_mask(score, p, s)
        log.append(f"Eşik: {thr if thr >= 0 else 'uyarlanabilir'}; ön plan %{mask.mean()*100:.1f}")
        if mode == "centerline":
            raw = centerline_paths(mask, s, p)
            mode_used = "centerline"
        else:
            raw = outline_paths(mask, s, p, log)
            mode_used = "outline"

    ents = []
    tol_px = p.tol_mm / s
    for pts, closed in raw:
        pts = _rdp(pts, tol_px, closed)
        if len(pts) < 2:
            continue
        mm = _to_mm(pts, s, (ox, oy))
        ents.append(Entity(mm, closed))
    log.append(f"Ham çizim parçası: {len(ents)}")
    ents, rep = cleanup.clean(ents, p)
    log.extend(rep)
    return Result(ents, mode_used, reason, s, (ox, oy), (ox, oy, w * s, h * s),
                  time.time() - t0, log)
