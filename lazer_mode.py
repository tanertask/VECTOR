"""Lazer / CNC modu (aşama 1): renk kümeleri arasındaki ortak sınır tek açık çizgi olarak üretilir.

Adımlar: görüntü küçültülür -> K-Means ile K renk kümesi -> komşu piksel etiketleri farklı olan
pikseller sınır maskesi -> iskelet (tek piksel) -> açık polyline. Böylece iki bölge arasındaki
sınır çift çizgi olmaz, tek çizgi olur. Renk kutucukları, K kaydırıcısı, birleştirme ve hariç tutma
aşama 2'dedir.
"""
from __future__ import annotations
import cv2
import numpy as np
from skimage.morphology import skeletonize
from .skeleton_graph import skeleton_to_paths

WORK_MAX = 600      # renk kümelemesi için çalışma boyutu (piksel)
K_DEFAULT = 8


def lazer_paths(prep, s, p, log, k: int = K_DEFAULT):
    rgb = prep.rgb
    h, w = rgb.shape[:2]
    sc = min(1.0, WORK_MAX / max(h, w))
    small = cv2.resize(rgb, (max(1, int(w * sc)), max(1, int(h * sc))), interpolation=cv2.INTER_AREA) if sc < 1 else rgb
    sh, sw = small.shape[:2]
    data = small.reshape(-1, 3).astype(np.float32)
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
    kk = max(2, min(k, len(np.unique(data, axis=0))))
    _, labels, _ = cv2.kmeans(data, kk, None, crit, 3, cv2.KMEANS_PP_CENTERS)
    lab = labels.reshape(sh, sw)
    edge = np.zeros((sh, sw), bool)
    d = lab[:, 1:] != lab[:, :-1]
    edge[:, 1:] |= d
    edge[:, :-1] |= d
    d = lab[1:, :] != lab[:-1, :]
    edge[1:, :] |= d
    edge[:-1, :] |= d
    if sc < 1:
        edge = cv2.resize(edge.astype(np.uint8) * 255, (w, h), interpolation=cv2.INTER_LINEAR) > 127
    sk = skeletonize(edge)
    paths = skeleton_to_paths(sk, None, spur_px=0.0, extend_ends=False)
    out = []
    for pts, closed in paths:
        pts = np.asarray(pts, float) + 0.5
        if len(pts) >= 2:
            out.append((pts, bool(closed)))
    log.append(f"Lazer modu: {kk} renk kümesi, {len(out)} ortak sınır çizgisi")
    return out
