"""Toplu çıkarım: liste dosyasındaki ya da envanterden seçilen kaynakları önbelleğe alır.

Kesilirse kaldığı yerden sürer (envanterdeki 'cikarim' tablosu + önbellek). Ekrana yalnız teknik ölçüler
basılır; içerik basılmaz. Paralel çalıştırma: aynı komutu 3–5 ayrı süreçte başlat; süreçler işi tablodan sahiplenir
(dilimleme gerekmez; --parca yalnız elle bölmek istenirse).
"""
import json
import os
import shutil
import time
import zlib

from . import ayar, envanter, yol
from .cikarim import hat


def _durum(p):
    try:
        s = os.stat(yol.uzun(p))
        return (s.st_size, s.st_mtime)
    except OSError:
        return None


def _bir(kaynak, yenile):
    """Tek kaynağı çıkarır; çalışma kopyasını siler (gizli çizim kopyası diskte birikmesin)."""
    once = _durum(kaynak)
    kayit = {"zaman": time.strftime("%Y-%m-%dT%H:%M:%S"), "kaynak": kaynak}
    t0 = time.time()
    isk = None
    try:
        klasor, isk = hat.cikar(kaynak, yenile=yenile)
        meta = json.loads((klasor / "meta.json").read_text(encoding="utf-8"))
        kayit.update(durum="tamam", sha1=isk.sha1, sinif=meta["kaynak"]["gizlilik_sinifi"],
                     proje=meta["kaynak"]["proje_kodu"], sureler=meta["sureler"],
                     istatistik=meta["istatistik"]["tip"], diger=meta["diger"], dwg_surum=isk.dwg_surum)
    except Exception as e:
        kayit.update(durum="hata", hata=f"{e.__class__.__name__}: {e}"[:300])
    if isk is not None:
        shutil.rmtree(isk.klasor, ignore_errors=True)
    kayit["toplam_sn"] = round(time.time() - t0, 1)
    kayit["kaynak_degismedi"] = once == _durum(kaynak)
    return kayit, once


def calistir(liste_dosyasi, yenile=False):
    with open(liste_dosyasi, encoding="utf-8-sig") as f:
        kaynaklar = [s.strip() for s in f if s.strip() and not s.startswith("#")]
    gunluk = ayar.PROJE_KOKU / "veri" / "toplu_gunluk.jsonl"
    ozet = {"tamam": 0, "hata": 0, "kaynak_degisti": 0}
    print(f"{'#':>3} {'proje':<10} {'MB':>6} {'acad sn':>8} {'dxf MB':>7} {'oku sn':>7} {'varlık':>8}  durum")
    for i, k in enumerate(kaynaklar, 1):
        kayit, once = _bir(k, yenile)
        ozet[kayit["durum"]] += 1
        if not kayit["kaynak_degismedi"]:
            ozet["kaynak_degisti"] += 1
        with open(gunluk, "a", encoding="utf-8") as f:
            f.write(json.dumps(kayit, ensure_ascii=False) + "\n")
        s = kayit.get("sureler", {})
        mb = (once[0] / 1e6) if once else 0
        varlik = sum(kayit.get("istatistik", {}).values())
        durum = kayit["durum"] + ("" if kayit["kaynak_degismedi"] else " KAYNAK DEĞİŞTİ") + (
            f" ({kayit['hata'][:60]})" if kayit["durum"] == "hata" else "")
        print(f"{i:>3} {str(kayit.get('proje') or '-'):<10} {mb:>6.1f} {s.get('acad_sn', '-'):>8} "
              f"{s.get('dxf_mb', '-'):>7} {s.get('oku_sn', '-'):>7} {varlik:>8}  {durum}", flush=True)
    print(ozet)
    return ozet


def envanterden(parca=(0, 1), yenile=False, sure_dk=None):
    """Envanterdeki iş listesini (güncel soylar, önceki revizyonlar, gelen adaylar) çıkarır.

    parca=(i, n): işlerin n'de i. dilimi (yol özetine göre) — paralel süreçler çakışmaz.
    """
    isler = [(y, r) for y, r in envanter.is_listesi() if zlib.crc32(y.encode("utf-8")) % parca[1] == parca[0]]
    db = envanter.baglan()
    db.isolation_level = None  # işi sahiplenme tek hamlede (BEGIN IMMEDIATE) yapılır
    bitmis = {y for (y,) in db.execute("SELECT yol FROM cikarim WHERE durum = 'tamam'")} if not yenile else set()
    bekleyen = [(y, r) for y, r in isler if y not in bitmis]
    print(f"dilim {parca[0]}/{parca[1]}: {len(isler)} iş, {len(bekleyen)} bekliyor", flush=True)
    ozet = {"tamam": 0, "hata": 0, "kaynak_degisti": 0}
    bitis = time.time() + sure_dk * 60 if sure_dk else None
    for i, (k, rol) in enumerate(bekleyen, 1):
        if bitis and time.time() > bitis:
            print("süre doldu; kalan işler sonraki çalıştırmada", flush=True)
            break
        # Aynı listeyi birden çok süreç gezer: işi ilk sahiplenen yapar. 45 dk'dan eski 'isleniyor' kaydı ölü sayılır.
        db.execute("BEGIN IMMEDIATE")
        var = db.execute("SELECT durum, zaman FROM cikarim WHERE yol = ?", (k,)).fetchone()
        mesgul = var and (var[0] == "tamam" and not yenile or var[0] == "isleniyor"
                          and time.time() - time.mktime(time.strptime(var[1], "%Y-%m-%dT%H:%M:%S")) < 2700)
        if not mesgul:
            db.execute("INSERT OR REPLACE INTO cikarim (yol, rol, durum, zaman) VALUES (?,?,?,?)",
                       (k, rol, "isleniyor", time.strftime("%Y-%m-%dT%H:%M:%S")))
        db.execute("COMMIT")
        if mesgul:
            continue
        kayit, _ = _bir(k, yenile)
        ozet[kayit["durum"]] += 1
        ozet["kaynak_degisti"] += 0 if kayit["kaynak_degismedi"] else 1
        db.execute("INSERT OR REPLACE INTO cikarim VALUES (?,?,?,?,?,?,?,?,?)",
                   (k, rol, kayit.get("sha1"), kayit.get("sinif"), kayit["durum"], kayit.get("hata"),
                    kayit["toplam_sn"], sum(kayit.get("istatistik", {}).values()), kayit["zaman"]))
        if i % 25 == 0:
            print(f"  {i}/{len(bekleyen)} {ozet}", flush=True)
    db.close()
    print(ozet, flush=True)
    return ozet
