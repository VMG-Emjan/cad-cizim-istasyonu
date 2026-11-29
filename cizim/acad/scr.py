"""Betik üreticileri. Betikler yalnız ASCII; komutlar dil bağımsız (_. önekli)."""
from .calistir import lisp_yol

BASLANGIC = """(setvar "FILEDIA" 0)
(setvar "CMDDIA" 0)
(setvar "CMDECHO" 0)
(setvar "OSMODE" 0)
(setvar "PROXYNOTICE" 0)
(setvar "XREFNOTIFY" 0)
(setvar "BACKGROUNDPLOT" 0)
"""

KAGIT = {
    "A3": "ISO full bleed A3 (420.00 x 297.00 MM)",
    "A1": "ISO full bleed A1 (841.00 x 594.00 MM)",
    "A0": "ISO full bleed A0 (841.00 x 1189.00 MM)",
}


def ekleme_satiri(girdi):
    """Doğrudan açılamayan (onarım isteyen) DWG'yi boş çizime patlatılmış blok olarak ekler.

    Konsolda RECOVER yoktur; -INSERT ise bozuk dosyayı okuyabiliyor. Handle'lar asılla eşleşmez.
    """
    return f'(command "_.-INSERT" "*{lisp_yol(girdi)}" \'(0 0 0) 1 0)\n'


def dxf_betigi(dxf, surum="2018", eklenecek=None):
    return (BASLANGIC + (ekleme_satiri(eklenecek) if eklenecek else "")
            + f'(command "_.DXFOUT" "{lisp_yol(dxf)}" "_V" "{surum}" "16")\n')


def plot_betigi(pencereler, kagit="A3"):
    """pencereler: [(pdf_yolu, x1, y1, x2, y2)] — model alanından pencere plotu, sığdırılmış ölçek."""
    satirlar = [BASLANGIC, '(setvar "TILEMODE" 1)\n']
    for pdf, x1, y1, x2, y2 in pencereler:
        yon = "_L" if abs(x2 - x1) >= abs(y2 - y1) else "_P"
        satirlar.append(
            f'(command "_.-PLOT" "_Y" "Model" "DWG To PDF.pc3" "{KAGIT[kagit]}" "_M" "{yon}" "_N" "_W" '
            f'"{x1:.6f},{y1:.6f}" "{x2:.6f},{y2:.6f}" "_F" "_C" "_Y" "monochrome.ctb" "_Y" "_A" '
            f'"{lisp_yol(pdf)}" "_N" "_Y")\n')
    return "".join(satirlar)
