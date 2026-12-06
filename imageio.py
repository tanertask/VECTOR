"""Görsel yükleme (Unicode yol, EXIF yönü, alfa kanalı destekli)."""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
import cv2
from PIL import Image, ImageOps

Image.MAX_IMAGE_PIXELS = 400_000_000
SUPPORTED = (".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp")


@dataclass
class Prepared:
    rgb: np.ndarray            # (H,W,3) uint8
    alpha: np.ndarray | None   # (H,W) uint8 veya None
    orig_size: tuple           # (w,h) orijinal
    path: str = ""


def load_image(path: str, target: int = 1600) -> Prepared:
    im = Image.open(path)
    try:
        im.seek(0)  # çok sayfalı TIFF -> ilk sayfa
    except Exception:
        pass
    im = ImageOps.exif_transpose(im)
    ow, oh = im.size
    if im.mode.startswith("I") or im.mode == "F":      # 16/32-bit gri: 0-255'e ölçekle
        a = np.array(im, dtype=np.float64)
        lo, hi = float(a.min()), float(a.max())
        a = (a - lo) / max(hi - lo, 1e-9) * 255
        im = Image.fromarray(a.astype(np.uint8), "L")
    has_alpha = im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info)
    im = im.convert("RGBA")
    arr = np.array(im)
    rgb = arr[..., :3]
    alpha = arr[..., 3] if has_alpha else None
    if alpha is not None and (alpha > 250).all():
        alpha = None
    h, w = rgb.shape[:2]
    s = target / max(h, w)
    if abs(s - 1) > 0.02:
        interp = cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC
        nw, nh = max(1, round(w * s)), max(1, round(h * s))
        rgb = cv2.resize(rgb, (nw, nh), interpolation=interp)
        if alpha is not None:
            alpha = cv2.resize(alpha, (nw, nh), interpolation=interp)
    if alpha is not None:
        a = alpha[..., None].astype(np.float32) / 255
        rgb = (rgb * a + 255 * (1 - a)).astype(np.uint8)
    return Prepared(np.ascontiguousarray(rgb), alpha, (ow, oh), path)
