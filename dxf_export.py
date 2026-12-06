"""DXF R2007 (AC1021), milimetre birimi.

Eğriler iki biçimde yazılabilir:
- splines=False: eğri örneklenmiş çizgi (LWPOLYLINE) olarak,
- splines=True:  her eğri tek bir SPLINE nesnesi olarak (kübik Bézier ile birebir, düğüm çakışık).
"""
from __future__ import annotations
import os
from datetime import datetime
import numpy as np
import ezdxf
from ezdxf import units
from ezdxf.math import BSpline

LAYER = "ARI_CIZIM"
LAYER_FRAME = "CALISMA_ALANI"


def default_name(folder: str = "") -> str:
    """YYYYMMDD_HHMMSS.dxf (yerel saat); varsa üzerine yazmaz."""
    name = datetime.now().strftime("%Y%m%d_%H%M%S")
    return unique_path(os.path.join(folder, name + ".dxf"))


def unique_path(path: str) -> str:
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    i = 1
    while os.path.exists(f"{base}_{i}{ext}"):
        i += 1
    return f"{base}_{i}{ext}"


def _spline_data(e):
    """Kübik Bézier zincirinden tek clamped B-spline için (kontrol noktaları, düğüm vektörü)."""
    A = np.asarray(e.anchors, float)
    n = len(A)
    segs = n if e.closed else n - 1
    C = [A[0]]
    for i in range(segs):
        j = (i + 1) % n
        C.append(A[i] + e.hout[i])
        C.append(A[j] + e.hin[j])
        C.append(A[j])
    knots = [0.0] * 4
    for k in range(1, segs):
        knots += [float(k)] * 3
    knots += [float(segs)] * 4
    return np.asarray(C, float), knots


def export_dxf(ents, path: str, work_w: float, work_h: float, frame: bool = False,
               version: str = "R2007", splines: bool = False) -> str:
    """Y ekseni çevrilir (modelde Y aşağı, DXF'te yukarı). Sol-alt köşe = (0,0)."""
    doc = ezdxf.new(version, setup=True)   # varsayılan R2007 (AC1021); yedek: R2000 (AC1015)
    doc.units = units.MM
    doc.header["$MEASUREMENT"] = 1
    doc.header["$INSUNITS"] = 4
    doc.layers.add(LAYER, color=7)
    msp = doc.modelspace()
    for e in ents:
        if splines and getattr(e, "curve", False) and e.anchors is not None and len(e.anchors) >= 2:
            C, knots = _spline_data(e)
            C = C.copy()
            C[:, 1] = work_h - C[:, 1]
            bs = BSpline(control_points=[(float(x), float(y), 0.0) for x, y in C], order=4, knots=knots)
            sp = msp.add_spline(dxfattribs={"layer": LAYER})
            sp.apply_construction_tool(bs)
            if e.closed:
                sp.dxf.flags = (sp.dxf.flags or 0) | 1
            continue
        p = np.asarray(e.pts, float).copy()
        if len(p) < 2:
            continue
        p[:, 1] = work_h - p[:, 1]
        pts = [(round(float(x), 4), round(float(y), 4)) for x, y in p]
        if len(pts) == 2 and not e.closed:
            msp.add_line(pts[0], pts[1], dxfattribs={"layer": LAYER})
        else:
            msp.add_lwpolyline(pts, close=bool(e.closed), dxfattribs={"layer": LAYER})
    if frame:
        doc.layers.add(LAYER_FRAME, color=8)
        msp.add_lwpolyline([(0, 0), (work_w, 0), (work_w, work_h), (0, work_h)], close=True,
                           dxfattribs={"layer": LAYER_FRAME})
    path = unique_path(path)
    doc.saveas(path)
    return path


def verify_dxf(path: str) -> dict:
    """Kaydedilen dosyayı tekrar okuyup doğrular."""
    doc = ezdxf.readfile(path)
    xs, ys, n, splines = [], [], 0, 0
    for e in doc.modelspace():
        if e.dxf.layer != LAYER:
            continue
        n += 1
        if e.dxftype() == "LWPOLYLINE":
            for x, y, *_ in e.get_points():
                xs.append(x); ys.append(y)
        elif e.dxftype() == "LINE":
            for q in (e.dxf.start, e.dxf.end):
                xs.append(q.x); ys.append(q.y)
        elif e.dxftype() == "SPLINE":
            splines += 1
            for c in e.control_points:
                xs.append(c[0]); ys.append(c[1])
    res = dict(version=doc.dxfversion, acadver=doc.acad_release, insunits=doc.header.get("$INSUNITS"),
               entities=n, splines=splines)
    if xs:
        res.update(minx=min(xs), maxx=max(xs), miny=min(ys), maxy=max(ys),
                   width=max(xs) - min(xs), height=max(ys) - min(ys))
    return res
