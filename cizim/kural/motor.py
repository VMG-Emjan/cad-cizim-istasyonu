"""Denetim motoru: genel + şirket kurallarını çalıştırır, bulguları sıralar ve numaralar (H-001…)."""
from collections import Counter

from . import genel, sirket

SIRA = {"hata": 0, "uyari": 1, "bilgi": 2}


def denetle(veri, adaylar=False, parametreler=None, sirket_kurallari=True):
    """sirket_kurallari=False: yalnız genel denetimler, onaylı şiddet ayarı da uygulanmaz (madencilik bunu kullanır)."""
    b1, n1 = genel.calistir(veri, parametreler)
    b2, n2 = sirket.calistir(veri, adaylar=adaylar) if sirket_kurallari else ([], [])
    # Onay Listesi'ndeki 'Sorular' kararı: genel kuralın şiddeti değişir ya da kural kapanır
    siddet = sirket.yukle()[1]["siddet"] if sirket_kurallari else {}
    bulgular = []
    for b in b1 + b2:
        yeni = siddet.get(b["kural"])
        if yeni == "kapali":
            continue
        if yeni and b["sonuc"] == "aykiri":
            b["siddet"] = yeni
        bulgular.append(b)
    bulgular.sort(key=lambda b: (b["sonuc"] != "aykiri", SIRA.get(b["siddet"], 9), b["kural"],
                                 -(b["bb"][3] if b.get("bb") else 0), b["bb"][0] if b.get("bb") else 0))
    for i, b in enumerate(bulgular, 1):
        b["id"] = f"H-{i:03d}"
    return {"bulgular": bulgular, "notlar": n1 + n2, "ozet": ozet(bulgular)}


def ozet(bulgular):
    aykiri = [b for b in bulgular if b["sonuc"] == "aykiri"]
    kural, siddet = Counter(), Counter()
    for b in aykiri:
        n = b["adet"] if b.get("ozet") else 1  # özet satırı temsil ettiği bulgu sayısı kadar sayılır
        kural[b["kural"]] += n
        siddet[b["siddet"]] += n
    return {
        "toplam": sum(kural.values()),
        "siddet": dict(siddet),
        "kural": dict(kural),
        "dogrulanamadi": sum(1 for b in bulgular if b["sonuc"] == "dogrulanamadi"),
    }
