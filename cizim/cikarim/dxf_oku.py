"""DXF -> normalize sözlük (şema ornek-cizim/1). Yalnız okur; DXF'e yazmaz.

Her varlık: h (handle), k (katman), bb [x1, y1, x2, y2]. Sayılar 4 haneye yuvarlanır.
Kişisel veri ($LASTSAVEDBY vb.) alınmaz.
"""
import math
import re
from collections import Counter

import ezdxf
from ezdxf import recover

from .. import CIKARIM_SURUMU, SEMA

NOKTA_SINIRI = 64  # bundan uzun polyline'ların köşe listesi yazılmaz
OLCU_TIPI = {0: "dogrusal", 1: "hizali", 2: "acisal", 3: "cap", 4: "yaricap", 5: "acisal3", 6: "ordinat"}
SAYI = re.compile(r"[-+]?\d+(?:[.,]\d+)?")


def r4(x):
    return round(float(x), 4)


def nk(v):
    return [r4(v[0]), r4(v[1])]


def mes(p, q):
    return math.hypot(p[0] - q[0], p[1] - q[1])


def bb_noktalar(noktalar):
    xs = [p[0] for p in noktalar]
    ys = [p[1] for p in noktalar]
    return [r4(min(xs)), r4(min(ys)), r4(max(xs)), r4(max(ys))]


def sayi_coz(metin):
    """Metindeki ilk sayıyı döndürür (ondalık virgül kabul); yoksa None."""
    m = SAYI.search(metin or "")
    return float(m.group(0).replace(",", ".")) if m else None


def override_sinifi(ham):
    if ham in ("", "<>"):
        return "yok"
    if ham.strip() == "":
        return "gizli"
    if "<>" in ham:
        return "ek"
    return "sayisal" if sayi_coz(ham) is not None else "metin"


def yay_uzunlugu(p, q, bulge):
    kiris = mes(p, q)
    if not bulge or kiris == 0:
        return kiris
    aci = 4 * math.atan(abs(bulge))
    return kiris / (2 * math.sin(aci / 2)) * aci


def _duz(e):
    try:
        return e.plain_text().replace("\r", "").strip()
    except Exception:
        return (e.dxf.get("text") or "").strip()


def _olcu(e, stiller):
    d = e.dxf
    tip = OLCU_TIPI.get(e.dimtype, str(e.dimtype))
    # olcum_ham: geometriden (ölçeksiz). Grup 42 ise AutoCAD'in yazdığı değerdir ve DIMLFAC'ı
    # zaten içerir (tohum çiziminde doğrulandı: 500 birimlik ölçü, DIMLFAC 0.2 -> grup 42 = 100).
    try:
        ham = e.get_measurement()
        ham = float(ham) if not hasattr(ham, "magnitude") else float(ham.magnitude)
    except Exception:
        ham = None
    try:
        lfac = float(e.override().get("dimlfac", 1.0) or 1.0)
    except Exception:
        lfac = float(stiller.get(d.get("dimstyle", ""), {}).get("dimlfac", 1.0))
    acisal = tip in ("acisal", "acisal3")
    g42 = d.get("actual_measurement")
    if g42 is not None:
        olcekli = math.degrees(g42) if acisal else float(g42)
    else:
        olcekli = None if ham is None else (ham if acisal else ham * abs(lfac))
    gorunen = ""
    try:
        blok = e.get_geometry_block()
        if blok is not None:
            gorunen = " ".join(_duz(t) for t in blok if t.dxftype() in ("MTEXT", "TEXT")).strip()
    except Exception:
        pass
    metin = d.get("text", "") or ""
    sinif = override_sinifi(metin)
    sapma = None
    if sinif == "sayisal" and olcekli is not None:
        sapma = r4(sayi_coz(metin) - olcekli)
    noktalar = [d.get(a) for a in ("defpoint", "defpoint2", "defpoint3", "text_midpoint") if d.hasattr(a)]
    noktalar = [p for p in noktalar if p is not None]
    return {
        "stil": d.get("dimstyle", ""), "tip": tip,
        "olcum_ham": None if ham is None else r4(ham), "dimlfac_etkin": r4(lfac),
        "olcum_olcekli": None if olcekli is None else r4(olcekli),
        "metin_ham": metin, "metin_gorunen": gorunen, "override": sinif, "sapma": sapma,
        "defpoints": [nk(p) for p in noktalar],
        "bb": bb_noktalar(noktalar) if noktalar else None,
    }


def _metin(e):
    d = e.dxf
    mt = e.dxftype() == "MTEXT"
    yuk = float(d.get("char_height", 0) if mt else d.get("height", 0))
    icerik = _duz(e)
    p = d.get("insert", (0, 0, 0))
    en_uzun = max((len(s) for s in icerik.split("\n")), default=0)
    w = float(d.get("width", 0)) if mt and d.get("width", 0) else en_uzun * yuk * 0.7
    satir = icerik.count("\n") + 1
    # Hizalama bilinmeden kaba kutu: ekleme noktası çevresinde metin boyu kadar pay
    bb = [r4(p[0] - w), r4(p[1] - yuk * 1.6 * satir), r4(p[0] + w), r4(p[1] + yuk * 1.6)]
    try:
        donme = float(e.get_rotation()) if mt else float(d.get("rotation", 0))
    except Exception:
        donme = 0.0
    return {"tip": "mtext" if mt else "text", "icerik_duz": icerik, "yukseklik": r4(yuk),
            "stil": d.get("style", ""), "konum": nk(p), "donme": r4(donme), "bb": bb}


def _polyline(e):
    if e.dxftype() == "LWPOLYLINE":
        pts = [(x, y, b) for x, y, b in e.get_points("xyb")]
        kapali = bool(e.closed)
    else:
        pts = [(v.dxf.location[0], v.dxf.location[1], v.dxf.get("bulge", 0)) for v in e.vertices]
        kapali = bool(e.is_closed)
    if not pts:
        return None
    uz = sum(yay_uzunlugu(pts[i], pts[i + 1], pts[i][2]) for i in range(len(pts) - 1))
    if kapali:
        uz += yay_uzunlugu(pts[-1], pts[0], pts[-1][2])
    v = {"tip": "polyline", "kapali": kapali, "nokta_sayisi": len(pts), "uzunluk": r4(uz),
         "uc_mesafe": r4(mes(pts[0], pts[-1])), "bb": bb_noktalar(pts)}
    if len(pts) <= NOKTA_SINIRI:
        v["noktalar"] = [nk(p) for p in pts]
    return v


def _cizgi(e):
    t = e.dxftype()
    d = e.dxf
    if t == "LINE":
        p, q = d.start, d.end
        return {"tip": "line", "uzunluk": r4(mes(p, q)), "noktalar": [nk(p), nk(q)],
                "bb": bb_noktalar([p, q])}
    if t in ("LWPOLYLINE", "POLYLINE"):
        return _polyline(e)
    if t in ("CIRCLE", "ARC"):
        c, rr = d.center, float(d.radius)
        v = {"tip": t.lower(), "merkez": nk(c), "yaricap": r4(rr),
             "bb": [r4(c[0] - rr), r4(c[1] - rr), r4(c[0] + rr), r4(c[1] + rr)]}
        if t == "ARC":
            v["acilar"] = [r4(d.start_angle), r4(d.end_angle)]
        return v
    if t == "ELLIPSE":
        c, a = d.center, d.major_axis
        rr = math.hypot(a[0], a[1])
        return {"tip": "ellipse", "merkez": nk(c), "bb": [r4(c[0] - rr), r4(c[1] - rr), r4(c[0] + rr), r4(c[1] + rr)]}
    if t in ("SOLID", "TRACE"):
        pts = [d.get(a) for a in ("vtx0", "vtx1", "vtx2", "vtx3") if d.hasattr(a)]
        return {"tip": "solid", "noktalar": [nk(p) for p in pts], "bb": bb_noktalar(pts)}
    if t == "SPLINE":
        pts = list(e.control_points) or list(e.fit_points)
        return {"tip": "spline", "nokta_sayisi": len(pts), "bb": bb_noktalar(pts) if pts else None}
    return None


def _blok_ref(e, doc):
    d = e.dxf
    ad = d.name
    etkin = ad
    if ad.startswith("*U"):
        try:
            from ezdxf import dynblkhelper
            tanim = dynblkhelper.get_dynamic_block_definition(e, doc)
            if tanim is not None:
                etkin = tanim.name
        except Exception:
            pass
    p = d.insert
    ozn = {}
    for a in getattr(e, "attribs", []):
        ozn[a.dxf.tag] = a.dxf.text
    return {"ad": ad, "etkin_ad": etkin, "konum": nk(p),
            "olcek": [r4(d.get("xscale", 1)), r4(d.get("yscale", 1))], "donme": r4(d.get("rotation", 0)),
            "oznitelikler": ozn, "bb": [r4(p[0]), r4(p[1]), r4(p[0]), r4(p[1])]}


def _lider(e, doc):
    t = e.dxftype()
    if t == "LEADER":
        pts = list(e.vertices)
        metin = ""
        h = e.dxf.get("annotation_handle")
        if h:
            hedef = doc.entitydb.get(h)
            if hedef is not None and hedef.dxftype() in ("MTEXT", "TEXT"):
                metin = _duz(hedef)
        return {"tip": "leader", "metin": metin, "ok_ucu": nk(pts[0]) if pts else None,
                "bb": bb_noktalar(pts) if pts else None}
    metin, pts = "", []
    try:
        metin = e.get_mtext_content()
        metin = ezdxf.tools.text.plain_mtext(metin) if metin else ""
    except Exception:
        pass
    try:
        for kol in e.context.leaders:
            for cizgi in kol.lines:
                pts.extend(cizgi.vertices)
            pts.append(kol.last_leader_point)
    except Exception:
        pass
    return {"tip": "mleader", "metin": metin.strip(), "ok_ucu": nk(pts[0]) if pts else None,
            "bb": bb_noktalar(pts) if pts else None}


def tablolar(doc):
    katmanlar = []
    for la in doc.layers:
        d = la.dxf
        katmanlar.append({"ad": d.name, "renk": abs(d.get("color", 7)), "cizgi_tipi": d.get("linetype", ""),
                          "kapali": la.is_off(), "donuk": la.is_frozen(), "kilitli": la.is_locked(),
                          "plot": bool(d.get("plot", 1))})
    yazi = [{"ad": s.dxf.name, "font": s.dxf.get("font", ""), "bigfont": s.dxf.get("bigfont", ""),
             "yukseklik": r4(s.dxf.get("height", 0)), "genislik": r4(s.dxf.get("width", 1))}
            for s in doc.styles if s.dxf.name]
    olcu = []
    for s in doc.dimstyles:
        d = s.dxf
        olcu.append({"ad": d.name, "dimlfac": r4(d.get("dimlfac", 1.0)), "dimscale": r4(d.get("dimscale", 1.0)),
                     "dimtxt": r4(d.get("dimtxt", 0)), "dimasz": r4(d.get("dimasz", 0)),
                     "dimdec": d.get("dimdec", None), "dimpost": d.get("dimpost", ""),
                     "dimtxsty": d.get("dimtxsty", "")})
    bloklar = []
    for b in doc.blocks:
        if b.is_any_layout:
            continue
        bl = b.block
        bloklar.append({"ad": b.name, "anonim": b.name.startswith("*"), "xref": bool(bl.is_xref),
                        "xref_yol": bl.dxf.get("xref_path", "") if bl.is_xref else "", "varlik_sayisi": len(b)})
    return {"katmanlar": katmanlar, "yazi_stilleri": yazi, "olcu_stilleri": olcu,
            "cizgi_tipleri": [lt.dxf.name for lt in doc.linetypes], "bloklar": bloklar}


def oku(dxf_yolu):
    try:
        return ezdxf.readfile(dxf_yolu), []
    except (ezdxf.DXFStructureError, UnicodeDecodeError) as e:
        doc, denetci = recover.readfile(dxf_yolu)
        return doc, [f"DXF kurtarma kipinde okundu: {e.__class__.__name__}; {len(denetci.errors)} hata"]


def cikar(dxf_yolu, kaynak=None):
    doc, notlar = oku(str(dxf_yolu))
    hd = doc.header
    tab = tablolar(doc)
    stiller = {s["ad"]: s for s in tab["olcu_stilleri"]}
    v = {"olculer": [], "metinler": [], "liderler": [], "blok_ref": [], "cizgiler": [], "taramalar": []}
    diger = Counter()
    msp = doc.modelspace()
    for e in msp:
        t = e.dxftype()
        try:
            if t == "DIMENSION":
                kayit, hedef = _olcu(e, stiller), "olculer"
            elif t in ("TEXT", "MTEXT"):
                kayit, hedef = _metin(e), "metinler"
            elif t in ("LEADER", "MULTILEADER"):
                kayit, hedef = _lider(e, doc), "liderler"
            elif t == "INSERT":
                kayit, hedef = _blok_ref(e, doc), "blok_ref"
            elif t == "HATCH":
                kayit, hedef = {"desen": e.dxf.get("pattern_name", ""), "dolu": bool(e.dxf.get("solid_fill", 0)),
                                "iliskili": bool(e.dxf.get("associative", 0)), "bb": None}, "taramalar"
            else:
                kayit, hedef = _cizgi(e), "cizgiler"
        except Exception as hata:
            diger[f"{t}:hata:{hata.__class__.__name__}"] += 1
            continue
        if kayit is None:
            diger[t] += 1
            continue
        kayit["h"] = e.dxf.handle
        kayit["k"] = e.dxf.get("layer", "0")
        v[hedef].append(kayit)

    say = {ad: len(lst) for ad, lst in v.items()}
    katman_say = Counter(x["k"] for lst in v.values() for x in lst)
    return {
        "sema": SEMA, "cikarim_surumu": CIKARIM_SURUMU, "kaynak": kaynak or {},
        "baslik": {"acadver": hd.get("$ACADVER", ""), "insunits": hd.get("$INSUNITS", 0),
                   "measurement": hd.get("$MEASUREMENT", 0), "dimscale": r4(hd.get("$DIMSCALE", 1.0)),
                   "ltscale": r4(hd.get("$LTSCALE", 1.0)), "dimstyle": hd.get("$DIMSTYLE", ""),
                   "textstyle": hd.get("$TEXTSTYLE", ""),
                   "extmin": nk(hd.get("$EXTMIN", (0, 0, 0))), "extmax": nk(hd.get("$EXTMAX", (0, 0, 0)))},
        "tablolar": tab,
        "yerlesimler": [{"ad": la.name, "model_mi": la.name == "Model", "varlik_sayisi": len(la)} for la in doc.layouts],
        "varliklar": v,
        "diger": dict(diger),
        "istatistik": {"tip": say, "katman": dict(katman_say)},
        "notlar": notlar,
    }
