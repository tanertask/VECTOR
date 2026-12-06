"""ARI proje dosyası (.ariv): ZIP içinde project.json + raster görseller (PNG)."""
from __future__ import annotations
import json
import os
import zipfile
import numpy as np
import cv2
from .model import Entity
from .imageio import Prepared

FORMAT = "ARIV"
VERSION = 1
EXT = ".ariv"


def _encode_png(arr: np.ndarray) -> bytes:
    src = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR) if arr.ndim == 3 else arr
    ok, buf = cv2.imencode(".png", src)
    if not ok:
        raise ValueError("Görsel PNG olarak kodlanamadı.")
    return buf.tobytes()


def _decode(data: bytes, color: bool) -> np.ndarray:
    arr = cv2.imdecode(np.frombuffer(data, np.uint8),
                       cv2.IMREAD_COLOR if color else cv2.IMREAD_GRAYSCALE)
    if arr is None:
        raise ValueError("Proje içindeki görsel okunamadı.")
    return cv2.cvtColor(arr, cv2.COLOR_BGR2RGB) if color else arr


def _entity_to_dict(e):
    d = {"pts": e.pts.tolist(), "closed": bool(e.closed)}
    if e.curve and e.anchors is not None:
        d.update(curve=True, anchors=e.anchors.tolist(), hin=e.hin.tolist(), hout=e.hout.tolist(),
                 ntype=[int(v) for v in e.ntype])
    return d


def _entity_from_dict(d):
    e = Entity(np.asarray(d["pts"], float).reshape(-1, 2), bool(d.get("closed", False)))
    if d.get("curve"):
        e.curve = True
        e.anchors = np.asarray(d["anchors"], float).reshape(-1, 2)
        e.hin = np.asarray(d["hin"], float).reshape(-1, 2)
        e.hout = np.asarray(d["hout"], float).reshape(-1, 2)
        e.ntype = np.asarray(d["ntype"], int)
    return e


def save_project(path: str, doc, prep, settings: dict):
    meta = {
        "format": FORMAT,
        "version": VERSION,
        "work_w": doc.work_w,
        "work_h": doc.work_h,
        "settings": settings,
        "entities": [_entity_to_dict(e) for e in doc.entities],
        "image": None,
    }
    files = {}
    if prep is not None:
        files["images/rgb.png"] = _encode_png(prep.rgb)
        has_alpha = prep.alpha is not None
        if has_alpha:
            files["images/alpha.png"] = _encode_png(prep.alpha)
        meta["image"] = {
            "orig_w": int(prep.orig_size[0]),
            "orig_h": int(prep.orig_size[1]),
            "alpha": has_alpha,
            "name": os.path.basename(prep.path or "görsel"),
        }
    tmp = path + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("project.json", json.dumps(meta, ensure_ascii=False, indent=1))
        for name, data in files.items():
            z.writestr(name, data)
    os.replace(tmp, path)


def load_project(path: str) -> dict:
    """Hata durumunda ValueError (Türkçe mesajla) fırlatır; yarım veri döndürmez."""
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError):
        raise ValueError("Dosya bir ARI proje dosyası değil ya da bozuk.")
    with z:
        try:
            meta = json.loads(z.read("project.json").decode("utf-8"))
        except KeyError:
            raise ValueError("Bu dosyada proje bilgisi (project.json) yok.")
        except (ValueError, UnicodeDecodeError):
            raise ValueError("Proje bilgisi okunamadı; dosya bozulmuş olabilir.")
        if meta.get("format") != FORMAT:
            raise ValueError("Bu dosya ARI proje biçiminde değil.")
        if int(meta.get("version", 0)) > VERSION:
            raise ValueError("Bu proje daha yeni bir ARI sürümüyle kaydedilmiş. Programı güncelleyin.")
        try:
            ents = [_entity_from_dict(d) for d in meta.get("entities", [])]
            prep = None
            img = meta.get("image")
            if img:
                rgb = _decode(z.read("images/rgb.png"), True)
                alpha = _decode(z.read("images/alpha.png"), False) if img.get("alpha") else None
                prep = Prepared(np.ascontiguousarray(rgb), alpha,
                                (int(img["orig_w"]), int(img["orig_h"])), img.get("name", ""))
            return {
                "work_w": float(meta["work_w"]),
                "work_h": float(meta["work_h"]),
                "settings": dict(meta.get("settings", {})),
                "entities": ents,
                "prep": prep,
            }
        except KeyError as ex:
            raise ValueError(f"Proje dosyası eksik bir alan içeriyor: {ex}")
        except (ValueError, TypeError) as ex:
            raise ValueError(f"Proje dosyası okunamadı: {ex}")
