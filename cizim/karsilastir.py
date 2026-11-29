"""Karşılaştırma (F4).

Eksen A — gelen ↔ Örnek Yapı: aynı projedeki müşteri çizimlerinin varlık imzaları toplanır; Örnek Yapı çizimindeki bir varlığın
imzası orada varsa 'miras' (müşteriden gelmiş), yoksa 'ornek' (bizim eklediğimiz) sayılır. İmza konumdan bağımsızdır
(altlık taşınmış olabilir) ama katman adını içerir (miras varlık müşterinin katmanında kalır).
Eksen B — Örnek Yapı Rn ↔ Rn+1: aynı dosya soyunda handle'lar korunur; handle üzerinden eklenen / silinen / değişen bulunur.
"""
import math
import re
from collections import Counter

from . import bicim
from .kural import motor
from .kural.genel import tum_varliklar

SAYI = re.compile(r"\d+(?:[.,]\d+)?")


def sablon(metin):
    """Not şablonu: sayılar '#' olur. Döndürür (şablon, sayılar); not sayılmayacak metinde (None, [])."""
    s = re.sub(r"\s+", " ", bicim.sade(metin or "")).strip()
    if not 4 <= len(s) <= 140 or not re.search(r"[a-z]{3}", s):
        return None, []
    return SAYI.sub("#", s), [float(x.replace(",", ".")) for x in SAYI.findall(s)]


def imza(grup, v):
    """Konumdan bağımsız varlık imzası; imzası anlamsız olan varlıkta None."""
    k = bicim.sade(v["k"])
    if grup == "cizgiler":
        t = v["tip"]
        if t == "line" and v["uzunluk"] > 1e-6:
            p, q = v["noktalar"]
            return ("L", k, round(v["uzunluk"], 1), round(math.degrees(math.atan2(q[1] - p[1], q[0] - p[0])) % 180) % 180)
        if t == "polyline":
            return ("P", k, v["nokta_sayisi"], round(v["uzunluk"], 1))
        if t in ("circle", "arc"):
            return ("C", k, round(v["yaricap"], 2))
        return None
    if grup == "metinler" and v["icerik_duz"]:
        return ("T", bicim.sade(v["icerik_duz"])[:80], round(v["yukseklik"], 2))
    if grup == "blok_ref":
        return ("B", bicim.sade(v["etkin_ad"]))
    if grup == "olculer":
        return ("D", round(v["olcum_olcekli"] or 0, 1), v["metin_ham"])
    if grup == "liderler" and v.get("metin"):
        return ("M", bicim.sade(v["metin"])[:80])
    return None


def gelen_ozeti(veriler):
    """Bir projenin gelen çizimlerinden: imza kümesi, katman adları, not şablonu -> değer kümeleri."""
    imzalar, katmanlar, notlar = set(), set(), {}
    for veri in veriler:
        katmanlar |= {bicim.sade(k["ad"]) for k in veri["tablolar"]["katmanlar"]}
        for g, v in tum_varliklar(veri):
            i = imza(g, v)
            if i:
                imzalar.add(i)
            metin = v.get("icerik_duz") or v.get("metin")
            if metin:
                s, d = sablon(metin)
                if s and d:
                    notlar.setdefault(s, set()).add(tuple(d))
    return {"imza": imzalar, "katman": katmanlar, "not": notlar}


def miras_handlelari(veri, gelen):
    if not gelen:
        return set()
    return {v["h"] for g, v in tum_varliklar(veri) if imza(g, v) in gelen["imza"]}


def _durum(g, v):
    """Aynı handle'ın iki revizyonda değişip değişmediğini anlamak için karşılaştırma anahtarı."""
    if g == "metinler":
        return (v["icerik_duz"], v["k"], tuple(v["konum"]))
    if g == "olculer":
        return (v["olcum_olcekli"], v["metin_ham"], v["k"])
    if g == "liderler":
        return (v.get("metin"), v["k"])
    return (v["k"], tuple(v["bb"]) if v.get("bb") else None)


def rev_farki(eski, yeni):
    """İki revizyonun handle üzerinden farkı. Ortak handle oranı düşükse (yeniden çizilmiş) yalnız kural sayıları döner."""
    a = {v["h"]: (g, v) for g, v in tum_varliklar(eski)}
    b = {v["h"]: (g, v) for g, v in tum_varliklar(yeni)}
    ortak = [h for h in a if h in b and a[h][0] == b[h][0]]
    oran = len(ortak) / max(1, min(len(a), len(b)))
    ka = motor.denetle(eski, sirket_kurallari=False)["ozet"]["kural"]
    kb = motor.denetle(yeni, sirket_kurallari=False)["ozet"]["kural"]
    sonuc = {"ortak_oran": round(oran, 2), "n_eski": len(a), "n_yeni": len(b),
             "kural_eski": ka, "kural_yeni": kb, "karsilastirilabilir": oran >= 0.3}
    if oran < 0.3:
        return sonuc
    eklenen = Counter(g for h, (g, _) in b.items() if h not in a)
    silinen = Counter(g for h, (g, _) in a.items() if h not in b)
    degisen, katman_tasima, not_degisim, olcu_degisim, override = Counter(), Counter(), [], [], Counter()
    for h in ortak:
        g, va = a[h]
        vb = b[h][1]
        if _durum(g, va) == _durum(g, vb):
            continue
        degisen[g] += 1
        if va["k"] != vb["k"]:
            katman_tasima[(va["k"], vb["k"])] += 1
        if g in ("metinler", "liderler"):
            ma, mb = va.get("icerik_duz") or va.get("metin") or "", vb.get("icerik_duz") or vb.get("metin") or ""
            sa, da = sablon(ma)
            sb, db = sablon(mb)
            if sa and sa == sb and da != db:
                not_degisim.append((sa, tuple(da), tuple(db)))
        elif g == "olculer":
            if va["olcum_olcekli"] is not None and vb["olcum_olcekli"] is not None \
                    and abs(va["olcum_olcekli"] - vb["olcum_olcekli"]) > 0.05:
                olcu_degisim.append((round(va["olcum_olcekli"], 1), round(vb["olcum_olcekli"], 1)))
            if va["override"] != vb["override"]:
                override[(va["override"], vb["override"])] += 1
    sonuc.update(eklenen=dict(eklenen), silinen=dict(silinen), degisen=dict(degisen),
                 katman_tasima=[[e, y, n] for (e, y), n in katman_tasima.items()],
                 not_degisim=not_degisim, olcu_degisim=olcu_degisim,
                 override=[[e, y, n] for (e, y), n in override.items()])
    return sonuc
