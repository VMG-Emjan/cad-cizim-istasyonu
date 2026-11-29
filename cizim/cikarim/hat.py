"""Çıkarım hattı: kaynak -> yerel kopya -> DXF (AutoCAD) -> cikarim.json.gz (önbellek)."""
import gzip
import json
import re
import time
from pathlib import Path

from .. import CIKARIM_SURUMU, ayar, gizlilik, yol
from ..acad import calistir as acad
from ..acad import scr
from . import dxf_oku

PROJE_KODU = re.compile(r"\b(E[MS]?\d{2}-\d{1,4}|O[MS]\d{2}-\d{1,4}|ET\.\d{2}\.\d{2}\.\d{4})\b")


class CikarimHatasi(Exception):
    pass


def onbellek_klasoru(sinif, sha1):
    return yol.yazma_hedefi(ayar.PROJE_KOKU / "onbellek" / sinif / sha1)


def yukle(klasor):
    with gzip.open(Path(klasor) / "cikarim.json.gz", "rt", encoding="utf-8") as f:
        return json.load(f)


def cikar(kaynak, yenile=False):
    """Döndürür: (önbellek klasörü, iş). Önbellekte güncel çıkarım varsa AutoCAD çalışmaz."""
    isk = yol.kaynagi_al(kaynak)
    sinif = gizlilik.sinif(isk.kaynak)
    hedef = onbellek_klasoru(sinif, isk.sha1)
    meta_yol = hedef / "meta.json"
    if not yenile and meta_yol.exists() and (hedef / "cikarim.json.gz").exists():
        meta = json.loads(meta_yol.read_text(encoding="utf-8"))
        if meta.get("cikarim_surumu") == CIKARIM_SURUMU:
            return hedef, isk
    hedef.mkdir(parents=True, exist_ok=True)

    sureler = {}
    acilis = "dogrudan"
    if isk.girdi.suffix.lower() == ".dxf":
        dxf = isk.girdi
    else:
        dxf = isk.klasor / "out.dxf"
        dxf.unlink(missing_ok=True)
        s = acad.calistir(scr.dxf_betigi(dxf, ayar.oku()["dxf_surum"]), isk.klasor, girdi=isk.girdi,
                          ad="dxf", beklenen=[dxf])
        sureler["acad_sn"] = s.sure
        if not s.tamam and not s.zaman_asimi:
            # Dosya doğrudan açılamadı (ör. ErrorStatus=53): boş çizime ekleyerek oku
            s = acad.calistir(scr.dxf_betigi(dxf, ayar.oku()["dxf_surum"], eklenecek=isk.girdi), isk.klasor,
                              ad="dxf_ekleme", beklenen=[dxf], sure_siniri=acad.zaman_asimi_sn(isk.girdi))
            sureler["acad_sn"] += s.sure
            acilis = "ekleme"
        if not s.tamam:
            (hedef / "hata.json").write_text(json.dumps(
                {"asama": "dxf", "zaman_asimi": s.zaman_asimi, "gunluk_sonu": s.gunluk[-2000:]},
                ensure_ascii=False, indent=1), encoding="utf-8")
            raise CikarimHatasi("DXF üretilemedi" + (" (zaman aşımı)" if s.zaman_asimi else ""))
        sureler["dxf_mb"] = round(dxf.stat().st_size / 1e6, 1)

    m = PROJE_KODU.search(isk.kaynak)
    kaynak_meta = {"yol": isk.kaynak, "proje_kodu": m.group(1) if m else None, "gizlilik_sinifi": sinif,
                   "boyut": isk.boyut, "mtime": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(isk.mtime)),
                   "sha1": isk.sha1, "dwg_surum": isk.dwg_surum, "dwl_var": isk.dwl_var, "acilis": acilis}
    t0 = time.time()
    veri = dxf_oku.cikar(dxf, kaynak=kaynak_meta)
    sureler["oku_sn"] = round(time.time() - t0, 1)
    veri["notlar"] += isk.notlar
    if acilis == "ekleme":
        veri["notlar"].append("Dosya doğrudan açılamadı; içerik boş çizime eklenerek okundu. "
                              "Handle'lar ve çizim ayarları (birim vb.) asıl dosyayla eşleşmez.")
    with gzip.open(hedef / "cikarim.json.gz", "wt", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False, separators=(",", ":"))
    meta = {"cikarim_surumu": CIKARIM_SURUMU, "kaynak": kaynak_meta, "sureler": sureler,
            "istatistik": veri["istatistik"], "diger": veri["diger"], "notlar": veri["notlar"]}
    meta_yol.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    if dxf != isk.girdi:
        dxf.unlink(missing_ok=True)
    return hedef, isk
