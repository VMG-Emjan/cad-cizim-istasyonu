"""Şablon ve blok kütüphanesi (F8).

sablon_uret : katman / yazı stili / ölçü stili tanımlarından şablon çizimi (ORNEK.dwt) üretir. Tanımlar onaylı listeden
              (standartlar/onayli.yaml 'sablon' bölümü) ya da taslak olarak madencilik toplamından gelir.
blok_cikar  : bir çizimdeki pencereyi (ör. onaylanmış bir tip detay) ayrı DWG olarak kütüphaneye yazar.
Her ikisi de AutoCAD konsoluyla çalışma kökünde üretir; kaynak çizim salt okunur kopyadır.
"""
import json
import shutil

import yaml

from . import ayar, yol
from .acad import calistir as acad
from .acad import scr

# acadiso.lin içinde bulunan ve istemsiz yüklenebilen çizgi tipleri; listede olmayan tip Continuous yapılır
CIZGI_TIPLERI = {"HIDDEN", "HIDDEN2", "CENTER", "CENTER2", "DASHED", "DASHED2", "DASHDOT", "DASHDOT2", "DOT", "DOT2",
                 "PHANTOM", "PHANTOM2", "BATTING", "DIVIDE", "BORDER", "ZIGZAG"}


def u(metin):
    """LISP dizgisi için: ASCII dışı karakter \\U+XXXX, ters eğik ve tırnak kaçışlı."""
    return "".join(c if 32 <= ord(c) < 127 and c not in '\\"' else "\\\\U+%04X" % ord(c) for c in str(metin))


def sablon_betigi(tanim, hedef_dwg):
    s = [scr.BASLANGIC, f'(setvar "INSUNITS" {int(tanim.get("insunits", 4))})\n', '(setvar "MEASUREMENT" 1)\n']
    notlar = []
    tipler = sorted({(k.get("cizgi_tipi") or "Continuous").upper() for k in tanim.get("katmanlar", [])} - {"CONTINUOUS"})
    for t in tipler:
        if t in CIZGI_TIPLERI:
            s.append(f'(if (not (tblsearch "LTYPE" "{t}")) (command "_.-LINETYPE" "_L" "{t}" "acadiso.lin" ""))\n')
        else:
            notlar.append(f"Çizgi tipi '{t}' standart dosyada yok; Continuous kullanıldı.")
    for k in tanim.get("katmanlar", []):
        lt = (k.get("cizgi_tipi") or "Continuous")
        lt = lt if lt.upper() in CIZGI_TIPLERI else "Continuous"
        renk = k.get("renk") or 7
        s.append(f'(if (not (tblsearch "LAYER" "{u(k["ad"])}")) (entmake (list \'(0 . "LAYER") \'(100 . "AcDbSymbolTableRecord")\n'
                 f'\'(100 . "AcDbLayerTableRecord") (cons 2 "{u(k["ad"])}") \'(70 . 0) \'(62 . {int(renk)}) \'(6 . "{lt}"))))\n')
    for y in tanim.get("yazi_stilleri", []):
        font = y.get("font") or "arial.ttf"
        s.append(f'(if (not (tblsearch "STYLE" "{u(y["ad"])}")) (entmake (list \'(0 . "STYLE") \'(100 . "AcDbSymbolTableRecord")\n'
                 f'\'(100 . "AcDbTextStyleTableRecord") (cons 2 "{u(y["ad"])}") \'(70 . 0) \'(40 . 0.0) \'(41 . 1.0) \'(50 . 0.0)\n'
                 f'\'(71 . 0) \'(42 . 2.5) (cons 3 "{u(font)}") \'(4 . ""))))\n')
    for o in tanim.get("olcu_stilleri", []):
        for degisken, alan in (("DIMTXT", "dimtxt"), ("DIMASZ", "dimasz"), ("DIMSCALE", "dimscale"), ("DIMLFAC", "dimlfac")):
            v = o.get(alan)
            if v:
                s.append(f'(setvar "{degisken}" {float(v)})\n')
        ad = u(o["ad"])
        s.append(f'(if (tblsearch "DIMSTYLE" "{ad}") (command "_.-DIMSTYLE" "_S" "{ad}" "_Y") (command "_.-DIMSTYLE" "_S" "{ad}"))\n')
    s.append(f'(command "_.SAVEAS" "2018" "{acad.lisp_yol(hedef_dwg)}")\n')
    return "".join(s), notlar


def sablon_uret(tanim, hedef):
    """tanim: {insunits, katmanlar[{ad, renk, cizgi_tipi}], yazi_stilleri[{ad, font}], olcu_stilleri[{ad, dimtxt…}]}."""
    klasor = ayar.calisma_koku() / "_sablon"
    shutil.rmtree(klasor, ignore_errors=True)
    klasor.mkdir(parents=True)
    dwg = klasor / "sablon.dwg"
    betik, notlar = sablon_betigi(tanim, dwg)
    s = acad.calistir(betik, klasor, ad="sablon", beklenen=[dwg], sure_siniri=300)
    if not s.tamam:
        raise acad.AcadHatasi("Şablon üretilemedi: " + s.gunluk[-800:])
    hedef = yol.yazma_hedefi(hedef)
    hedef.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(dwg, hedef)  # .dwt, uzantısı farklı bir DWG'dir
    return hedef, notlar


def onayli_tanim():
    f = ayar.PROJE_KOKU / "standartlar" / "onayli.yaml"
    if not f.exists():
        return None
    return (yaml.safe_load(f.read_text(encoding="utf-8")) or {}).get("sablon")


def taslak_tanim(en_az_oran=0.1):
    """Henüz onay yokken: madencilik toplamında projelerin en az %10'unda görülen katman ve stiller."""
    f = ayar.PROJE_KOKU / "onbellek" / "yasak" / "_maden" / "toplam.json"
    T = json.loads(f.read_text(encoding="utf-8"))["T"]
    esik = max(3, T["n_proje"] * en_az_oran)
    mm = max(T["birim"], key=lambda x: x[1])[0] if T["birim"] else 4
    return {"insunits": mm or 4,
            "katmanlar": [{"ad": k["ad"], "renk": k["renk"], "cizgi_tipi": k["cizgi_tipi"]} for k in T["katman"]
                          if k["n_proje"] >= esik and k["ad"] not in ("0", "Defpoints") and not k["gelen_adi"]],
            "yazi_stilleri": [{"ad": s["ad"], "font": s["font"]} for s in T["yazi_stili"]
                              if s["n_proje"] >= esik and s["ad"] != "Standard" and "$" not in s["ad"]],
            "olcu_stilleri": [{"ad": s["ad"], "dimtxt": s["dimtxt"], "dimasz": s["dimasz"], "dimscale": s["dimscale"],
                               "dimlfac": s["dimlfac"][0][0] if s["dimlfac"] else 1.0} for s in T["olcu_stili"]
                              if s["n_proje"] >= esik and s["ad"] not in ("Standard", "ISO-25") and "$" not in s["ad"]]}


def blok_cikar(kaynak, pencere, ad):
    """Kaynak çizimin [x1, y1, x2, y2] penceresindeki nesneleri standartlar/bloklar/<ad>.dwg olarak yazar."""
    if not ad.isascii() or not ad.replace("-", "").replace("_", "").isalnum():
        raise ValueError("Blok adı yalnız ASCII harf, rakam, '-' ve '_' içerebilir.")
    isk = yol.kaynagi_al(kaynak)
    cikti = isk.klasor / "blok.dwg"
    cikti.unlink(missing_ok=True)
    x1, y1, x2, y2 = (float(v) for v in pencere)
    # Pencere seçimi yalnız görünen nesneleri alır: önce o bölgeye yakınlaştır
    betik = (scr.BASLANGIC + f'(command "_.ZOOM" "_W" \'({x1:.4f} {y1:.4f}) \'({x2:.4f} {y2:.4f}))\n'
             + f'(setq ss (ssget "_C" \'({x1:.4f} {y1:.4f}) \'({x2:.4f} {y2:.4f})))\n'
             + f'(if ss (command "_.-WBLOCK" "{acad.lisp_yol(cikti)}" "" \'({x1:.4f} {y1:.4f} 0.0) ss ""))\n')
    s = acad.calistir(betik, isk.klasor, girdi=isk.girdi, ad="blok", beklenen=[cikti])
    if not s.tamam:
        raise acad.AcadHatasi("Blok yazılamadı (pencerede nesne yok olabilir): " + s.gunluk[-600:])
    hedef = yol.yazma_hedefi(ayar.PROJE_KOKU / "standartlar" / "bloklar" / f"{ad}.dwg")
    hedef.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(cikti, hedef)
    return hedef


def pafta_uret(bloklar, ad, klasor=None, bosluk_oran=0.25):
    """Kütüphane bloklarını yan yana dizip başlıklarıyla yeni bir çizim üretir (projeye özel detay paftası).

    bloklar: [(blok adı, başlık)] — yalnız standartlar/bloklar içindeki adlar. Şablon varsa (standartlar/ORNEK.dwt) ondan başlar.
    Çıktı: cikti/cizim/<ad>.dwg (ya da verilen klasör). Var olan dosyanın üstüne yazmaz.
    """
    kutuphane = ayar.PROJE_KOKU / "standartlar" / "bloklar"
    eksik = [b for b, _ in bloklar if not (kutuphane / f"{b}.dwg").exists()]
    if eksik:
        raise ValueError(f"Kütüphanede olmayan blok: {', '.join(eksik)}")
    calisma = ayar.calisma_koku() / "_pafta"
    shutil.rmtree(calisma, ignore_errors=True)
    calisma.mkdir(parents=True)
    girdi = None
    sablon = ayar.PROJE_KOKU / "standartlar" / "ORNEK.dwt"
    if sablon.exists():
        girdi = calisma / "in.dwg"
        shutil.copyfile(sablon, girdi)
    s = [scr.BASLANGIC, "(setq x 0.0)\n"]
    for i, (b, baslik) in enumerate(bloklar):
        kopya = calisma / f"b{i}.dwg"
        shutil.copyfile(kutuphane / f"{b}.dwg", kopya)  # blok dosyası ASCII yoldan eklenir
        s.append(f'(command "_.-INSERT" "{acad.lisp_yol(kopya)}" (list x 0.0 0.0) 1 1 0)\n'
                 '(command "_.EXPLODE" (entlast))\n(command "_.ZOOM" "_E")\n'
                 '(setq emin (getvar "EXTMIN") emax (getvar "EXTMAX") yuk (max 2.5 (* 0.03 (- (cadr emax) (cadr emin)))))\n'
                 f'(entmake (list \'(0 . "TEXT") (list 10 x (- (cadr emin) (* 3.0 yuk)) 0.0) (cons 40 yuk) (cons 1 "{u(baslik)}")))\n'
                 f'(command "_.ZOOM" "_E")\n(setq emax (getvar "EXTMAX") x (+ (car emax) (* {bosluk_oran} (- (car emax) x))))\n')
    cikti = calisma / "pafta.dwg"
    s.append(f'(command "_.SAVEAS" "2018" "{acad.lisp_yol(cikti)}")\n')
    sonuc = acad.calistir("".join(s), calisma, girdi=girdi, ad="pafta", beklenen=[cikti], sure_siniri=300)
    if not sonuc.tamam:
        raise acad.AcadHatasi("Pafta üretilemedi: " + sonuc.gunluk[-800:])
    hedef = yol.yazma_hedefi((klasor or ayar.PROJE_KOKU / "cikti" / "cizim") / f"{ad}.dwg")
    if hedef.exists():
        raise FileExistsError(f"Var olan çizimin üstüne yazılmaz: {hedef.name}")
    hedef.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(cikti, hedef)
    return hedef