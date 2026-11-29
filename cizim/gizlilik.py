"""Gizlilik sınıfı: bir kaynağın içeriğinden neyin modele gösterilebileceği (veri/gizlilik.yaml)."""
import json
import time

import yaml

from . import ayar, bicim

SINIFLAR = ("yasak", "veri", "acik")


def _kurallar():
    with open(ayar.PROJE_KOKU / "veri" / "gizlilik.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def sinif(kaynak_yolu):
    g = _kurallar()
    from . import yol  # göreli yol da aynı sınıfı alsın diye tam yola çevrilir
    anahtar = bicim.sade(yol.gercek(kaynak_yolu))
    for k in g.get("kurallar") or []:
        if bicim.sade(k["desen"]) in anahtar:
            return k["sinif"]
    return g.get("varsayilan", "yasak")


def gosterilebilir(s, ne):
    """ne: 'veri' (metin/ölçü içeriği) ya da 'gorsel'."""
    return {"veri": s in ("veri", "acik"), "gorsel": s == "acik"}[ne]


def gunluge_yaz(kaynak, s, ne):
    """Modele içerik gösterilen her seferi kaydeder."""
    satir = {"zaman": time.strftime("%Y-%m-%dT%H:%M:%S"), "kaynak": str(kaynak), "sinif": s, "gosterilen": ne}
    with open(ayar.PROJE_KOKU / "veri" / "gonderim_gunlugu.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(satir, ensure_ascii=False) + "\n")
