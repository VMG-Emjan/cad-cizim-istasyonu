[← Back to README](../README.md)

# Reference

All commands run from the project folder as `python -X utf8 -m cizim <command> …` (source: `cizim/cli.py`).

## Commands

| Command | What it does |
|---|---|
| `kontrol <dwg> [--gorselsiz] [--adaylar] [--yenile]` | Check a drawing; produce the report and the markup drawing |
| `cikar <dwg> [--yenile]` | Extraction only (cached) |
| `sorgu <dwg> --tip olculer\|metinler\|… [--katman K] [--metin REGEX] [--sinir N]` | Query extracted dimensions, text, layers … |
| `toplu <liste.txt> [--yenile]` | Cache every file in a list (prints technical counts only) |
| `envanter tara <kök>` · `envanter ozet` | DWG listing of project folders (files are not opened) |
| `maden [--onay] [--esik N]` | Patterns across projects; `--onay` writes the Approval List (XLSX) |
| `onay <doldurulmuş.xlsx>` | Write the approved rows to `standartlar/onayli.yaml` |
| `sablon [--taslak]` | Generate `ORNEK.dwt` from the approved definition (`--taslak`: from mining) |
| `detay <dwg>` | List the details in a drawing (id, type, box) |
| `blok <dwg> --detay D03` · `blok <dwg> --pencere x1,y1,x2,y2 --ad AD` | Write a detail to the block library |
| `pafta <ad> --blok AD=Başlık [--blok …]` | New drawing from library blocks |
| `sinif <yol>` | Show the confidentiality class of a path |

## Output folders

| Folder | Contents |
|---|---|
| `onbellek/<class>/<sha1>/` | Extraction cache (`cikarim.json.gz`, `meta.json`) |
| `cikti/<class>/<project>/<name>-<sha1>/` | `rapor.html`, `bulgular.xlsx`, `bulgular.json`, `<name>_AI-ISARET.dwg`, `kirpim/*.png` |
| `standartlar/` | Approved rules (`onayli.yaml`), template (`ORNEK.dwt`), block library (`bloklar/`) |

## General rules

Source: `cizim/kural/katalog.py` (names translated from Turkish).

| Id | Finding |
|---|---|
| `OLC-001` | Manually typed dimension does not match the real dimension |
| `OLC-002` | Text written / hidden instead of the dimension value |
| `OLC-003` | Exploded dimension |
| `KAT-001` | Entity on layer `0` |
| `KAT-002` | Entity on layer `Defpoints` |
| `KAT-003` | Unnamed layer in use (e.g. `Layer1`) |
| `GEO-001` | Unclosed polyline |
| `GEO-002` | Identical overlapping entities |
| `GEO-003` | Entity far from the drawing area |
| `GEO-004` | Zero-length line |
| `GEN-001` | Drawing units not set |
| `GEN-002` | Drawing file needs repair |
| `YAZ-001` | Missing text font |
| `XRF-001` | Xref not found |

Company rules come from the Approval List (`cizim onay`) and get ids such as `NOT-…` (note value) and `DTY-…` (detail dimension).
Severity can be changed or a rule switched off with `parametre: {siddet: {KAT-001: kapali}}` in a `standartlar/*.yaml` file.

## Live session (MCP) tools

Server: `python -X utf8 -m cizim.canli.sunucu` (stdio, name `cizim-canli`; `kur.ps1` writes `.mcp.json`). Source: `cizim/canli/sunucu.py`.

| Tool | What it does |
|---|---|
| `durum` | Connection, active document name, unsaved changes, confidentiality class |
| `secimi_oku` | Entities the drafter has selected (handle, type, layer, key geometry / text), at most 200 |
| `varlik_sorgula` | Filter model-space entities by type, layer, box or text |
| `tablo_oku` | Layers, text styles, dimension styles, blocks |
| `kontrol_calistir` | Check the last **saved** file of the active document (on a local copy) |
| `bulgu_isaretle` | Draw the findings as red clouds with ids (H-001 …) on `_AI-HATA` |
| `yakinlastir` | Zoom to a handle or a box |
| `oneri_ciz` | Draw a suggestion on `_AI-ONERI` only; one call = one undo group |
| `blok_ekle` | Insert a library block (`standartlar/bloklar/<ad>.dwg`) on `_AI-ONERI` |
| `goruntu_al` | PNG image of a box (class `acik` only) |
| `ai_temizle` | Delete only the entities the server drew (`ORNEK_AI` xdata) |
| `geri_al` | Remove the last AI write group |

## Configuration (`ayar.yaml`)

| Key | Meaning |
|---|---|
| `calisma_koku` | Working folder (must be ASCII: `.scr` files contain this path) |
| `acad_konsol` | Path of `accoreconsole.exe` |
| `acad_progid` | COM ProgID for the live session (depends on the AutoCAD version) |
| `sunucu` · `izinli_paylasimlar` · `yasak_paylasimlar` | File server, shares that may be read, shares that are never read |
| `zaman_asimi` | Console timeout: base seconds, seconds per MB, ceiling |
| `dxf_surum` | DXF version written by the console |
| `toplu_azami_mb` | File-size limits for batch extraction |

`CIZIM_AYAR` can point to a different settings file.

[← Back to README](../README.md)
