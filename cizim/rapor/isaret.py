"""Bulgu işaretleri: _AI-HATA katmanında bulut + etiket.

Aynı LISP iki yerde kullanılır:
  - yalnız işaret içeren DWG (asıl çizime xref overlay olarak takılır; asıl dosya değişmez)
  - kırpım görselleri (kopya salt okunur açılır, işaretler bellekte eklenir, plot alınır, kaydedilmez)
İşaret rengi gerçek renk (420) verilir: monochrome.ctb yalnız ACI renklerini siyaha çevirir.
"""
import math
import statistics

import pymupdf as fitz

from ..acad import calistir as acad
from ..acad import scr
from ..kural.genel import ana_kutu, birlesik_bb, tum_varliklar

KATMAN = "_AI-HATA"
KIRMIZI = 16711680  # 255,0,0
PLOT_AZAMI = 30


def yazi_boyu(veri):
    """İşaret etiketinin boyu: çizimdeki yazıların ortancası; yazı yoksa çizim alanına göre."""
    boylar = [m["yukseklik"] for m in veri["varliklar"]["metinler"] if m["yukseklik"] > 0]
    if boylar:
        return statistics.median(boylar) * 1.5
    kutu = ana_kutu(veri)
    return (math.hypot(kutu[2] - kutu[0], kutu[3] - kutu[1]) / 150) if kutu else 2.5


def bulut(bb, pay, yay):
    """Kutunun çevresinde saat yönü tersine, dışa bombeli yaylardan kapalı polyline köşeleri (x, y, bulge)."""
    x1, y1, x2, y2 = bb[0] - pay, bb[1] - pay, bb[2] + pay, bb[3] + pay
    koseler = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
    noktalar = []
    for i in range(4):
        a, b = koseler[i], koseler[(i + 1) % 4]
        n = min(14, max(2, round(math.hypot(b[0] - a[0], b[1] - a[1]) / yay)))  # büyük kutuda yay sayısı sınırlı
        for j in range(n):
            t = j / n
            noktalar.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, 0.45))
    return noktalar


def lisp(bulgular, yuk):
    """Konumu olan her bulgu için bulut + etiket üreten LISP metni."""
    s = ['(regapp "ORNEK_AI")\n',
         f'(command "_.-LAYER" "_M" "{KATMAN}" "_C" "_T" "255,0,0" "" "")\n']
    for b in bulgular:
        if not b.get("bb"):
            continue
        kose = bulut(b["bb"], yuk * 1.2, yuk * 2.5)
        xd = f'(list -3 (list "ORNEK_AI" (cons 1000 "{b["id"]}")))'
        kimlik = f"'(8 . \"{KATMAN}\") '(420 . {KIRMIZI})"
        # Köşe başına bir satır: betik okuyucusu çok uzun satırı böler ve parantez dengesi bozulur
        v = "\n".join(f"'(10 {x:.4f} {y:.4f}) '(42 . {bl})" for x, y, bl in kose)
        s.append(f"(entmake (list '(0 . \"LWPOLYLINE\") '(100 . \"AcDbEntity\") {kimlik} '(100 . \"AcDbPolyline\")\n"
                 f"'(90 . {len(kose)}) '(70 . 1) '(43 . {yuk * 0.12:.4f})\n{v}\n{xd}))\n")
        tx, ty = b["bb"][0] - yuk * 1.2, b["bb"][3] + yuk * 2.2
        s.append(f"(entmake (list '(0 . \"MTEXT\") '(100 . \"AcDbEntity\") {kimlik} '(100 . \"AcDbMText\")\n"
                 f"'(10 {tx:.4f} {ty:.4f} 0.0) '(40 . {yuk:.4f}) '(71 . 7) '(1 . \"{b['id']}\") {xd}))\n")
    return "".join(s)


def isaret_dwg(bulgular, veri, klasor, yuk):
    """Yalnız işaretleri içeren DWG'yi çalışma klasöründe üretir; yolunu döndürür (işaret yoksa None)."""
    if not any(b.get("bb") for b in bulgular):
        return None
    hedef = klasor / "isaret.dwg"
    hedef.unlink(missing_ok=True)
    betik = (scr.BASLANGIC + f'(setvar "INSUNITS" {int(veri["baslik"]["insunits"])})\n' + lisp(bulgular, yuk)
             + '(command "_.ZOOM" "_E")\n' + f'(command "_.SAVEAS" "2018" "{acad.lisp_yol(hedef)}")\n')
    s = acad.calistir(betik, klasor, ad="isaret", beklenen=[hedef], sure_siniri=300)
    if not s.tamam:
        raise acad.AcadHatasi("İşaret çizimi üretilemedi: " + s.gunluk[-800:])
    return hedef


def genel_kutu(veri):
    """Uzak (aykırı) varlıklar dışında kalan çizim alanı."""
    kutu = ana_kutu(veri)
    if not kutu:
        return None
    kosegen = math.hypot(kutu[2] - kutu[0], kutu[3] - kutu[1]) or 1.0
    ic = []
    for _, v in tum_varliklar(veri):
        b = v.get("bb")
        if b and all(kutu[0] - kosegen <= c <= kutu[2] + kosegen for c in (b[0], b[2])) \
                and all(kutu[1] - kosegen <= c <= kutu[3] + kosegen for c in (b[1], b[3])):
            ic.append(b)
    return birlesik_bb(ic)


def kirpimlar(isk, bulgular, veri, hedef_klasor, yuk, genel=True):
    """Her konumlu bulgu için işaretli kırpım PNG'si + genel görünüm. Döndürür: {bulgu id | 'genel': dosya adı}."""
    konumlu = [b for b in bulgular if b.get("bb")][:PLOT_AZAMI]
    pencereler, adlar = [], {}
    gk = genel_kutu(veri) if genel else None
    if gk:
        pay = max(gk[2] - gk[0], gk[3] - gk[1]) * 0.03 + yuk * 3
        pencereler.append((isk.klasor / "genel.pdf", gk[0] - pay, gk[1] - pay, gk[2] + pay, gk[3] + pay))
        adlar["genel"] = "genel"
    for b in konumlu:
        bb = b["bb"]
        pay = max(math.hypot(bb[2] - bb[0], bb[3] - bb[1]) * 0.75, yuk * 25)
        pencereler.append((isk.klasor / f"{b['id']}.pdf", bb[0] - pay, bb[1] - pay, bb[2] + pay, bb[3] + pay))
        adlar[b["id"]] = b["id"]
    if not pencereler:
        return {}
    for p in pencereler:
        p[0].unlink(missing_ok=True)
    ekleme = veri["kaynak"].get("acilis") == "ekleme"  # doğrudan açılamayan dosya boş çizime eklenir
    betik = (scr.BASLANGIC + (scr.ekleme_satiri(isk.girdi) if ekleme else "") + lisp(konumlu, yuk)
             + scr.plot_betigi(pencereler))
    s = acad.calistir(betik, isk.klasor, girdi=None if ekleme else isk.girdi, ad="kirpim",
                      sure_siniri=acad.zaman_asimi_sn(isk.girdi) + 8 * len(pencereler))
    hedef_klasor.mkdir(parents=True, exist_ok=True)
    sonuc = {}
    for kimlik, ad in adlar.items():
        pdf = isk.klasor / f"{ad}.pdf"
        if not pdf.exists() or pdf.stat().st_size == 0:
            continue
        with fitz.open(pdf) as belge:
            sayfa = belge[0]
            uzun_kenar = 2400 if kimlik == "genel" else 1400
            oran = uzun_kenar / max(sayfa.rect.width, sayfa.rect.height)
            sayfa.get_pixmap(matrix=fitz.Matrix(oran, oran), alpha=False).save(hedef_klasor / f"{ad}.png")
        pdf.unlink()
        sonuc[kimlik] = f"{ad}.png"
    if not sonuc:
        raise acad.AcadHatasi("Kırpım plotu alınamadı: " + s.gunluk[-800:])
    return sonuc
