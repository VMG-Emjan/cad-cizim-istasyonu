"""Bölütleme (F5, T1–T2): model alanını tek tek detaylara ayırır, başlığını ve detay tipini bulur.

Yöntem: uzak (aykırı) ve çok büyük (çerçeve, pafta kenarı) varlıklar ayrılır; kalanlar kutuları birbirine
'boşluk' kadar yakınsa aynı kümeye girer; her kümenin başlığı içindeki / hemen altındaki en büyük yazıdır.
Sonuç tahmindir: her detayda 'guven' vardır ve başlığı bulunamayan küme tipsiz kalır.
"""
import fnmatch
import math
import re
import statistics
from collections import defaultdict
from functools import lru_cache

import yaml

from . import ayar, bicim
from .kural.genel import ana_kutu, birlesik_bb, tum_varliklar

BASLIK_SOZ = re.compile(r"detay|kesit|gorunus|plan|olcek|nokta|tip|sistem|birlesim")
OLCEK = re.compile(r"(?:olcek|scale|\bo)\s*[:=]?\s*1\s*[/:]\s*(\d{1,4})|\b1\s*[/:]\s*(\d{1,4})\b")
HUCRE_AZAMI = 600


@lru_cache(maxsize=1)
def tip_sozlugu():
    with open(ayar.PROJE_KOKU / "standartlar" / "detay_tipleri.yaml", encoding="utf-8") as f:
        return [(t["tip"], [bicim.sade(s) for s in t["sozcukler"]]) for t in yaml.safe_load(f)["tipler"]]


@lru_cache(maxsize=1)
def _antet():
    with open(ayar.PROJE_KOKU / "standartlar" / "genel.yaml", encoding="utf-8") as f:
        g = yaml.safe_load(f)
    return g["antet_katman_desenleri"], re.compile("|".join(f"(?:{d})" for d in g["antet_not_desenleri"]))


def antet_katmani(ad):
    s = bicim.sade(ad)
    return any(fnmatch.fnmatchcase(s, d) for d in _antet()[0])


def antet_mi(v, katman_adlari=frozenset()):
    """Pafta başlığı / lejant parçası mı: antet katmanında, antet yazısı ya da bir katman adının aynısı (lejant)."""
    if antet_katmani(v["k"]):
        return True
    metin = v.get("icerik_duz") or v.get("metin")
    if not metin:
        return False
    s = re.sub(r"\d+(?:[.,]\d+)?", "#", re.sub(r"\s+", " ", bicim.sade(metin)).strip())
    return bool(_antet()[1].search(s)) or s in katman_adlari


def detay_tipi(baslik):
    """Başlıktaki anahtar sözcüğe göre tip; sözlükteki sıra önceliktir. Eşleşme yoksa None."""
    s = " " + re.sub(r"[^a-z0-9]+", " ", bicim.sade(baslik or "")) + " "
    for tip, sozcukler in tip_sozlugu():
        if any(" " + soz in s for soz in sozcukler):
            return tip
    return None


def olcek_oku(metin):
    m = OLCEK.search(bicim.sade(metin or ""))
    return int(m.group(1) or m.group(2)) if m else None


class _Birlik:
    def __init__(self, n):
        self.ust = list(range(n))

    def bul(self, i):
        while self.ust[i] != i:
            self.ust[i] = self.ust[self.ust[i]]
            i = self.ust[i]
        return i

    def birlestir(self, a, b):
        a, b = self.bul(a), self.bul(b)
        if a != b:
            self.ust[b] = a


def _kesisir(a, b, pay):
    return a[0] - pay <= b[2] and b[0] - pay <= a[2] and a[1] - pay <= b[3] and b[1] - pay <= a[3]


def detaylar(veri, bosluk_kat=4.0, en_az=8):
    """Döndürür: [{id, baslik, tip, olcek, bb, guven, sayi{grup: n}, uyeler{grup: [handle]}}], üstten alta / soldan sağa."""
    kutu = ana_kutu(veri)
    if not kutu:
        return []
    kosegen = math.hypot(kutu[2] - kutu[0], kutu[3] - kutu[1]) or 1.0
    katman_adlari = frozenset(bicim.sade(k["ad"]) for k in veri["tablolar"]["katmanlar"])
    ic = [(g, v) for g, v in tum_varliklar(veri) if v.get("bb") and not antet_mi(v, katman_adlari)
          and kutu[0] - kosegen <= (v["bb"][0] + v["bb"][2]) / 2 <= kutu[2] + kosegen
          and kutu[1] - kosegen <= (v["bb"][1] + v["bb"][3]) / 2 <= kutu[3] + kosegen]
    if len(ic) < en_az:
        return []
    alan = birlesik_bb(v["bb"] for _, v in ic)
    gen, yuk_alan = (alan[2] - alan[0]) or 1.0, (alan[3] - alan[1]) or 1.0
    boylar = [v["yukseklik"] for g, v in ic if g == "metinler" and v["yukseklik"] > 0]
    yazi = statistics.median(boylar) if boylar else kosegen / 400
    # Boşluk küçük yazıya göre: başlıklar ve büyük yazılar ortancayı şişirir, detaylar birbirine yapışır
    kucuk_yazi = sorted(boylar)[len(boylar) // 4] if boylar else yazi
    bosluk = min(max(bosluk_kat * kucuk_yazi, 0.002 * kosegen), max(0.01 * kosegen, 2 * kucuk_yazi))
    alt_pay = max(4 * bosluk, 6 * yazi)  # başlık detayın altında durur; kümeye değmese de bu kadar aşağıda aranır
    hucre = bosluk * 3

    kucuk = []
    for i, (g, v) in enumerate(ic):
        b = v["bb"]
        # Çerçeve, pafta kenarı, uzun aks çizgisi: kümeleri birbirine bağlamasın
        w, h = b[2] - b[0], b[3] - b[1]
        cerceve = w > 0.5 * gen and h > 0.5 * yuk_alan
        uzun_cizgi = (w > 0.8 * gen or h > 0.8 * yuk_alan) and min(w, h) < 0.02 * max(w, h)
        if cerceve or uzun_cizgi:  # tek detaylı çizimde geniş bir ölçü bunlardan biri değildir, kümeye girer
            continue
        if ((b[2] - b[0]) / hucre + 1) * ((b[3] - b[1]) / hucre + 1) > HUCRE_AZAMI:
            continue
        kucuk.append(i)

    birlik = _Birlik(len(ic))
    izgara = defaultdict(list)
    for i in kucuk:
        b = ic[i][1]["bb"]
        for ix in range(int((b[0] - bosluk / 2) // hucre), int((b[2] + bosluk / 2) // hucre) + 1):
            for iy in range(int((b[1] - bosluk / 2) // hucre), int((b[3] + bosluk / 2) // hucre) + 1):
                izgara[(ix, iy)].append(i)
    for liste in izgara.values():
        if len(liste) > 80:  # yoğun hücre: zaten aynı detay
            for j in liste[1:]:
                birlik.birlestir(liste[0], j)
            continue
        for a in range(len(liste)):
            for b in range(a + 1, len(liste)):
                if _kesisir(ic[liste[a]][1]["bb"], ic[liste[b]][1]["bb"], bosluk):
                    birlik.birlestir(liste[a], liste[b])

    kumeler = defaultdict(list)
    for i in kucuk:
        kumeler[birlik.bul(i)].append(i)

    # Bir kümede birden çok başlık varsa (detaylar birbirine değiyor) küme en yakın başlığa göre bölünür
    basliklar = [v for g, v in ic if g == "metinler" and v["yukseklik"] >= yazi
                 and BASLIK_SOZ.search(bicim.sade(v["icerik_duz"])) and len(v["icerik_duz"]) <= 80]
    bolunmus = []
    for uyeler in kumeler.values():
        bb = birlesik_bb(ic[i][1]["bb"] for i in uyeler)
        ic_baslik = [b for b in basliklar if bb[0] - bosluk <= b["konum"][0] <= bb[2] + bosluk
                     and bb[1] - alt_pay <= b["konum"][1] <= bb[3] + bosluk]
        if len(ic_baslik) < 2:
            bolunmus.append(uyeler)
            continue
        parca = defaultdict(list)
        for i in uyeler:
            b = ic[i][1]["bb"]
            cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
            parca[min(range(len(ic_baslik)), key=lambda j: math.hypot(ic_baslik[j]["konum"][0] - cx,
                                                                   ic_baslik[j]["konum"][1] - cy))].append(i)
        bolunmus.extend(parca.values())

    sonuc = []
    for uyeler in bolunmus:
        gruplar = defaultdict(list)
        for i in uyeler:
            gruplar[ic[i][0]].append(ic[i][1])
        if len(uyeler) < en_az and not (len(uyeler) >= 3 and gruplar.get("olculer")):
            continue
        bb = birlesik_bb(v["bb"] for i in uyeler for v in [ic[i][1]])
        # Başlık: küme içindeki ya da hemen altındaki yazılardan en büyüğü; başlık sözcüğü taşıyan önceliklidir
        aday = None
        for g, v in ic:
            if g != "metinler" or not v["icerik_duz"] or not re.search(r"[A-Za-zÇĞİÖŞÜçğıöşü]{3}", v["icerik_duz"]):
                continue
            p = v["konum"]
            if bb[0] - bosluk <= p[0] <= bb[2] + bosluk and bb[1] - alt_pay <= p[1] <= bb[3] + bosluk:
                soz = bool(BASLIK_SOZ.search(bicim.sade(v["icerik_duz"])))
                puan = v["yukseklik"] / yazi + (1.5 if soz else 0)
                if (v["yukseklik"] >= 1.2 * yazi or soz) and (aday is None or puan > aday[0]):
                    aday = (puan, v, soz)
        baslik = aday[1]["icerik_duz"].split("\n")[0].strip() if aday else None
        tum_yazi = " ".join(v["icerik_duz"] for v in gruplar.get("metinler", []))
        guven = 0.2 + (0.35 if aday else 0) + (0.2 if aday and aday[2] else 0) + (0.25 if gruplar.get("olculer") else 0)
        sonuc.append({"baslik": baslik, "tip": detay_tipi(baslik) if baslik else None,
                      "olcek": olcek_oku(baslik) or olcek_oku(tum_yazi), "bb": bb, "guven": round(guven, 2),
                      "sayi": {g: len(l) for g, l in gruplar.items()},
                      "uyeler": {g: [v["h"] for v in l] for g, l in gruplar.items() if g in ("olculer", "metinler", "liderler")}})
    satir = bosluk * 10
    sonuc.sort(key=lambda d: (-round(d["bb"][3] / satir), d["bb"][0]))
    for i, d in enumerate(sonuc, 1):
        d["id"] = f"D{i:02d}"
    return sonuc
