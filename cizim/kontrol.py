"""KONTROL akışı: çıkar -> denetle -> işaret çizimi + kırpımlar -> rapor. Çıktı: cikti/<sınıf>/<proje>/<ad>-<sha1>/."""
import json
import os
import re
import shutil

from . import ayar, bicim, gizlilik, yol
from .cikarim import hat
from .kural import motor
from .rapor import belge, isaret


def cikti_klasoru(kaynak_meta):
    ad = os.path.splitext(os.path.basename(kaynak_meta["yol"]))[0]
    sade = re.sub(r"[^a-z0-9]+", "-", bicim.sade(ad)).strip("-")[:60] or "cizim"
    return yol.yazma_hedefi(ayar.PROJE_KOKU / "cikti" / kaynak_meta["gizlilik_sinifi"]
                            / (kaynak_meta.get("proje_kodu") or "genel") / f"{sade}-{kaynak_meta['sha1'][:8]}")


def kontrol(kaynak, gorsel=True, adaylar=False, yenile=False):
    onbellek, isk = hat.cikar(kaynak, yenile=yenile)
    veri = hat.yukle(onbellek)
    km = veri["kaynak"]
    sonuc = motor.denetle(veri, adaylar=adaylar)
    notlar = list(veri["notlar"]) + sonuc["notlar"]
    hedef = cikti_klasoru(km)
    if hedef.exists():
        shutil.rmtree(hedef)
    hedef.mkdir(parents=True)

    yuk = isaret.yazi_boyu(veri)
    gorseller, isaret_adi = {}, None
    if isk.girdi.suffix.lower() == ".dwg":
        try:
            dwg = isaret.isaret_dwg(sonuc["bulgular"], veri, isk.klasor, yuk)
            if dwg:
                isaret_adi = os.path.splitext(os.path.basename(km["yol"]))[0] + "_AI-ISARET.dwg"
                shutil.copyfile(dwg, hedef / isaret_adi)
        except Exception as e:
            notlar.append(f"İşaret çizimi üretilemedi: {e}")
        if gorsel:
            try:
                gorseller = isaret.kirpimlar(isk, sonuc["bulgular"], veri, hedef / "kirpim", yuk)
            except Exception as e:
                notlar.append(f"Kırpım görselleri üretilemedi: {e}")

    (hedef / "bulgular.json").write_text(json.dumps(
        {"kaynak": km, "ozet": sonuc["ozet"], "bulgular": sonuc["bulgular"], "notlar": notlar,
         "gorseller": gorseller, "isaret_dwg": isaret_adi}, ensure_ascii=False, indent=1), encoding="utf-8")
    belge.html_yaz(hedef / "rapor.html", km, sonuc, gorseller, notlar)
    belge.xlsx_yaz(hedef / "bulgular.xlsx", km, sonuc)
    return {"klasor": hedef, "sinif": km["gizlilik_sinifi"], "ozet": sonuc["ozet"], "bulgular": sonuc["bulgular"],
            "notlar": notlar, "gorseller": gorseller, "isaret_dwg": isaret_adi, "kaynak": km}


def modele_ozet(r, azami=60):
    """Ajanın görebileceği metin: sınıfa göre süzülür ve gösterim günlüğe yazılır."""
    s = r["sinif"]
    satirlar = [f"Sınıf: {s} | Çıktı: {r['klasor']}",
                f"Bulgu: {r['ozet']['toplam']} {r['ozet']['siddet']} | doğrulanamadı: {r['ozet']['dogrulanamadi']}",
                f"Kural adetleri: {r['ozet']['kural']}",
                f"İşaret çizimi: {r['isaret_dwg'] or 'yok'} | görsel: {len(r['gorseller'])}"]
    if not gizlilik.gosterilebilir(s, "veri"):
        satirlar.append("İçerik gösterilmedi (sınıf 'yasak'): bulgu metinleri ve görseller yalnız yerel raporda.")
        return "\n".join(satirlar)
    gizlilik.gunluge_yaz(r["kaynak"]["yol"], s, "bulgu metinleri")
    for n in r["notlar"]:
        satirlar.append(f"Not: {n}")
    for b in r["bulgular"][:azami]:
        satirlar.append(f"{b['id']} [{b['siddet']}] {b['kural']} {b['mesaj']} (katman {b.get('k') or '-'}, "
                        f"handle {','.join(b.get('h', [])[:3]) or '-'})")
    if len(r["bulgular"]) > azami:
        satirlar.append(f"… {len(r['bulgular']) - azami} bulgu daha: bulgular.json")
    return "\n".join(satirlar)
