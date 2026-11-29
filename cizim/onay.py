"""Onay Listesi (F6–F7): madencilik sonucunu çizimcinin karar vereceği Excel'e yazar; doldurulmuş Excel'i kurala çevirir.

Her karar satırının son sütununda makinenin okuduğu '_anahtar' vardır (satırın hangi kurala dönüşeceği).
Çizimci yalnız 'Karar', 'Onaylanan değer' ve 'Çizimci notu' sütunlarını doldurur. Onaylanmayan hiçbir satır kural olmaz.
"""
import json
import re
import time

import yaml
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from . import ayar, yol
from .kural.katalog import bilgi

KOYU = PatternFill("solid", fgColor="37474F")
KARAR_DOLGU = PatternFill("solid", fgColor="FFF8E1")
ORTAK = ["Proje", "Toplam", "Son 2 yıl"]
SON = ["Karar", "Onaylanan değer", "Çizimci notu", "Örnek 1", "Örnek 2", "Örnek 3", "_anahtar"]
EN_AZ = 2  # Excel'e giren satırlar için en az proje sayısı
SIK = 5    # katman ve yazı stili sayfaları için: liste çizimcinin okuyabileceği boyda kalsın


def _sayfa(wb, ad, aciklama, basliklar, satirlar, kararlar, genislik=None):
    """Karar sayfası: 1. satır açıklama, 2. satır başlık; 'Karar' sütunu açılır listeli."""
    ws = wb.create_sheet(ad)
    ws.append([aciklama])
    ws["A1"].font = Font(italic=True)
    ws["A1"].alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[1].height = 48
    ws.append(basliklar)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=min(len(basliklar), 8))
    for h in ws[2]:
        h.font = Font(bold=True, color="FFFFFF")
        h.fill = KOYU
        h.alignment = Alignment(wrap_text=True, vertical="center")
    for s in satirlar:
        ws.append([json.dumps(x, ensure_ascii=False) if isinstance(x, (dict, list, tuple)) else x for x in s])
    if "Karar" in basliklar and satirlar:
        kol = get_column_letter(basliklar.index("Karar") + 1)
        dv = DataValidation(type="list", formula1='"' + ",".join(kararlar) + '"', allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(f"{kol}3:{kol}{ws.max_row}")
        for i in range(3, ws.max_row + 1):
            for b in ("Karar", "Onaylanan değer", "Çizimci notu"):
                ws.cell(i, basliklar.index(b) + 1).fill = KARAR_DOLGU
    for i, b in enumerate(basliklar, 1):
        en = (genislik or {}).get(b) or {"Öneri": 62, "Karar": 18, "Onaylanan değer": 18, "Çizimci notu": 30, "_anahtar": 4,
                                        "Örnek 1": 26, "Örnek 2": 26, "Örnek 3": 26, "No": 8}.get(b, 13)
        ws.column_dimensions[get_column_letter(i)].width = en
    for satir in ws.iter_rows(min_row=3):
        for h in satir:
            h.alignment = Alignment(vertical="top", wrap_text=True)
    ws.freeze_panes = "C3"
    if satirlar:
        ws.auto_filter.ref = f"A2:{get_column_letter(len(basliklar))}{ws.max_row}"
    return ws


def _ornek(ornekler):
    """Örnek hücreleri: 'proje | dosya adı | handle' (çizimci dosyayı açıp handle ile bulur)."""
    h = [f"{p} | {str(y).split(chr(92))[-1]} | {el}" for p, y, el in (ornekler or [])][:3]
    return h + [""] * (3 - len(h))


def _deger(d):
    return " / ".join(f"{x:g}" for x in d)


def yaz(T, R, G, hedef=None):
    N = T["n_proje"]
    wb = Workbook()
    oz = wb.active
    oz.title = "Özet"
    for s in [
        ["Örnek Yapı çizim standartları — Onay Listesi", time.strftime("%Y-%m-%d")],
        [],
        ["Kaynak", f"{T['n_dosya']} Örnek Yapı çizimi, {N} proje (her revizyon soyundan yalnız güncel dosya)"],
        ["Yıllara göre proje", ", ".join(f"{y}: {c}" for y, c in sorted((y, c) for y, c in T["yillar"].items() if y))],
        ["Müşteri çizimi süzülen proje", f"{T['n_suzulen_proje']} (bu projelerde müşteriden miras varlıklar sayıma girmedi)"],
        ["Revizyon karşılaştırması", f"{R['cift']} ardışık revizyon çifti; {R['karsilastirilan']} tanesi nesne nesne karşılaştırılabildi"],
        [],
        ["Nasıl okunur", "Her satır geçmiş çizimlerde tekrar eden bir alışkanlıktır; 'Proje' o alışkanlığın görüldüğü proje sayısıdır "
                         "(bir projede kaç kez geçtiği sayılmaz). Bu bir tespit listesidir, doğru olduğu anlamına gelmez."],
        ["Ne yapılır", "Sarı sütunları doldurun: Karar, gerekirse Onaylanan değer ve not. Boş bırakılan satır kural olmaz."],
        ["Sonra", "Dosyayı kaydedin; 'python -X utf8 -m cizim onay \"<bu dosya>\"' onaylı satırları standartlar/onayli.yaml'a yazar."],
        ["Eşikler", f"Katman ve yazı stili: en az {SIK} proje; yazı boyu: en az {2 * SIK}; not ve sabit ölçü: en az 3; diğerleri: en az {EN_AZ}. "
                     "Daha seyrek görülenler listede yok."],
        ["Sınırlar", "Detay ayırma ve detay tipi otomatik tahmindir. 'Sabit Ölçüler' sayfasındaki değerin neyi ölçtüğünü çizimci "
                     "yazmalıdır; 'yakın not' yalnız ipucudur."],
    ]:
        oz.append(s)
    oz["A1"].font = Font(bold=True, size=14)
    oz.column_dimensions["A"].width = 30
    oz.column_dimensions["B"].width = 120
    for satir in oz.iter_rows(min_row=3):
        satir[1].alignment = Alignment(wrap_text=True, vertical="top")

    # Sorular: genel kuralların sahadaki yaygınlığı -> kural açık mı, hangi şiddette
    sorular = []
    for i, k in enumerate(T["kural"], 1):
        ad, neden, _ = bilgi(k["kural"])
        sorular.append([f"S-{i:03d}", f"{ad} ({k['kural']}): {k['n_proje']}/{N} projede, {k['dosya']} dosyada görülüyor; "
                        f"dosya başına ortanca {k['ortanca']:g}. Bu bir hata olarak mı işaretlensin?", neden,
                        k["n_proje"], N, "", "", "", "", "", "", "", {"t": "kural", "id": k["kural"]}])
    if T["sifir_katman_ortanca_oran"] is not None:
        sorular.append(["S-900", f"Örnek Yapı çizimlerinde nesnelerin ortanca %{T['sifir_katman_ortanca_oran'] * 100:.0f}'i '0' katmanında. "
                        "'0' katmanına çizmek kabul edilen bir alışkanlık mı?", "0 katmanı için karar S satırındaki KAT-001 ile aynıdır.",
                        "", N, "", "", "", "", "", "", "", {"t": "bilgi"}])
    sorular.append(["S-901", "Çizim birimi (INSUNITS -> proje sayısı): " + ", ".join(f"{b}: {n}" for b, n in T["birim"])
                    + ". Standart birim hangisi olsun? (4 = mm, 5 = cm, 6 = m, 0 = tanımsız)", "", "", N, "", "", "", "", "", "", "",
                    {"t": "birim"}])
    _sayfa(wb, "Sorular", "Genel denetimlerin geçmiş çizimlerdeki yaygınlığı. Karar: bu durum raporda nasıl görünsün?",
           ["No", "Öneri", "Neden önemli"] + ORTAK + SON, sorular, ["Hata", "Uyarı", "Bilgi", "Kapat"],
           {"Neden önemli": 44})

    kat = [[f"K-{i:03d}", f"'{k['ad']}' katmanı standart katman listesine girsin.", k["ad"], k["renk"], k["cizgi_tipi"],
            k["varlik"], ", ".join(f"{g} {n}" for g, n in sorted(k["tip"].items(), key=lambda x: -x[1])[:3]),
            "evet" if k["gelen_adi"] else "", k["n_proje"], N, k["son2yil"], "", "", "", "", "", "",
            {"t": "katman", "ad": k["ad"]}]
           for i, k in enumerate((k for k in T["katman"] if k["n_proje"] >= SIK), 1)]
    _sayfa(wb, "Katmanlar", "Projeler arasında tekrar eden katman adları. 'Müşteri adı' = aynı ad o projenin gelen çizimlerinde de var "
           "(bizim katmanımız olmayabilir). Onaylananlar izinli katman listesi olur; listede olmayan katman uyarı verir.",
           ["No", "Öneri", "Katman", "Renk", "Çizgi tipi", "Varlık", "İçerik", "Müşteri adı"] + ORTAK + SON, kat,
           ["Onay", "Ret", "Değiştir"], {"Katman": 28, "İçerik": 30})

    yz = [[f"Y-{i:03d}", f"'{s['ad']}' yazı stili (font {s['font'] or '-'}) standart olsun.", s["ad"], s["font"],
           ", ".join(f"{b:g}" for b, _ in s["boylar"][:4]), s["n_proje"], N, s["son2yil"], "", "", "", "", "", "",
           {"t": "yazi_stili", "ad": s["ad"]}]
          for i, s in enumerate((s for s in T["yazi_stili"] if s["n_proje"] >= SIK), 1)]
    yz += [[f"YB-{i:03d}", f"Yazı boyu {s['boy']:g} standart boylardan biri olsun.", "", "", f"{s['boy']:g}", s["n_proje"], N,
            s["son2yil"], "", "", "", "", "", "", {"t": "yazi_boyu", "boy": s["boy"]}]
           for i, s in enumerate((s for s in T["yazi_boyu"] if s["n_proje"] >= 2 * SIK), 1)]
    _sayfa(wb, "Yazı", "Yazı stilleri ve yazı boyları (model alanındaki çizim birimiyle; ölçeğe göre değişir).",
           ["No", "Öneri", "Stil", "Font", "Boy(lar)"] + ORTAK + SON, yz, ["Onay", "Ret", "Değiştir"], {"Stil": 22, "Font": 18, "Boy(lar)": 18})

    ol = [[f"O-{i:03d}", f"'{s['ad']}' ölçü stili standart olsun.", s["ad"], ", ".join(f"{f:g}" for f, _ in s["dimlfac"][:3]),
           s["dimscale"], s["dimtxt"], s["dimasz"], s["n_proje"], N, s["son2yil"], "", "", "", "", "", "",
           {"t": "olcu_stili", "ad": s["ad"]}]
          for i, s in enumerate((s for s in T["olcu_stili"] if s["n_proje"] >= 3), 1)]
    _sayfa(wb, "Ölçü Stilleri", "Kullanılan ölçü stilleri. DIMLFAC = ölçü çarpanı (ör. 1/5 büyütülmüş detayda 0.2).",
           ["No", "Öneri", "Stil", "DIMLFAC", "DIMSCALE", "Yazı boyu", "Ok boyu"] + ORTAK + SON, ol, ["Onay", "Ret", "Değiştir"],
           {"Stil": 24})

    def not_satiri(i, s, onek):
        en = s["degerler"][0] if s["degerler"] else None
        diger = "; ".join(f"{_deger(d)} ({c} proje)" for d, c in s["degerler"][1:4])
        return [f"{onek}-{i:03d}", (f"\"{s['ornek_metin']}\" notunda değer {_deger(en[0])} olsun." if en
                                     else f"\"{s['ornek_metin']}\" standart not olsun."),
                s["sablon"], _deger(en[0]) if en else "", en[1] if en else "", diger, s["n_proje"], N, s["son2yil"],
                "", "", "", *_ornek(s["ornek"]), {"t": "not", "sablon": s["sablon"], "deger": en[0] if en else None}]

    sayili = _sayili(T)
    _sayfa(wb, "Notlar", "Çizimlerde tekrar eden, içinde sayı geçen notlar (# = sayının yeri). 'En sık değer' kaç projede o değerle "
           "yazıldığını gösterir. Onaylanan değer dışında bir değer yazılırsa uyarı verilir. Projeye göre değişen notları "
           "'Projeye göre' işaretleyin.",
           ["No", "Öneri", "Not şablonu", "En sık değer", "O değerle proje", "Diğer değerler"] + ORTAK + SON,
           [not_satiri(i, s, "N") for i, s in enumerate(sayili, 1)], ["Onay", "Ret", "Değiştir", "Projeye göre"],
           {"Not şablonu": 44, "Diğer değerler": 34})
    sayisiz = [s for s in T["not"] if "#" not in s["sablon"] and s["n_proje"] >= max(EN_AZ, 4)]
    _sayfa(wb, "Standart Notlar", "Sayı içermeyen, projeler arasında aynen tekrar eden notlar (not kütüphanesi adayı).",
           ["No", "Öneri", "Not şablonu", "En sık değer", "O değerle proje", "Diğer değerler"] + ORTAK + SON,
           [not_satiri(i, s, "SN") for i, s in enumerate(sayisiz, 1)], ["Onay", "Ret", "Değiştir"], {"Not şablonu": 44})

    sb = [[f"SO-{i:03d}", f"{s['tip']} detayında {s['yon']} {s['deger']:g} ölçüsü sabit olsun.", s["tip"], s["yon"], s["deger"],
           f"%{s['oran'] * 100:.0f}", "; ".join(f"{n} ({c})" for n, c in s["yakin_not"]), "", s["n_proje"], s["tip_proje"], s["son2yil"],
           "", "", "", *_ornek(s["ornek"]),
           {"t": "sabit_olcu", "tip": s["tip"], "yon": s["yon"], "deger": s["deger"],
            "yakin_not": s["yakin_not"][0][0] if s["yakin_not"] else None}]
          for i, s in enumerate(_sabit(T), 1)]
    _sayfa(wb, "Sabit Ölçüler", "Aynı detay tipinde projeler arasında tekrar eden ölçü değerleri. 'Toplam' = o detay tipinin görüldüğü "
           "proje sayısı. Değerin NEYİ ölçtüğünü 'Bu ölçü nedir' sütununa yazın; yalnız anlamı yazılan ve onaylanan satır kural olur.",
           ["No", "Öneri", "Detay tipi", "Yön", "Değer", "Oran", "Yakın not (ipucu)", "Bu ölçü nedir"] + ORTAK + SON, sb,
           ["Onay", "Ret", "Değiştir", "Projeye göre"], {"Yakın not (ipucu)": 40, "Bu ölçü nedir": 30})

    dt = [[f"DT-{i:03d}", f"'{s['tip']}' detay tipi: {s['detay']} detay.", s["tip"], "", s["n_proje"], N, s["son2yil"],
           "", "", "", "", "", "", {"t": "detay_tipi", "tip": s["tip"]}] for i, s in enumerate(T["detay_tipi"], 1)]
    dt += [[f"DB-{i:03d}", f"\"{s['ornek']}\" başlığı '{s['tip'] or 'tipsiz'}' tipine giriyor.", s["tip"] or "", s["sablon"],
            s["n_proje"], N, s["son2yil"], "", "", "", "", "", "", {"t": "baslik", "sablon": s["sablon"], "tip": s["tip"]}]
           for i, s in enumerate((s for s in T["baslik"] if s["n_proje"] >= EN_AZ), 1)]
    _sayfa(wb, "Detay Tipleri", "Otomatik bulunan detay başlıkları ve atandıkları tip. Tip yanlışsa 'Değiştir' seçip doğru tipi yazın; "
           "tipsiz kalan sık başlıklar için yeni tip adı yazabilirsiniz.",
           ["No", "Öneri", "Tip", "Başlık şablonu"] + ORTAK + SON, dt, ["Onay", "Ret", "Değiştir"], {"Başlık şablonu": 44})

    dz = [[f"DK-{i:03d}", f"Müşteri çiziminde \"{s['sablon']}\" notundaki değer Örnek Yapı çiziminde farklı yazılmış.", s["sablon"],
           "; ".join(f"{_deger(e)} → {_deger(y)} ({n})" for e, y, n in s["gecisler"]), s["n_proje"], G["n_proje"], "",
           "", "", "", "", "", "", {"t": "bilgi"}]
          for i, s in enumerate((s for s in G["not"] if s["n_proje"] >= EN_AZ), 1)]
    _sayfa(wb, "Düzeltme Kalıpları", f"Gelen (müşteri) çizimi ile Örnek Yapı çiziminin karşılaştırması: {G['n_proje']} projede gelen çizim okundu; "
           f"Örnek Yapı dosyalarındaki nesnelerin ortanca %{(G['miras_ortanca'] or 0) * 100:.0f}'i müşteri çiziminden miras. Aşağıda aynı notun "
           "Örnek Yapı tarafında farklı değerle yazıldığı durumlar var: bunlar bizim standart düzeltmemiz mi?",
           ["No", "Öneri", "Not şablonu", "Gelen → Örnek Yapı (adet)"] + ORTAK + SON, dz, ["Standart düzeltme", "Projeye özel", "Rastlantı"],
           {"Not şablonu": 44, "Gelen → Örnek Yapı (adet)": 40})

    sh = [[f"SH-{i:03d}", f"{bilgi(k['kural'])[0]} ({k['kural']}): {k['n_proje']} projede sonraki revizyonda azalmış "
           f"({k['azalan_cift']} revizyon geçişi, {k['azalan']} bulgu). Arttığı geçiş: {k['artan_cift']}.", "kural", "",
           k["n_proje"], "", "", "", "", "", "", "", "", {"t": "bilgi"}] for i, k in enumerate(R["kural"], 1)]
    sh += [[f"SV-{i:03d}", f"Ölçü yazısı durumu '{o['eski']}' → '{o['yeni']}' ({o['adet']} ölçü).", "ölçü yazısı", "",
            o["n_proje"], "", "", "", "", "", "", "", "", {"t": "bilgi"}] for i, o in enumerate(R["override"], 1)]
    sh += [[f"SN-{i:03d}", f"\"{s['sablon']}\" notunun değeri revizyonda değişmiş.", "not",
            "; ".join(f"{_deger(e)} → {_deger(y)} ({n})" for e, y, n in s["gecisler"]), s["n_proje"], "", "", "", "", "", "", "", "",
            {"t": "bilgi"}] for i, s in enumerate((s for s in R["not"] if s["n_proje"] >= EN_AZ), 1)]
    sh += [[f"SK-{i:03d}", f"Nesneler '{s['eski']}' katmanından '{s['yeni']}' katmanına taşınmış ({s['adet']} nesne).", "katman", "",
            s["n_proje"], "", "", "", "", "", "", "", "", {"t": "bilgi"}]
           for i, s in enumerate((s for s in R["katman_tasima"] if s["n_proje"] >= EN_AZ), 1)]
    _sayfa(wb, "Sık Hatalar", f"Aynı çizimin ardışık revizyonları arasındaki fark ({R['cift']} geçiş). Bir revizyonda olup sonrakinde "
           "düzeltilen şeyler sık yapılan hatalara işaret eder. Karar: bu gerçekten hata mıydı?",
           ["No", "Öneri", "Tür", "Eski → yeni (adet)"] + ORTAK + SON, sh, ["Hata", "Bilinçli değişiklik", "Rastlantı"],
           {"Eski → yeni (adet)": 40})

    hedef = hedef or ayar.PROJE_KOKU / "cikti" / "yasak" / "onay" / f"Onay Listesi {time.strftime('%Y-%m-%d')}.xlsx"
    hedef = yol.yazma_hedefi(hedef)
    hedef.parent.mkdir(parents=True, exist_ok=True)
    # Görseli üretilmiş satırların numarası görsele bağlanır (gorsel/<No>.png; bkz. gorseller)
    for ws in wb.worksheets[1:]:
        for i in range(3, ws.max_row + 1):
            no = ws.cell(i, 1).value
            if no and (hedef.parent / "gorsel" / f"{no}.png").exists():
                ws.cell(i, 1).hyperlink = f"gorsel/{no}.png"
                ws.cell(i, 1).font = Font(color="0563C1", underline="single")
    wb.save(hedef)
    return hedef


def _sayili(T):
    return [s for s in T["not"] if "#" in s["sablon"] and s["n_proje"] >= max(EN_AZ, 3)]


def _sabit(T):
    return [s for s in T["sabit_olcu"] if s["n_proje"] >= 3 and s["oran"] >= 0.25]


def gorseller(T, hedef_klasor=None, sabit_azami=60, not_azami=30):
    """Sabit ölçü ve not satırlarının ilk örneği için işaretli kırpım üretir (çizimci neyin kastedildiğini görsün).

    Görseller yerelde kalır (cikti/yasak/onay/gorsel); ajan bunlara bakmaz. Döndürür: (üretilen, denenmiş) sayıları.
    """
    from collections import defaultdict

    from .cikarim import hat
    from .rapor import isaret
    import shutil
    hedef_klasor = yol.yazma_hedefi(hedef_klasor or ayar.PROJE_KOKU / "cikti" / "yasak" / "onay" / "gorsel")
    istek = defaultdict(list)
    for onek, satirlar in (("SO", _sabit(T)[:sabit_azami]), ("N", _sayili(T)[:not_azami])):
        for i, s in enumerate(satirlar, 1):
            if s["ornek"]:
                _, kaynak, handle = s["ornek"][0]
                istek[kaynak].append((f"{onek}-{i:03d}", handle))
    uretilen = denenen = 0
    for kaynak, liste in istek.items():
        denenen += len(liste)
        isk = None
        try:
            klasor, isk = hat.cikar(kaynak)
            veri = hat.yukle(klasor)
            idx = {v["h"]: v for grup in veri["varliklar"].values() for v in grup}
            sahte = [{"id": kimlik, "bb": idx[h]["bb"]} for kimlik, h in liste if h in idx and idx[h].get("bb")]
            uretilen += len(isaret.kirpimlar(isk, sahte, veri, hedef_klasor, isaret.yazi_boyu(veri), genel=False))
        except Exception as e:
            print(f"  görsel üretilemedi ({e.__class__.__name__})", flush=True)
        if isk is not None:
            shutil.rmtree(isk.klasor, ignore_errors=True)
    return uretilen, denenen


def _not_regex(sablon):
    """Not şablonunu, her '#' bir sayı grubunu yakalayan düzenli ifadeye çevirir (sade + küçük harfli metinde aranır)."""
    return r"(?<![a-z0-9])" + re.sub(r"\\ ", r"\\s+", re.escape(sablon)).replace(r"\#", r"(\d+(?:[.,]\d+)?)") + r"(?![a-z0-9])"


def _sayilar(metin):
    return [float(x.replace(",", ".")) for x in re.findall(r"\d+(?:[.,]\d+)?", str(metin or ""))]


def isle(xlsx, hedef=None):
    """Doldurulmuş Onay Listesi'ni okur; onaylı satırları standartlar/onayli.yaml'a yazar. Döndürür: özet sözlüğü."""
    wb = load_workbook(xlsx, data_only=True)
    kurallar, parametre, ozet = [], {"siddet": {}}, {"onay": 0, "ret": 0, "bos": 0, "atlanan": []}
    izinli = {"katman": [], "yazi_stili": [], "olcu_stili": [], "yazi_boyu": []}
    sablon = {"insunits": 4, "katmanlar": [], "yazi_stilleri": [], "olcu_stilleri": []}
    tarih = time.strftime("%Y-%m-%d")
    for ws in wb.worksheets:
        if ws.title == "Özet" or ws.max_row < 3:
            continue
        b = [h.value for h in ws[2]]
        if "_anahtar" not in b or "Karar" not in b:
            continue
        for satir in ws.iter_rows(min_row=3, values_only=True):
            s = dict(zip(b, satir))
            if not s.get("_anahtar"):
                continue
            a, karar = json.loads(s["_anahtar"]), (s.get("Karar") or "").strip()
            if not karar:
                ozet["bos"] += 1
                continue
            kaynak = {"onay_satiri": s["No"], "tarih": tarih, "not": s.get("Çizimci notu") or ""}
            yeni = s.get("Onaylanan değer")
            if a["t"] == "kural":
                parametre["siddet"][a["id"]] = {"Hata": "hata", "Uyarı": "uyari", "Bilgi": "bilgi", "Kapat": "kapali"}.get(karar)
                ozet["onay"] += 1
            elif karar in ("Ret", "Projeye göre", "Rastlantı", "Projeye özel", "Bilinçli değişiklik"):
                ozet["ret"] += 1
            elif a["t"] in ("katman", "yazi_stili", "olcu_stili"):
                ad = str(yeni).strip() if karar == "Değiştir" and yeni else a["ad"]
                izinli[a["t"]].append(ad)
                # Şablon (ORNEK.dwt) tanımı: onaylanan adın yanındaki özellikler satırdan alınır
                if a["t"] == "katman":
                    sablon["katmanlar"].append({"ad": ad, "renk": s.get("Renk"), "cizgi_tipi": s.get("Çizgi tipi")})
                elif a["t"] == "yazi_stili":
                    sablon["yazi_stilleri"].append({"ad": ad, "font": s.get("Font")})
                else:
                    lfac = _sayilar(str(s.get("DIMLFAC") or "").replace("-", ""))
                    sablon["olcu_stilleri"].append({"ad": ad, "dimlfac": lfac[0] if lfac else 1.0, "dimscale": s.get("DIMSCALE"),
                                                    "dimtxt": s.get("Yazı boyu"), "dimasz": s.get("Ok boyu")})
                ozet["onay"] += 1
            elif a["t"] == "birim":
                if _sayilar(yeni):
                    sablon["insunits"] = int(_sayilar(yeni)[0])
                ozet["onay"] += 1
            elif a["t"] == "yazi_boyu":
                izinli["yazi_boyu"].append(_sayilar(yeni)[0] if karar == "Değiştir" and _sayilar(yeni) else a["boy"])
                ozet["onay"] += 1
            elif a["t"] == "not" and a.get("deger"):
                deger = _sayilar(yeni) if karar == "Değiştir" and _sayilar(yeni) else a["deger"]
                kurallar.append({"id": f"NOT-{s['No']}", "ad": f"Not değeri: {a['sablon']}", "tur": "not_deger",
                                 "secici": {"regex": _not_regex(a["sablon"])}, "beklenen": {"izinli": [deger]},
                                 "siddet": "uyari", "durum": "onayli", "kaynak": kaynak})
                ozet["onay"] += 1
            elif a["t"] == "sabit_olcu":
                anlam = (s.get("Bu ölçü nedir") or "").strip()
                if not anlam or not a.get("yakin_not"):
                    ozet["atlanan"].append(f"{s['No']}: " + ("anlamı yazılmamış" if not anlam else "yakın not ipucu yok, yeri bulunamaz"))
                    continue
                deger = _sayilar(yeni)[0] if karar == "Değiştir" and _sayilar(yeni) else a["deger"]
                kurallar.append({"id": f"DTY-{s['No']}", "ad": f"{a['tip']}: {anlam}", "tur": "detay_olcu",
                                 "kapsam": {"detay_tipi": a["tip"]}, "secici": {"yon": a["yon"], "yakin_not": a["yakin_not"]},
                                 "beklenen": {"deger": deger}, "tolerans": 0.5, "siddet": "uyari", "durum": "onayli", "kaynak": kaynak})
                ozet["onay"] += 1
            else:
                ozet["onay"] += 1  # bilgi / detay tipi kararları: kural üretmez, kayıtta kalır
    for nesne, kimlik, ad in (("katman", "STD-KATMAN", "Standart dışı katman"), ("yazi_stili", "STD-YAZI", "Standart dışı yazı stili"),
                              ("olcu_stili", "STD-OLCU", "Standart dışı ölçü stili")):
        if izinli[nesne]:
            ek = ["0", "Defpoints", "_AI-*"] if nesne == "katman" else ["Standard", "Annotative"]
            kurallar.append({"id": kimlik, "ad": ad, "tur": "tablo", "secici": {"nesne": nesne},
                             "beklenen": {"izinli_desen": sorted(set(izinli[nesne])) + ek},
                             "siddet": "uyari", "durum": "onayli", "kaynak": {"tarih": tarih}})
    if izinli["yazi_boyu"]:
        kurallar.append({"id": "STD-YAZIBOYU", "ad": "Standart dışı yazı boyu", "tur": "yazi_boyu",
                         "beklenen": {"izinli": sorted(set(izinli["yazi_boyu"]))}, "siddet": "bilgi", "durum": "onayli",
                         "kaynak": {"tarih": tarih}})
    parametre["siddet"] = {k: v for k, v in parametre["siddet"].items() if v}
    yol.yazma_hedefi(hedef or ayar.PROJE_KOKU / "standartlar" / "onayli.yaml").write_text(
        "# Onay Listesi'nden üretildi; elle düzenleme yerine listeyi güncelleyip 'cizim onay' çalıştırın.\n"
        + yaml.safe_dump({"kurallar": kurallar, "parametre": parametre, "sablon": sablon}, allow_unicode=True, sort_keys=False),
        encoding="utf-8")
    ozet["kural"] = len(kurallar)
    ozet["siddet"] = parametre["siddet"]
    return ozet
