"""Şirket kuralları: standartlar/*.yaml ve standartlar/kurallar/*.yaml (Onay Listesi'nden: onayli.yaml).

Yalnız 'durum: onayli' kurallar çalışır (adaylar=True ile adaylar da). Türler:
  tablo        secici.nesne (katman | yazi_stili | olcu_stili) adları izinli desenlere uyuyor mu
  not_deger    not şablonundaki sayılar onaylı değer(ler)le aynı mı (her '#' bir sayı)
  metin_deger  yazıdaki tek sayı izinli değerlerde ya da aralıkta mı
  yazi_boyu    yazı boyları onaylı boylardan biri mi
  detay_olcu   belirli detay tipinde, belirli nota en yakın ölçü onaylı değerde mi
Hedef bulunamazsa sonuç 'dogrulanamadi' olur, 'aykiri' olmaz.
"""
import fnmatch
import os
import re
from pathlib import Path

import yaml

from .. import ayar, bicim
from .genel import bulgu


def yukle():
    """Döndürür: (kurallar, parametre). parametre['siddet']: genel kural kimliği -> hata/uyari/bilgi/kapali."""
    kok = Path(os.environ.get("CIZIM_STANDART") or ayar.PROJE_KOKU / "standartlar")  # testler geçici klasör verir
    kurallar, parametre = [], {"siddet": {}}
    for f in sorted(list(kok.glob("*.yaml")) + list((kok / "kurallar").glob("*.yaml"))):
        with open(f, encoding="utf-8") as fh:
            icerik = yaml.safe_load(fh) or []
        if isinstance(icerik, dict):
            parametre["siddet"].update((icerik.get("parametre") or {}).get("siddet") or {})
            icerik = icerik.get("kurallar") or []
        for k in icerik:
            k["_dosya"] = f.name
            kurallar.append(k)
    return kurallar, parametre


def _dogrulanamadi(k, neden):
    return {"kural": k["id"], "siddet": "bilgi", "sonuc": "dogrulanamadi", "h": [], "k": None, "bb": None,
            "mesaj": f"{k['ad']}: {neden}"}


def _tablo(k, veri):
    nesne = (k.get("secici") or {}).get("nesne", "katman")
    desenler = [bicim.sade(d) for d in k["beklenen"]["izinli_desen"]]
    uyar = lambda ad: any(fnmatch.fnmatchcase(bicim.sade(ad), d) for d in desenler)
    if nesne == "katman":
        say = veri["istatistik"]["katman"]
    else:
        say = {}
        for v in veri["varliklar"]["metinler" if nesne == "yazi_stili" else "olculer"]:
            say[v["stil"]] = say.get(v["stil"], 0) + 1
    for ad, n in sorted(say.items()):
        if n and not uyar(ad):
            yield bulgu(k["id"], k.get("siddet", "uyari"), f"{k['ad']}: '{ad}' ({n} varlık).", deger=ad)


def _notlar(veri):
    return list(veri["varliklar"]["metinler"]) + [
        {**l, "icerik_duz": l["metin"]} for l in veri["varliklar"]["liderler"] if l.get("metin")]


def _sade_metin(m):
    return re.sub(r"\s+", " ", bicim.sade(m["icerik_duz"]))


def _not_deger(k, veri):
    desen = re.compile(k["secici"]["regex"])
    izinli = [tuple(float(x) for x in d) for d in k["beklenen"]["izinli"]]
    tol = k.get("tolerans", 1e-6)
    gorulen = False
    for m in _notlar(veri):
        for es in desen.finditer(_sade_metin(m)):
            gorulen = True
            deger = tuple(float(g.replace(",", ".")) for g in es.groups())
            if not any(len(i) == len(deger) and all(abs(a - b) <= tol for a, b in zip(i, deger)) for i in izinli):
                yield bulgu(k["id"], k.get("siddet", "uyari"),
                            f"{k['ad']}: notta {' / '.join(f'{x:g}' for x in deger)} yazıyor, onaylı değer "
                            f"{' ya da '.join(' / '.join(f'{x:g}' for x in i) for i in izinli)}.",
                            [m], deger=list(deger), beklenen=[list(i) for i in izinli])
    if not gorulen:
        return


def _metin_deger(k, veri):
    desen = re.compile(k["secici"]["regex"], re.I)
    b = k["beklenen"]
    tol = k.get("tolerans", 1e-6)
    for m in _notlar(veri):
        for es in desen.finditer(bicim.kucuk(m["icerik_duz"])):
            deger = float(es.group(1).replace(",", "."))
            uygun = True
            if "izinli" in b:
                uygun = any(abs(deger - x) <= tol for x in b["izinli"])
            if "min" in b and deger < b["min"] - tol:
                uygun = False
            if "max" in b and deger > b["max"] + tol:
                uygun = False
            if not uygun:
                beklenen = b.get("izinli") or {x: b[x] for x in ("min", "max") if x in b}
                yield bulgu(k["id"], k.get("siddet", "uyari"),
                            f"{k['ad']}: notta {deger:g} {k.get('birim', '')} yazıyor, beklenen {beklenen}.",
                            [m], deger=deger, beklenen=beklenen)


def _yazi_boyu(k, veri):
    izinli = k["beklenen"]["izinli"]
    for m in veri["varliklar"]["metinler"]:
        if m["yukseklik"] > 0 and not any(abs(m["yukseklik"] - x) <= 0.02 * x for x in izinli):
            yield bulgu(k["id"], k.get("siddet", "bilgi"), f"{k['ad']}: yazı boyu {m['yukseklik']:g}.", [m], deger=m["yukseklik"])


def _detay_olcu(k, veri):
    from ..maden import detay_ozetleri  # döngüsel içe aktarma olmasın diye burada
    tip, sec = k["kapsam"]["detay_tipi"], k["secici"]
    beklenen, tol = float(k["beklenen"]["deger"]), k.get("tolerans", 0.5)
    idx = {o["h"]: o for o in veri["varliklar"]["olculer"]}
    detaylar = [d for d in detay_ozetleri(veri) if d["tip"] == tip]
    if not detaylar:
        return
    bulundu = False
    for d in detaylar:
        for yon, deger, yakin, h in d["olculer"]:
            if yon != sec["yon"] or yakin != sec["yakin_not"]:
                continue
            bulundu = True
            if abs(deger - beklenen) > tol:
                yield bulgu(k["id"], k.get("siddet", "uyari"), f"{k['ad']}: ölçü {deger:g}, onaylı değer {beklenen:g}.",
                            [idx[h]], deger=deger, beklenen=beklenen)
    if not bulundu:
        yield _dogrulanamadi(k, f"'{tip}' detayı var ama ilgili ölçü bulunamadı.")


TURLER = {"tablo": _tablo, "not_deger": _not_deger, "metin_deger": _metin_deger, "yazi_boyu": _yazi_boyu,
          "detay_olcu": _detay_olcu}


def calistir(veri, adaylar=False):
    bulgular, notlar = [], []
    kurallar, _ = yukle()
    for k in kurallar:
        if k.get("durum") != "onayli" and not adaylar:
            continue
        tur = TURLER.get(k.get("tur"))
        if not tur:
            notlar.append(f"{k.get('id')}: desteklenmeyen kural türü '{k.get('tur')}' ({k['_dosya']}).")
            continue
        try:
            bulgular.extend(tur(k, veri))
        except Exception as e:
            notlar.append(f"{k.get('id')} çalışmadı: {e.__class__.__name__}: {e}")
    return bulgular, notlar
