"""CNC geometri kontrolü.

İki ayrı değerlendirme yapılır (görev tanımındaki şart):
  1) GEOMETRİK uygunluk: açık/kapalı durum, tekrar, kendini kesme, kesişme
  2) TAKIM YOLU uygunluğu: 2 mm uç çapına göre dar boşluk / dar bölge raporu
     (bilgilendirme amaçlıdır; çizgiler arası 2 mm şartı koşulmaz)
"""
from __future__ import annotations
from dataclasses import dataclass, field
import numpy as np
from shapely.geometry import LineString, Polygon, Point
from shapely.ops import nearest_points
from shapely.strtree import STRtree
from . import cleanup


@dataclass
class Issue:
    group: str      # 'geometri' | 'takim'
    kind: str
    severity: str   # 'hata' | 'uyarı' | 'bilgi'
    msg: str
    xy: tuple | None = None
    uids: tuple = ()


@dataclass
class Report:
    issues: list = field(default_factory=list)
    summary: list = field(default_factory=list)

    def count(self, kind):
        return sum(1 for i in self.issues if i.kind == kind)


def _nest_polygons(ents):
    """Kapalı konturlardan iç içe geçmiş (delikli) çokgenler kurar (çift-tek kuralı)."""
    rings = [(e, Polygon(e.pts)) for e in ents if e.closed and len(e.pts) >= 3]
    rings = [(e, pg.buffer(0) if not pg.is_valid else pg) for e, pg in rings]
    rings.sort(key=lambda t: -t[1].area)
    depth = []
    for i, (e, pg) in enumerate(rings):
        d = 0
        pt = pg.representative_point()
        for j in range(i):
            if rings[j][1].contains(pt):
                d += 1
        depth.append(d)
    polys = []
    for i, (e, pg) in enumerate(rings):
        if depth[i] % 2 == 0:
            holes = []
            for j in range(i + 1, len(rings)):
                if depth[j] == depth[i] + 1 and pg.contains(rings[j][1].representative_point()):
                    holes.append(rings[j][1])
            try:
                P = pg
                for h in holes:
                    P = P.difference(h)
                polys.append((e, P))
            except Exception:
                polys.append((e, pg))
    return polys


def run_check(ents, tool_d=2.0, max_markers=150, expect_closed=None) -> Report:
    rep = Report()
    if not ents:
        rep.summary.append("Çizim boş.")
        return rep
    r = tool_d / 2
    geoms = [cleanup.to_line(e) for e in ents]
    n = len(ents)
    n_closed = sum(e.closed for e in ents)
    rep.summary.append(f"Toplam {n} parça: {n_closed} kapalı, {n - n_closed} açık; "
                       f"toplam uzunluk {sum(e.length for e in ents):.1f} mm")

    # ---- 1. GEOMETRİK ----
    # açık uçlu "neredeyse kapalı" konturlar
    for e in ents:
        if not e.closed and len(e.pts) >= 4:
            gap = float(np.hypot(*(e.pts[0] - e.pts[-1])))
            if 0 < gap < max(2.0, 0.05 * e.length):
                rep.issues.append(Issue("geometri", "acik_kontur", "uyarı",
                                        f"Neredeyse kapalı ama açık kontur (uç aralığı {gap:.2f} mm)",
                                        tuple(e.pts[0]), (e.uid,)))
    # tekrar
    red = cleanup.find_redundant(ents, 0.05, 0.9)
    for i in sorted(red):
        rep.issues.append(Issue("geometri", "tekrar", "hata",
                                "Üst üste binen / tekrarlanan çizgi", tuple(ents[i].pts[len(ents[i].pts) // 2]),
                                (ents[i].uid,)))
    # kendini kesme
    for e, g in zip(ents, geoms):
        if len(e.pts) >= 4 and not g.is_simple:
            rep.issues.append(Issue("geometri", "kendini_kesen", "uyarı",
                                    "Kendi üzerini kesen çizgi", tuple(e.pts[len(e.pts) // 2]), (e.uid,)))
    # çizgiler arası gerçek kesişim (kavşak olmayan, iç noktadan geçen)
    tree = STRtree(geoms)
    crosses = 0
    for i, g in enumerate(geoms):
        for j in tree.query(g, predicate="crosses"):
            if j > i:
                crosses += 1
                if crosses <= max_markers:
                    ip = g.intersection(geoms[j])
                    c = ip.centroid
                    rep.issues.append(Issue("geometri", "kesisim", "uyarı",
                                            "İki çizgi birbirini kesiyor",
                                            (c.x, c.y), (ents[i].uid, ents[j].uid)))

    # ---- 2. TAKIM YOLU ----
    # (a) farklı parçalar arası dar boşluk
    narrow = 0
    seen = set()
    for i, g in enumerate(geoms):
        for j in tree.query(g, predicate="dwithin", distance=tool_d):
            if j <= i:
                continue
            d = g.distance(geoms[j])
            if d < 0.02:  # temas/kavşak: boşluk değil
                continue
            narrow += 1
            if narrow <= max_markers:
                a, b = nearest_points(g, geoms[j])
                rep.issues.append(Issue("takim", "dar_bosluk", "bilgi",
                                        f"Çizgiler arası {d:.2f} mm (< {tool_d:g} mm uç çapı): "
                                        "takım yolları çakışabilir",
                                        ((a.x + b.x) / 2, (a.y + b.y) / 2), (ents[i].uid, ents[j].uid)))
    # (b) kapalı konturlarda dar bölge / sığmayan şekil
    polys = _nest_polygons(ents)
    tiny = narrow_reg = 0
    for e, P in polys:
        if P.is_empty:
            continue
        er = P.buffer(-r)
        if er.is_empty:
            tiny += 1
            if tiny <= max_markers:
                c = P.representative_point()
                rep.issues.append(Issue("takim", "sigmayan", "uyarı",
                                        f"Şekil {tool_d:g} mm uca hiç sığmıyor (cep işleme yapılamaz)",
                                        (c.x, c.y), (e.uid,)))
            continue
        lost = P.difference(er.buffer(r))
        parts = list(lost.geoms) if hasattr(lost, "geoms") else [lost]
        # 90° bir köşenin yuvarlak uç kalıntısı ~0.215*r² mm²'dir; bunu dar bölge sayma
        big = [g for g in parts if g.area > max(1.0, 1.2 * r * r)]
        if big:
            narrow_reg += 1
            if narrow_reg <= max_markers:
                g = max(big, key=lambda q: q.area)
                c = g.representative_point()
                rep.issues.append(Issue("takim", "dar_bolge", "bilgi",
                                        f"Dar bölge/sivri uç (<{tool_d:g} mm): uç erişemez, "
                                        f"{sum(q.area for q in big):.1f} mm² kalır",
                                        (c.x, c.y), (e.uid,)))
    # özet
    k = lambda s: rep.count(s)
    rep.summary += [
        "— GEOMETRİK UYGUNLUK —",
        f"  Neredeyse kapalı ama açık kontur: {k('acik_kontur')}",
        f"  Üst üste binen / tekrar eden çizgi: {k('tekrar')}",
        f"  Kendini kesen çizgi: {k('kendini_kesen')}",
        f"  Çizgi-çizgi kesişimi: {crosses}",
        f"— TAKIM YOLU UYGUNLUĞU (uç çapı {tool_d:g} mm) —",
        f"  Dar boşluk (takım yolu çakışma riski): {narrow}",
        f"  Uca sığmayan şekil: {tiny}",
        f"  Erişilemeyen dar bölge içeren kontur: {narrow_reg}",
        "Not: Takım yolu üretimi ArtCAM'de yapılır; bu liste yalnızca bilgilendiricidir.",
    ]
    return rep
