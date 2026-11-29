"""Envanter (F3): proje klasörlerindeki DWG'lerin dökümü — Örnek Yapı / gelen ayrımı, revizyon soyları, gelen aday süzme.

Yalnız dosya adı, boyut ve tarih okur; hiçbir dosyayı açmaz. Sonuç veri/envanter.sqlite.
"""
import os
import re
import sqlite3
import time

from . import ayar, bicim, yol

PROJE = re.compile(r"^([A-Z]{1,4}\d{0,2}-\d{1,4})\b")  # proje klasörü kodu, ör. PRJ-001
# Revizyon / durum ekleri: soy anahtarından çıkarılır, sıra puanına girer
REV_R = re.compile(r"(?:^|[ .])r(?:ev)?[ .]?(\d{1,2})$")
REV_SAYI = re.compile(r" (\d{2,3})(?:\.(\d{1,2}))?$")
TARIH = re.compile(r"\b\d{1,2}[._-]\d{1,2}[._-]\d{2,4}\b|\b\d{4}[._-]\d{1,2}[._-]\d{1,2}\b")
GURULTU = re.compile(r"\b(kabul gormedi|recover|kopya|copy|son hali|guncel|yeni|eski|iptal|onayli)\b")
ILGILI = re.compile(r"mimari|\bmim\b|cati|cephe|kesit|gorunus|detay|sistem|asik|kusak|yerlesim|vaziyet|kaplama|panel")
ILGISIZ = re.compile(r"donati|kalip|temel|tesisat|elektrik|mekanik|ass[ae]mbl|\bpart\b|ankraj|merdiven|asansor|"
                     r"kolon|kiris|perde|doseme|sihhi|yangin|peyzaj|altyapi|drenaj|topraklama|aydinlatma|"
                     r"betonarme|statik|asma ?tavan|duvar plani|kat plani|mobilya|tefris|imalat resim")

SEMA = """
CREATE TABLE IF NOT EXISTS dosya (
  yol TEXT PRIMARY KEY, proje TEXT, taraf TEXT, ad TEXT, boyut INTEGER, mtime REAL,
  arsiv INTEGER, soy TEXT, rev REAL, ilgili INTEGER, tarama REAL);
CREATE INDEX IF NOT EXISTS dosya_proje ON dosya (proje, taraf);
CREATE TABLE IF NOT EXISTS cikarim (
  yol TEXT PRIMARY KEY, rol TEXT, sha1 TEXT, sinif TEXT, durum TEXT, hata TEXT, sure REAL, varlik INTEGER, zaman TEXT);
"""


def baglan():
    hedef = yol.yazma_hedefi(ayar.PROJE_KOKU / "veri" / "envanter.sqlite")
    db = sqlite3.connect(hedef, timeout=120)
    db.executescript(SEMA)
    return db


def soy_ve_rev(ad):
    """Dosya adından (uzantısız) soy anahtarı ve revizyon sıra puanı. Örn. 'ORN-ABC-B100-04.01' -> ('orn abc b100', 4.01)."""
    s = bicim.sade(os.path.splitext(ad)[0])
    s = TARIH.sub(" ", s)
    s = re.sub(r"[^a-z0-9.]+", " ", s)
    s = GURULTU.sub(" ", s).strip(" .")
    rev = 0.0
    # Revizyon yalnız adın sonunda aranır: 'ORN-300-NOKTA' içindeki 300 bina numarasıdır, revizyon değil
    m = REV_R.search(s) or REV_SAYI.search(s)
    if m:
        rev = float(m.group(1)) + (float(m.group(2)) / 100 if m.lastindex == 2 and m.group(2) else 0)
        s = s[:m.start()]
    return re.sub(r"[^a-z0-9]+", " ", s).strip(), rev


def _gez(kok, say):
    """say['okunamadi']: listelenemeyen klasör / okunamayan dosya sayısı — eksik sayım görünür olsun."""
    try:
        girisler = list(os.scandir(yol.uzun(kok)))
    except OSError:
        say["okunamadi"] += 1
        return
    for g in girisler:
        tam = os.path.join(kok, g.name)
        try:
            if g.is_dir(follow_symlinks=False):
                yield from _gez(tam, say)
            elif g.name.lower().endswith(".dwg"):
                st = g.stat()
                yield tam, g.name, st.st_size, st.st_mtime
        except OSError:
            say["okunamadi"] += 1


def proje_klasorleri(kok, derinlik=3):
    try:
        girisler = [g for g in os.scandir(yol.uzun(kok)) if g.is_dir(follow_symlinks=False)]
    except OSError:
        return
    for g in girisler:
        m = PROJE.match(g.name)
        if m:
            yield m.group(1), os.path.join(kok, g.name)
        elif derinlik > 1:
            yield from proje_klasorleri(os.path.join(kok, g.name), derinlik - 1)


def tara(kok):
    """Kökün altındaki proje klasörlerini tarar; Örnek Yapı ve Gelen altındaki DWG'leri kaydeder."""
    yol.kaynak_denetle(kok)
    db = baglan()
    simdi = time.time()
    say = {"proje": 0, "ornek": 0, "gelen": 0, "okunamadi": 0}
    for kod, klasor in proje_klasorleri(kok):
        say["proje"] += 1
        try:
            teknik = [g.name for g in os.scandir(yol.uzun(klasor)) if g.is_dir() and g.name.startswith("4)")]
        except OSError:
            say["okunamadi"] += 1
            continue
        for t in teknik:
            for alt in os.scandir(yol.uzun(os.path.join(klasor, t))):
                if not alt.is_dir():
                    continue
                anahtar = bicim.sade(alt.name)
                taraf = "ornek" if anahtar == "ornek" else "gelen" if anahtar.startswith("gelen") else None
                if not taraf:
                    continue
                for tam, ad, boyut, mtime in _gez(os.path.join(klasor, t, alt.name), say):
                    goreli = bicim.sade(tam[len(klasor):])
                    # Örnek Yapı klasörüne kopyalanmış müşteri çizimleri de 'gelen' sayılır
                    t2 = "gelen" if taraf == "ornek" and re.search(r"\\gelen", goreli) else taraf
                    soy, rev = soy_ve_rev(ad)
                    # İlgi dosya adında aranır (klasör adı 'ÖRNEK BİNA' her şeyi geçirmesin);
                    # ilgisizlik bütün yolda aranır (betonarme\… altındaki her şey elenir)
                    ilgili = int(bool(ILGILI.search(bicim.sade(ad))) and not ILGISIZ.search(goreli)) if t2 == "gelen" else 1
                    db.execute("INSERT OR REPLACE INTO dosya VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                               (tam, kod, t2, ad, boyut, mtime, int(bool(re.search(r"\\arsiv", goreli))), soy, rev, ilgili, simdi))
                    say[t2] += 1
        db.commit()
    db.close()
    return say


def ozet():
    db = baglan()
    q = lambda s: db.execute(s).fetchall()
    satirlar = q("""SELECT proje,
        SUM(taraf='ornek'), COUNT(DISTINCT CASE WHEN taraf='ornek' THEN soy END),
        SUM(taraf='gelen'), SUM(taraf='gelen' AND ilgili=1)
        FROM dosya GROUP BY proje ORDER BY proje""")
    cok = q("SELECT COUNT(*) FROM (SELECT 1 FROM dosya WHERE taraf='ornek' GROUP BY proje, soy HAVING COUNT(*) > 1)")[0][0]
    db.close()
    return satirlar, cok


DETAY_ADI = re.compile(r"detay|nokta|tip|aksesuar|sistem|kesit")


# Ölçülen hız (5 süreç, 16 GB bellek): toplamda ~17 MB DWG/dk. Büyük dosyalar işi boğar; sınır ayar.yaml'dadır.
AZAMI_MB = ayar.oku().get("toplu_azami_mb") or {"guncel": 6, "rev": 4, "gelen": 3}


def is_listesi(proje_basina=60, rev_basina=2, gelen_basina=15):
    """Toplu çıkarım işleri: [(yol, rol)], küçükten büyüğe — rol: guncel (soyun son üyesi) | rev (önceki revizyonlar) | gelen (aday).

    Proje başına sınır var: tek bir projedeki binlerce dosya (ör. üretim resimleri) işi boğmasın.
    Detay adlı soylar ve yeni dosyalar önceliklidir. Sıra boyuta göredir: iş kesilse de küçük dosyaların hepsi bitmiş olur.
    """
    db = baglan()
    satirlar = db.execute("SELECT yol, proje, taraf, ad, boyut, mtime, arsiv, soy, rev, ilgili FROM dosya").fetchall()
    db.close()
    boyutlar = {s[0]: s[4] for s in satirlar}
    projeler = {}
    for yol_, prj, taraf, ad, boyut, mtime, arsiv, soy, rev, ilgili in satirlar:
        if boyut < 2000:
            continue
        p = projeler.setdefault(prj, {"soy": {}, "gelen": []})
        if taraf == "ornek":
            p["soy"].setdefault(soy, []).append(((-arsiv, rev, mtime), yol_, ad))
        elif ilgili:
            p["gelen"].append((mtime, yol_))
    isler = []
    for prj, p in projeler.items():
        soylar = []
        for soy, uyeler in p["soy"].items():
            uyeler.sort(reverse=True)
            detay = bool(DETAY_ADI.search(bicim.sade(uyeler[0][2])))
            soylar.append(((detay, uyeler[0][0][2]), uyeler))
        soylar.sort(key=lambda x: x[0], reverse=True)
        for _, uyeler in soylar[:proje_basina]:
            isler.append((uyeler[0][1], "guncel"))
            isler.extend((u[1], "rev") for u in uyeler[1:1 + rev_basina])
        son_ornek = max((u[0][2] for _, uy in soylar for u in uy), default=None)
        # Gelen: yalnız projenin son Örnek Yapı çiziminden önce gelmiş olanlar (altlık olabilecekler), yeniden eskiye
        adaylar = sorted((g for g in p["gelen"] if son_ornek is None or g[0] <= son_ornek), reverse=True)
        isler.extend((g[1], "gelen") for g in adaylar[:gelen_basina])
    isler = [(y, r) for y, r in isler if boyutlar[y] <= AZAMI_MB[r] * 1e6]
    isler.sort(key=lambda x: boyutlar[x[0]])
    return isler


def guncel_surumler(proje=None):
    """Her Örnek Yapı soyunun en güncel üyesi: arşiv dışı öncelikli, sonra revizyon puanı, sonra tarih."""
    db = baglan()
    kosul, arg = ("WHERE taraf='ornek' AND proje=?", (proje,)) if proje else ("WHERE taraf='ornek'", ())
    soylar = {}
    for yol_, prj, soy, rev, arsiv, mtime in db.execute(f"SELECT yol, proje, soy, rev, arsiv, mtime FROM dosya {kosul}", arg):
        anahtar = (prj, soy)
        puan = (-arsiv, rev, mtime)
        if anahtar not in soylar or puan > soylar[anahtar][0]:
            soylar[anahtar] = (puan, yol_)
    db.close()
    return {k: v[1] for k, v in soylar.items()}
