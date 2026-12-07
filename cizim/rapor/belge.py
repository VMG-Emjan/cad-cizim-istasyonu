"""Denetim raporu: rapor.html (çevrimdışı açılır, görseller yanında) + bulgular.xlsx (çizimci kararı sütunlu)."""
import html
import os
import time

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from ..kural.katalog import bilgi

SIDDET_AD = {"hata": "Hata", "uyari": "Uyarı", "bilgi": "Bilgi"}
RENK = {"hata": "#c62828", "uyari": "#b26a00", "bilgi": "#546e7a"}

CSS = """
:root{color-scheme:light dark;--zemin:#fafafa;--kart:#fff;--yazi:#1c1c1c;--soluk:#666;--cizgi:#ddd}
@media (prefers-color-scheme:dark){:root{--zemin:#161616;--kart:#1f1f1f;--yazi:#eaeaea;--soluk:#a0a0a0;--cizgi:#3a3a3a}}
*{box-sizing:border-box}body{margin:0;padding:24px 16px;background:var(--zemin);color:var(--yazi);
font:15px/1.5 "Segoe UI",system-ui,sans-serif}main{max-width:1100px;margin:0 auto}
h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:28px 0 10px}.soluk{color:var(--soluk)}
.ozet{display:flex;flex-wrap:wrap;gap:10px;margin:16px 0}.kutu{background:var(--kart);border:1px solid var(--cizgi);
border-radius:8px;padding:10px 16px;min-width:110px}.kutu b{display:block;font-size:22px}
.bulgu{background:var(--kart);border:1px solid var(--cizgi);border-left-width:5px;border-radius:8px;
padding:14px 16px;margin:12px 0;display:grid;grid-template-columns:1fr minmax(0,420px);gap:16px}
@media (max-width:800px){.bulgu{grid-template-columns:1fr}}
.bulgu img{width:100%;border:1px solid var(--cizgi);border-radius:4px;background:#fff}
.etiket{display:inline-block;padding:1px 8px;border-radius:10px;color:#fff;font-size:12px;font-weight:600}
.kimlik{font-weight:700;margin-right:8px}dl{margin:8px 0 0;display:grid;grid-template-columns:auto 1fr;gap:2px 12px}
dt{color:var(--soluk)}dd{margin:0;overflow-wrap:anywhere}table{border-collapse:collapse;width:100%}
td,th{border-bottom:1px solid var(--cizgi);padding:6px 8px;text-align:left;vertical-align:top}
.genel img{width:100%;border:1px solid var(--cizgi);border-radius:4px;background:#fff}
"""


def e(x):
    return html.escape("" if x is None else str(x))


def html_yaz(hedef, kaynak_meta, sonuc, gorseller, notlar):
    b = sonuc["bulgular"]
    oz = sonuc["ozet"]
    ad = os.path.basename(kaynak_meta["yol"])
    p = [f"<!doctype html><html lang='tr'><head><meta charset='utf-8'>"
         f"<meta name='viewport' content='width=device-width,initial-scale=1'>"
         f"<title>Denetim — {e(ad)}</title><style>{CSS}</style></head><body><main>",
         f"<h1>Çizim denetimi</h1><div class='soluk'>{e(ad)} · proje {e(kaynak_meta.get('proje_kodu') or '—')} · "
         f"dosya tarihi {e(kaynak_meta['mtime'].replace('T', ' '))} · rapor {time.strftime('%Y-%m-%d %H:%M')}</div>",
         "<div class='ozet'>",
         f"<div class='kutu'><b>{oz['toplam']}</b>bulgu</div>"]
    for s in ("hata", "uyari", "bilgi"):
        p.append(f"<div class='kutu' style='border-color:{RENK[s]}'><b>{oz['siddet'].get(s, 0)}</b>{SIDDET_AD[s].lower()}</div>")
    if oz["dogrulanamadi"]:
        p.append(f"<div class='kutu'><b>{oz['dogrulanamadi']}</b>doğrulanamadı</div>")
    p.append("</div>")
    if notlar:
        p.append("<h2>Notlar</h2><ul>" + "".join(f"<li>{e(n)}</li>" for n in notlar) + "</ul>")
    if "genel" in gorseller:
        p.append(f"<h2>Genel görünüm</h2><div class='genel'><a href='kirpim/{gorseller['genel']}'>"
                 f"<img src='kirpim/{gorseller['genel']}' alt='Genel görünüm'></a></div>")
    p.append("<h2>Kural özeti</h2><table><tr><th>Kural</th><th>Ad</th><th>Adet</th><th>Neden önemli</th></tr>")
    for kural, adet in sorted(oz["kural"].items()):
        kad, neden, _ = bilgi(kural)
        p.append(f"<tr><td>{e(kural)}</td><td>{e(kad)}</td><td>{adet}</td><td>{e(neden)}</td></tr>")
    p.append("</table><h2>Bulgular</h2>")
    for x in b:
        kad, _, duzelt = bilgi(x["kural"])
        renk = RENK.get(x["siddet"], "#888")
        durum = "" if x["sonuc"] == "aykiri" else " · <i>doğrulanamadı</i>"
        p.append(f"<section class='bulgu' style='border-left-color:{renk}' id='{e(x['id'])}'><div>"
                 f"<span class='kimlik'>{e(x['id'])}</span><span class='etiket' style='background:{renk}'>"
                 f"{SIDDET_AD.get(x['siddet'], x['siddet'])}</span> <span class='soluk'>{e(x['kural'])} · {e(kad)}{durum}</span>"
                 f"<p>{e(x['mesaj'])}</p><dl>")
        if x.get("k"):
            p.append(f"<dt>Katman</dt><dd>{e(x['k'])}</dd>")
        if x.get("h"):
            fazla = f" (+{len(x['h']) - 6})" if len(x["h"]) > 6 else ""
            p.append(f"<dt>Handle</dt><dd>{e(', '.join(x['h'][:6]))}{fazla}</dd>")
        if x.get("bb"):
            p.append(f"<dt>Konum</dt><dd>{(x['bb'][0] + x['bb'][2]) / 2:.1f}, {(x['bb'][1] + x['bb'][3]) / 2:.1f}</dd>")
        if duzelt:
            p.append(f"<dt>Düzeltme</dt><dd>{e(duzelt)}</dd>")
        p.append("</dl></div>")
        g = gorseller.get(x["id"])
        p.append(f"<a href='kirpim/{g}'><img src='kirpim/{g}' alt='{e(x['id'])}' loading='lazy'></a>" if g else "<div></div>")
        p.append("</section>")
    p.append("</main></body></html>")
    hedef.write_text("".join(p), encoding="utf-8")


def xlsx_yaz(hedef, kaynak_meta, sonuc):
    wb = Workbook()
    ws = wb.active
    ws.title = "Bulgular"
    baslik = ["No", "Şiddet", "Kural", "Kural adı", "Sonuç", "Açıklama", "Katman", "Handle", "X", "Y",
              "Yazılan", "Beklenen", "Düzeltme önerisi", "Çizimci kararı", "Not"]
    ws.append(baslik)
    for h in ws[1]:
        h.font = Font(bold=True, color="FFFFFF")
        h.fill = PatternFill("solid", fgColor="37474F")
    for x in sonuc["bulgular"]:
        kad, _, duzelt = bilgi(x["kural"])
        bb = x.get("bb")
        ws.append([x["id"], SIDDET_AD.get(x["siddet"], x["siddet"]), x["kural"], kad,
                   "Aykırı" if x["sonuc"] == "aykiri" else "Doğrulanamadı", x["mesaj"], x.get("k") or "",
                   ", ".join(x.get("h", [])[:10]), round((bb[0] + bb[2]) / 2, 2) if bb else None,
                   round((bb[1] + bb[3]) / 2, 2) if bb else None, str(x.get("deger", "") if x.get("deger") is not None else ""),
                   str(x.get("beklenen", "") if x.get("beklenen") is not None else ""), duzelt, "", ""])
    dv = DataValidation(type="list", formula1='"Düzeltildi,Yanlış alarm,Bilinçli tercih"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f"N2:N{max(ws.max_row, 2)}")
    for harf, en in zip("ABCDEFGHIJKLMNO", (8, 9, 10, 34, 13, 60, 18, 20, 11, 11, 14, 14, 50, 16, 30)):
        ws.column_dimensions[harf].width = en
    for satir in ws.iter_rows(min_row=2):
        for h in satir:
            h.alignment = Alignment(vertical="top", wrap_text=True)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    wo = wb.create_sheet("Özet")
    wo.append(["Dosya", os.path.basename(kaynak_meta["yol"])])
    wo.append(["Proje", kaynak_meta.get("proje_kodu") or ""])
    wo.append(["Dosya tarihi", kaynak_meta["mtime"].replace("T", " ")])
    wo.append(["Rapor tarihi", time.strftime("%Y-%m-%d %H:%M")])
    wo.append([])
    wo.append(["Kural", "Ad", "Adet"])
    for kural, adet in sorted(sonuc["ozet"]["kural"].items()):
        wo.append([kural, bilgi(kural)[0], adet])
    wo.column_dimensions["A"].width = 16
    wo.column_dimensions["B"].width = 60
    wb.save(hedef)
