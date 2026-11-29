"""Genel (standart gerektirmeyen) denetimler. Her denetim çıkarım sözlüğünü alır, bulgu listesi döndürür.

Bulgu: kural, siddet (hata/uyari/bilgi), sonuc (aykiri/dogrulanamadi), mesaj, h (handle listesi), k, bb.
"""
import math
import os
import re
from collections import defaultdict
from pathlib import Path

from .. import ayar, yol

AZAMI = 40  # kural başına tek tek raporlanan bulgu; fazlası tek satırda özetlenir
TEK_SATIR = {"KAT-001", "KAT-002", "GEO-004"}  # bu kurallar eşiği aşınca yalnız tek özet satırı olur
TEK_SATIR_ESIK = 10
SADE_SAYI = re.compile(r"^\s*[-+]?\d+(?:[.,]\d+)?\s*$")
VARSAYILAN_KATMAN = re.compile(r"^(layer|katman)\s*\d+$", re.I)


def g(x):
    return "?" if x is None else f"{x:g}"


def birlesik_bb(kutular):
    kutular = [b for b in kutular if b]
    if not kutular:
        return None
    return [min(b[0] for b in kutular), min(b[1] for b in kutular), max(b[2] for b in kutular), max(b[3] for b in kutular)]


def bulgu(kural, siddet, mesaj, varliklar=(), **ek):
    varliklar = list(varliklar)
    b = {"kural": kural, "siddet": siddet, "sonuc": "aykiri", "mesaj": mesaj,
         "h": [v["h"] for v in varliklar], "k": varliklar[0]["k"] if varliklar else None,
         "bb": birlesik_bb(v.get("bb") for v in varliklar)}
    b.update(ek)
    return b


def tum_varliklar(veri):
    for grup, liste in veri["varliklar"].items():
        for v in liste:
            yield grup, v


def ana_kutu(veri):
    """Varlık merkezlerinin %5–%95 kutusu: tek tük uzak varlık çizim alanını şişirmesin."""
    xs, ys = [], []
    for _, v in tum_varliklar(veri):
        if v.get("bb"):
            xs.append((v["bb"][0] + v["bb"][2]) / 2)
            ys.append((v["bb"][1] + v["bb"][3]) / 2)
    if len(xs) < 5:
        return None
    xs.sort()
    ys.sort()
    a, b = int(len(xs) * 0.05), max(int(len(xs) * 0.95) - 1, 0)
    return [xs[a], ys[a], xs[b], ys[b]]


def olcu_override(veri, p):
    tol = p.get("olcu_tolerans", 0.5)
    for o in veri["varliklar"]["olculer"]:
        if o["override"] == "sayisal" and o["sapma"] is not None and abs(o["sapma"]) > tol:
            yield bulgu("OLC-001", "hata",
                        f"Ölçü metni elle '{o['metin_ham']}' yazılmış, gerçek ölçü {g(o['olcum_olcekli'])}.",
                        [o], deger=o["metin_ham"], beklenen=o["olcum_olcekli"])
        elif o["override"] in ("metin", "gizli"):
            yield bulgu("OLC-002", "bilgi",
                        "Ölçü değeri gizlenmiş." if o["override"] == "gizli"
                        else f"Ölçü değeri yerine metin yazılmış: '{o['metin_ham']}' (gerçek {g(o['olcum_olcekli'])}).",
                        [o], deger=o["metin_ham"], beklenen=o["olcum_olcekli"])


def patlamis_olcu(veri, p):
    """Sade sayı içeren serbest yazı + aralığı o sayıya eşit iki ok ucu (SOLID) = patlatılmış ölçü."""
    oklar = [c for c in veri["varliklar"]["cizgiler"] if c["tip"] == "solid"]
    if not oklar:
        return
    carpanlar = {1.0} | {abs(s["dimlfac"]) for s in veri["tablolar"]["olcu_stilleri"] if s["dimlfac"]}
    for m in veri["varliklar"]["metinler"]:
        if not SADE_SAYI.match(m["icerik_duz"]):
            continue
        deger = float(m["icerik_duz"].strip().replace(",", "."))
        if deger <= 0:
            continue
        hedefler = [deger / c for c in carpanlar]
        erim = max(hedefler) * 1.2 + m["yukseklik"] * 10
        yakin = [o for o in oklar if math.hypot((o["bb"][0] + o["bb"][2]) / 2 - m["konum"][0],
                                               (o["bb"][1] + o["bb"][3]) / 2 - m["konum"][1]) <= erim][:12]
        eslesti = None
        for i, a in enumerate(yakin):
            for b in yakin[i + 1:]:
                for pa in a["noktalar"]:
                    for pb in b["noktalar"]:
                        d = math.hypot(pa[0] - pb[0], pa[1] - pb[1])
                        if any(abs(d - h) <= max(0.01 * h, 1e-6) for h in hedefler):
                            eslesti = (a, b)
        if eslesti:
            yield bulgu("OLC-003", "uyari",
                        f"Patlatılmış ölçü: '{m['icerik_duz'].strip()}' yazısı artık geometriye bağlı değil.",
                        [m, *eslesti])


def katman_sifir(veri, p):
    for grup, v in tum_varliklar(veri):
        if v["k"] == "0":
            yield bulgu("KAT-001", "uyari", "Varlık '0' katmanında.", [v])
        elif v["k"].lower() == "defpoints" and grup != "olculer":
            yield bulgu("KAT-002", "uyari", "Varlık 'Defpoints' katmanında; çıktıda görünmez.", [v])


def katman_varsayilan_ad(veri, p):
    say = veri["istatistik"]["katman"]
    for k in veri["tablolar"]["katmanlar"]:
        if VARSAYILAN_KATMAN.match(k["ad"]) and say.get(k["ad"]):
            yield bulgu("KAT-003", "bilgi", f"Adlandırılmamış katman '{k['ad']}' kullanılıyor ({say[k['ad']]} varlık).",
                        deger=k["ad"])


def kapanmamis(veri, p):
    for c in veri["varliklar"]["cizgiler"]:
        if c["tip"] != "polyline" or c["kapali"] or c["nokta_sayisi"] < 3:
            continue
        esik = max(p.get("kapanma_mutlak", 1.0), c["uzunluk"] * p.get("kapanma_oran", 0.005))
        if 0 < c["uc_mesafe"] <= esik:
            yield bulgu("GEO-001", "uyari",
                        f"Polyline kapanmamış: uçlar arası {c['uc_mesafe']:g} (alan/açınım hesabı bozulur).", [c])


def kopyalar(veri, p):
    gruplar = defaultdict(list)
    for c in veri["varliklar"]["cizgiler"]:
        if c["tip"] == "line":
            a, b = sorted(tuple(round(x, 3) for x in n) for n in c["noktalar"])
            if a == b:
                continue
            gruplar[("line", a, b)].append(c)
        elif c["tip"] in ("circle", "arc"):
            gruplar[(c["tip"], tuple(round(x, 3) for x in c["merkez"]), round(c["yaricap"], 3),
                     tuple(c.get("acilar", ())))].append(c)
        elif c["tip"] == "polyline" and "noktalar" in c:
            gruplar[("pl", c["kapali"], tuple(tuple(round(x, 3) for x in n) for n in c["noktalar"]))].append(c)
    for m in veri["varliklar"]["metinler"]:
        gruplar[("txt", m["icerik_duz"], tuple(round(x, 3) for x in m["konum"]), m["yukseklik"])].append(m)
    for liste in gruplar.values():
        if len(liste) > 1:
            yield bulgu("GEO-002", "uyari", f"Üst üste {len(liste)} özdeş varlık.", liste)


def sifir_uzunluk(veri, p):
    for c in veri["varliklar"]["cizgiler"]:
        if c["tip"] == "line" and c["uzunluk"] == 0:
            yield bulgu("GEO-004", "bilgi", "Sıfır uzunlukta çizgi.", [c])


def uzak_geometri(veri, p):
    kutu = ana_kutu(veri)
    if not kutu:
        return
    kosegen = math.hypot(kutu[2] - kutu[0], kutu[3] - kutu[1]) or 1.0
    esik = kosegen * p.get("uzaklik_kat", 20)
    for _, v in tum_varliklar(veri):
        b = v.get("bb")
        if not b:
            continue
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        dx = max(kutu[0] - cx, 0, cx - kutu[2])
        dy = max(kutu[1] - cy, 0, cy - kutu[3])
        if math.hypot(dx, dy) > esik:
            yield bulgu("GEO-003", "uyari", "Varlık çizim alanından çok uzakta (ZOOM EXTENTS ve çıktı bozulur).", [v])


def dosya_bozuk(veri, p):
    if veri["kaynak"].get("acilis") == "ekleme":
        yield bulgu("GEN-002", "hata", "Çizim dosyası doğrudan açılamıyor (okuma hatası); onarım gerekiyor.")


def birim(veri, p):
    if veri["kaynak"].get("acilis") == "ekleme":
        return  # birim boş çizimden gelir, asıl dosyanınki bilinmiyor
    if veri["baslik"]["insunits"] == 0:
        yield bulgu("GEN-001", "bilgi", "Çizim birimi tanımsız (INSUNITS = 0); blok/xref eklerken ölçek kayabilir.")


def _font_klasorleri():
    k = [Path(ayar.oku()["acad_konsol"]).parent / "Fonts", Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"]
    yerel = os.environ.get("LOCALAPPDATA")
    if yerel:
        k.append(Path(yerel) / "Microsoft" / "Windows" / "Fonts")
    return [x for x in k if x.exists()]


def eksik_font(veri, p):
    kullanilan = defaultdict(int)
    for m in veri["varliklar"]["metinler"]:
        kullanilan[m["stil"].lower()] += 1
    mevcut = {f.name.lower() for k in _font_klasorleri() for f in k.iterdir()}
    for s in veri["tablolar"]["yazi_stilleri"]:
        n = kullanilan.get(s["ad"].lower(), 0)
        for alan in ("font", "bigfont"):
            ad = (s[alan] or "").strip()
            if not ad or not n:
                continue
            dosya = os.path.basename(ad).lower()
            if "." not in dosya:
                dosya += ".shx"
            if dosya not in mevcut:
                yield bulgu("YAZ-001", "uyari",
                            f"'{s['ad']}' yazı stilinin fontu bu bilgisayarda yok: {ad} ({n} yazı etkilenir).",
                            deger=ad)


def xref(veri, p):
    kaynak = veri["kaynak"].get("yol", "")
    for b in veri["tablolar"]["bloklar"]:
        if not b["xref"]:
            continue
        hedef = b["xref_yol"]
        tam = hedef if os.path.isabs(hedef) or hedef.startswith("\\\\") else os.path.join(os.path.dirname(kaynak), hedef)
        try:
            var = os.path.exists(yol.uzun(tam))
        except OSError:
            var = False
        if not var:
            yield bulgu("XRF-001", "uyari", f"Xref bulunamıyor: '{b['ad']}' -> {hedef}", deger=hedef)


DENETIMLER = [olcu_override, patlamis_olcu, katman_sifir, katman_varsayilan_ad, kapanmamis, kopyalar,
              sifir_uzunluk, uzak_geometri, dosya_bozuk, birim, eksik_font, xref]


def calistir(veri, parametreler=None):
    p = parametreler or {}
    hepsi, notlar = [], []
    for d in DENETIMLER:
        try:
            liste = list(d(veri, p))
        except Exception as e:  # tek denetimin hatası raporu durdurmasın, ama görünür olsun
            notlar.append(f"{d.__name__} denetimi çalışmadı: {e.__class__.__name__}: {e}")
            continue
        gruplar = defaultdict(list)
        for b in liste:
            gruplar[b["kural"]].append(b)
        for kural, bl in gruplar.items():
            if kural in TEK_SATIR and len(bl) > TEK_SATIR_ESIK:
                # Yaygın alışkanlık: tek tek işaretlemek raporu boğar; adet ve örnek handle yeter
                hepsi.append({"kural": kural, "siddet": bl[0]["siddet"], "sonuc": "aykiri",
                              "mesaj": f"{len(bl)} varlık bu durumda (tek tek işaretlenmedi): {bl[0]['mesaj']}",
                              "h": [h for b in bl for h in b["h"]][:200], "k": bl[0]["k"], "bb": None,
                              "ozet": True, "adet": len(bl)})
                continue
            hepsi.extend(bl[:AZAMI])
            if len(bl) > AZAMI:
                kalan = bl[AZAMI:]
                hepsi.append({"kural": kural, "siddet": bl[0]["siddet"], "sonuc": "aykiri",
                              "mesaj": f"Aynı türden {len(kalan)} bulgu daha var (tek tek listelenmedi).",
                              "h": [h for b in kalan for h in b["h"]][:200], "k": None, "bb": None,
                              "ozet": True, "adet": len(kalan)})
    return hepsi, notlar
