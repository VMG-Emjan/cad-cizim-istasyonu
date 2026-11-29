"""Tohumlanmış hata çizimi üretir: her hatanın handle'ı ve beklenen bulgusu bellidir.

Çalıştır: python -X utf8 -m testler.fixture_uret
Çıktı: testler/fixture/tohum.dwg + tohum_handle.json (ad -> handle)
"""
import json
import shutil
import sys

from cizim import ayar, yol
from cizim.acad import calistir as acad


def u(metin):
    """Türkçe karakterleri betikte ASCII kalacak şekilde \\U+XXXX yazar (LISP dizgisi için çift ters eğik)."""
    return "".join(c if ord(c) < 128 else "\\\\U+%04X" % ord(c) for c in metin)


def betik(klasor):
    k = acad.lisp_yol(klasor)
    return f"""(setvar "FILEDIA" 0)
(setvar "CMDECHO" 0)
(setvar "OSMODE" 0)
(setvar "INSUNITS" 4)
(setq hf (open "{k}/tohum_handle.txt" "w"))
(defun kayit (ad) (write-line (strcat ad "=" (cdr (assoc 5 (entget (entlast))))) hf))
(defun katman (ad renk) (command "_.-LAYER" "_M" ad "_C" renk "" ""))
(defun cizgi (kat p q) (entmake (list '(0 . "LINE") (cons 8 kat) (cons 10 p) (cons 11 q))))
(katman "ORN-AKSESUAR" "1")
(katman "ORN-YAZI" "7")
(katman "Layer1" "3")
(katman "ORN-OLCU" "2")
(setvar "DIMTXT" 3.0) (setvar "DIMASZ" 3.0) (setvar "DIMEXO" 1.0) (setvar "DIMEXE" 1.5) (setvar "DIMDEC" 0)
(setq ds0 (getvar "DIMSTYLE"))
(cizgi "ORN-AKSESUAR" '(0.0 0.0 0.0) '(100.0 0.0 0.0)) (kayit "temiz_cizgi")
(command "_.DIMLINEAR" '(0.0 0.0) '(100.0 0.0) '(50.0 20.0)) (kayit "temiz_olcu")
(cizgi "ORN-AKSESUAR" '(0.0 -50.0 0.0) '(100.0 -50.0 0.0))
(command "_.DIMLINEAR" '(0.0 -50.0) '(100.0 -50.0) "_T" "150" '(50.0 -30.0)) (kayit "olcu_sayisal_override")
(cizgi "ORN-AKSESUAR" '(0.0 -100.0 0.0) '(100.0 -100.0 0.0))
(command "_.DIMLINEAR" '(0.0 -100.0) '(100.0 -100.0) "_T" "<> mm" '(50.0 -80.0)) (kayit "olcu_ek_override")
(cizgi "ORN-AKSESUAR" '(0.0 -150.0 0.0) '(100.0 -150.0 0.0))
(command "_.DIMLINEAR" '(0.0 -150.0) '(100.0 -150.0) '(50.0 -130.0))
(command "_.EXPLODE" (entlast)) (kayit "patlamis_olcu_parcasi")
(setvar "DIMLFAC" 0.2)
(command "_.-DIMSTYLE" "_S" "ORN-D5")
(cizgi "ORN-AKSESUAR" '(0.0 -200.0 0.0) '(500.0 -200.0 0.0))
(command "_.DIMLINEAR" '(0.0 -200.0) '(500.0 -200.0) '(250.0 -180.0)) (kayit "olcu_dimlfac")
(command "_.-DIMSTYLE" "_R" ds0)
(cizgi "0" '(150.0 0.0 0.0) '(150.0 40.0 0.0)) (kayit "sifir_katman")
(cizgi "Layer1" '(160.0 0.0 0.0) '(160.0 40.0 0.0)) (kayit "standart_disi_katman")
(cizgi "ORN-AKSESUAR" '(170.0 0.0 0.0) '(170.0 40.0 0.0)) (kayit "kopya_1")
(cizgi "ORN-AKSESUAR" '(170.0 0.0 0.0) '(170.0 40.0 0.0)) (kayit "kopya_2")
(entmake (list '(0 . "LWPOLYLINE") '(100 . "AcDbEntity") '(8 . "ORN-AKSESUAR") '(100 . "AcDbPolyline")
  '(90 . 5) '(70 . 0) '(10 200.0 0.0) '(10 260.0 0.0) '(10 260.0 40.0) '(10 200.0 40.0) '(10 200.0 0.05)))
(kayit "kapanmamis_polyline")
(entmake (list '(0 . "LWPOLYLINE") '(100 . "AcDbEntity") '(8 . "ORN-AKSESUAR") '(100 . "AcDbPolyline")
  '(90 . 4) '(70 . 1) '(10 280.0 0.0) '(10 340.0 0.0) '(10 340.0 40.0) '(10 280.0 40.0)))
(kayit "kapali_polyline")
(cizgi "ORN-AKSESUAR" '(10000000.0 10000000.0 0.0) '(10000100.0 10000000.0 0.0)) (kayit "uzak_geometri")
(entmake (list '(0 . "TEXT") '(8 . "ORN-YAZI") '(10 0.0 60.0 0.0) '(40 . 5.0)
  (cons 1 "{u('MAHYA DETAYI ÖLÇEK 1/5 ğüşıöç ĞÜŞİÖÇ')}")))
(kayit "baslik")
(entmake (list '(0 . "MTEXT") '(100 . "AcDbEntity") '(8 . "ORN-YAZI") '(100 . "AcDbMText")
  '(10 120.0 -40.0 0.0) '(40 . 3.0) '(41 . 80.0) '(71 . 1) (cons 1 "{u('0.50 mm GALVANİZ SAC')}")))
(kayit "malzeme_notu")
(close hf)
(command "_.ZOOM" "_E")
(command "_.SAVEAS" "2018" "{k}/tohum.dwg")
"""


def main():
    klasor = ayar.calisma_koku() / "_fixture"
    if klasor.exists():
        shutil.rmtree(klasor)
    klasor.mkdir(parents=True)
    s = acad.calistir(betik(klasor), klasor, ad="uret", beklenen=[klasor / "tohum.dwg"], sure_siniri=180)
    print("tamam" if s.tamam else "HATA", s.sure, "sn; eksik:", s.eksik)
    if not s.tamam:
        print(s.gunluk[-3000:])
        return 1
    hedef = yol.yazma_hedefi(ayar.PROJE_KOKU / "testler" / "fixture")
    hedef.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(klasor / "tohum.dwg", hedef / "tohum.dwg")
    handle = dict(satir.split("=", 1) for satir in (klasor / "tohum_handle.txt").read_text().split())
    (hedef / "tohum_handle.json").write_text(json.dumps(handle, indent=1), encoding="utf-8")
    print(handle)
    return 0


if __name__ == "__main__":
    sys.exit(main())
