"""Komut satırı: python -X utf8 -m cizim <komut> ...

  kontrol <dwg> [--gorselsiz] [--adaylar] [--yenile]   denetle, rapor + işaret çizimi üret
  cikar   <dwg> [--yenile]                             yalnız çıkarım (önbellek)
  sorgu   <dwg> --tip olculer|metinler|... [--katman K] [--metin REGEX] [--sinir N]
  toplu   <liste.txt> [--yenile]                       listedeki dosyaları önbelleğe al (yalnız teknik ölçü basar)
  envanter tara <kök> | ozet                           proje klasörlerindeki DWG dökümü (dosya açmaz)
  maden [--onay] [--esik N]                            projeler arası kalıplar; --onay Onay Listesi xlsx üretir
  onay <doldurulmuş.xlsx>                              onaylı satırları standartlar/onayli.yaml'a yazar
  sablon [--taslak]                                    ORNEK.dwt üret (onaylı tanımdan; --taslak madencilikten)
  detay <dwg>                                          çizimdeki detayları listele (kimlik, tip, kutu)
  blok <dwg> --detay D03 | --pencere x1,y1,x2,y2 --ad AD   detayı blok kütüphanesine yaz
  pafta <ad> --blok AD=Başlık [--blok …]               kütüphane bloklarından yeni çizim
  sinif   <yol>                                        gizlilik sınıfını göster
"""
import argparse
import json
import re
import sys

from . import gizlilik
from .cikarim import hat


def _kontrol(a):
    from . import kontrol
    r = kontrol.kontrol(a.kaynak, gorsel=not a.gorselsiz, adaylar=a.adaylar, yenile=a.yenile)
    print(kontrol.modele_ozet(r))


def _cikar(a):
    klasor, isk = hat.cikar(a.kaynak, yenile=a.yenile)
    meta = json.loads((klasor / "meta.json").read_text(encoding="utf-8"))
    print(json.dumps({"onbellek": str(klasor), "sinif": meta["kaynak"]["gizlilik_sinifi"], "sureler": meta["sureler"],
                      "istatistik": meta["istatistik"]["tip"], "diger": meta["diger"], "notlar": meta["notlar"]},
                     ensure_ascii=False, indent=1))


def _sorgu(a):
    klasor, isk = hat.cikar(a.kaynak)
    veri = hat.yukle(klasor)
    s = veri["kaynak"]["gizlilik_sinifi"]
    liste = veri["varliklar"].get(a.tip)
    if liste is None:
        sys.exit(f"Bilinmeyen tip: {a.tip}. Seçenekler: {', '.join(veri['varliklar'])}")
    if a.katman:
        liste = [v for v in liste if v["k"].lower() == a.katman.lower()]
    if a.metin:
        d = re.compile(a.metin, re.I)
        liste = [v for v in liste if d.search(v.get("icerik_duz") or v.get("metin") or v.get("metin_gorunen") or "")]
    print(f"{len(liste)} kayıt (sınıf {s})")
    if not gizlilik.gosterilebilir(s, "veri"):
        print("İçerik gösterilmedi (sınıf 'yasak').")
        return
    gizlilik.gunluge_yaz(veri["kaynak"]["yol"], s, f"sorgu {a.tip}")
    for v in liste[:a.sinir]:
        print(json.dumps(v, ensure_ascii=False))


def _toplu(a):
    from . import toplu
    if a.liste == "envanter":
        i, n = (int(x) for x in a.parca.split("/"))
        toplu.envanterden((i, n), a.yenile, a.sure)
    else:
        toplu.calistir(a.liste, a.yenile)


def _maden(a):
    from . import maden
    T, R, G = maden.hepsi(yenile=a.yenile)
    maden.esikli_yazdir(T, R, G, esik=a.esik)
    if a.onay:
        from . import onay
        if a.gorsel:
            print("\nGörsel (üretilen, denenen):", onay.gorseller(T))
        print("\nOnay Listesi:", onay.yaz(T, R, G))


def _sablon(a):
    from . import ayar, kutuphane
    if a.taslak:
        tanim, hedef = kutuphane.taslak_tanim(), ayar.PROJE_KOKU / "cikti" / "yasak" / "onay" / "ORNEK-taslak.dwt"
    else:
        tanim, hedef = kutuphane.onayli_tanim(), ayar.PROJE_KOKU / "standartlar" / "ORNEK.dwt"
        if not tanim or not tanim.get("katmanlar"):
            sys.exit("Onaylı şablon tanımı yok: önce Onay Listesi doldurulup 'cizim onay' çalıştırılmalı (taslak için --taslak).")
    hedef, notlar = kutuphane.sablon_uret(tanim, hedef)
    print(f"Şablon: {hedef} | katman {len(tanim['katmanlar'])}, yazı stili {len(tanim['yazi_stilleri'])}, "
          f"ölçü stili {len(tanim['olcu_stilleri'])}")
    for n in notlar:
        print("Not:", n)


def _detaylar(kaynak):
    from . import bolut
    veri = hat.yukle(hat.cikar(kaynak)[0])
    return veri, bolut.detaylar(veri)


def _detay(a):
    veri, detaylar = _detaylar(a.kaynak)
    s = veri["kaynak"]["gizlilik_sinifi"]
    goster = gizlilik.gosterilebilir(s, "veri")
    print(f"{len(detaylar)} detay (sınıf {s}" + ("" if goster else "; başlıklar gösterilmedi") + ")")
    if goster:
        gizlilik.gunluge_yaz(veri["kaynak"]["yol"], s, "detay başlıkları")
    for d in detaylar:
        print(d["id"], d["tip"] or "-", [round(x, 1) for x in d["bb"]], f"güven {d['guven']}",
              f"ölçü {d['sayi'].get('olculer', 0)}", (d["baslik"] or "") if goster else "")


def _blok(a):
    from . import kutuphane
    if a.detay:
        d = next((x for x in _detaylar(a.kaynak)[1] if x["id"] == a.detay), None)
        if not d:
            sys.exit(f"Detay bulunamadı: {a.detay} (önce: cizim detay <dwg>)")
        pay = 0.05 * max(d["bb"][2] - d["bb"][0], d["bb"][3] - d["bb"][1])
        pencere = [d["bb"][0] - pay, d["bb"][1] - pay, d["bb"][2] + pay, d["bb"][3] + pay]
    elif a.pencere:
        pencere = [float(x) for x in a.pencere.split(",")]
    else:
        sys.exit("--detay ya da --pencere gerekli")
    print("Blok:", kutuphane.blok_cikar(a.kaynak, pencere, a.ad))


def _pafta(a):
    from . import kutuphane
    bloklar = [tuple(b.split("=", 1)) if "=" in b else (b, b) for b in a.blok]
    print("Pafta:", kutuphane.pafta_uret(bloklar, a.ad))


def _onay(a):
    from . import ayar, onay
    if a.ozet:
        from openpyxl import load_workbook
        klasor = ayar.PROJE_KOKU / "cikti" / "yasak" / "onay"
        son = max(klasor.glob("Onay Listesi *.xlsx"), key=lambda p: p.stat().st_mtime)
        wb = load_workbook(son, read_only=True)
        print(f"{son.name} ({son.stat().st_size // 1024} KB), görsel {len(list((klasor / 'gorsel').glob('*.png')))}")
        for ws in wb.worksheets:
            print(f"  {ws.title}: {max(ws.max_row - 2, 0) if ws.title != 'Özet' else ws.max_row} satır")
        return
    if not a.xlsx:
        sys.exit("Doldurulmuş Onay Listesi yolu gerekli (ya da --ozet).")
    print(onay.isle(a.xlsx))


def _envanter(a):
    from . import envanter
    if a.is_ == "tara":
        if not a.kok:
            sys.exit("Taranacak kök gerekli, ör. \\\\<SUNUCU_IP>\\paylasim_1")
        print(envanter.tara(a.kok))
        return
    satirlar, cok = envanter.ozet()
    print(f"{'proje':<10} {'ornek dwg':>9} {'ornek soy':>9} {'gelen dwg':>10} {'gelen aday':>11}")
    for p, e, s, g, i in satirlar:
        print(f"{p:<10} {e or 0:>9} {s or 0:>9} {g or 0:>10} {i or 0:>11}")
    t = [sum(x[i] or 0 for x in satirlar) for i in range(1, 5)]
    print(f"{'TOPLAM':<10} {t[0]:>9} {t[1]:>9} {t[2]:>10} {t[3]:>11}")
    print(f"Birden çok revizyonu olan Örnek Yapı soyu: {cok}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="cizim", description="Çizim İstasyonu")
    alt = p.add_subparsers(dest="komut", required=True)
    k = alt.add_parser("kontrol")
    k.add_argument("kaynak")
    k.add_argument("--gorselsiz", action="store_true")
    k.add_argument("--adaylar", action="store_true")
    k.add_argument("--yenile", action="store_true")
    k.set_defaults(f=_kontrol)
    c = alt.add_parser("cikar")
    c.add_argument("kaynak")
    c.add_argument("--yenile", action="store_true")
    c.set_defaults(f=_cikar)
    s = alt.add_parser("sorgu")
    s.add_argument("kaynak")
    s.add_argument("--tip", required=True)
    s.add_argument("--katman")
    s.add_argument("--metin")
    s.add_argument("--sinir", type=int, default=40)
    s.set_defaults(f=_sorgu)
    t = alt.add_parser("toplu")
    t.add_argument("liste", help="liste dosyası ya da 'envanter'")
    t.add_argument("--yenile", action="store_true")
    t.add_argument("--parca", default="0/1", help="i/n: işlerin n'de i. dilimi (paralel süreçler için)")
    t.add_argument("--sure", type=float, help="en çok bu kadar dakika çalış")
    t.set_defaults(f=_toplu)
    e = alt.add_parser("envanter")
    e.add_argument("is_", metavar="tara|ozet", choices=["tara", "ozet"])
    e.add_argument("kok", nargs="?")
    e.set_defaults(f=_envanter)
    m = alt.add_parser("maden")
    m.add_argument("--yenile", action="store_true")
    m.add_argument("--onay", action="store_true", help="Onay Listesi xlsx üret")
    m.add_argument("--esik", type=int, default=3)
    m.add_argument("--gorsel", action="store_true", help="Onay Listesi satırları için işaretli örnek görseller (AutoCAD, dakikalar sürer)")
    m.set_defaults(f=_maden)
    o = alt.add_parser("onay")
    o.add_argument("xlsx", nargs="?", help="çizimcinin doldurduğu Onay Listesi")
    o.add_argument("--ozet", action="store_true", help="son üretilen listenin sayfa ve satır sayıları (içerik göstermez)")
    o.set_defaults(f=_onay)
    sb = alt.add_parser("sablon")
    sb.add_argument("--taslak", action="store_true", help="onay beklemeden, madencilik toplamından taslak")
    sb.set_defaults(f=_sablon)
    bl = alt.add_parser("blok")
    bl.add_argument("kaynak")
    bl.add_argument("--pencere", help="x1,y1,x2,y2")
    bl.add_argument("--detay", help="detay kimliği, ör. D03 (cizim detay <dwg> listeler)")
    bl.add_argument("--ad", required=True)
    bl.set_defaults(f=_blok)
    dt = alt.add_parser("detay")
    dt.add_argument("kaynak")
    dt.set_defaults(f=_detay)
    pf = alt.add_parser("pafta")
    pf.add_argument("ad")
    pf.add_argument("--blok", action="append", required=True, help="BLOK_ADI=Başlık (birden çok kez)")
    pf.set_defaults(f=_pafta)
    g = alt.add_parser("sinif")
    g.add_argument("kaynak")
    g.set_defaults(f=lambda a: print(gizlilik.sinif(a.kaynak)))
    a = p.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    main()
