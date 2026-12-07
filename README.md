<div align="center">

<img src="docs/assets/logo.svg" alt="Çizim İstasyonu logo" width="120">

# Çizim İstasyonu

**Check AutoCAD drawings against your drafting standards, without touching the source.**

Reads a DWG from a local copy, finds typed-over dimensions, wrong layers and broken geometry, and marks them up.<br />
Learns your company rules from past drawings, but only the ones the drafter approves.

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776ab?style=flat-square&logo=python&logoColor=white)](requirements.txt)
[![ezdxf](https://img.shields.io/badge/ezdxf-%E2%89%A51.4-4b8bbe?style=flat-square)](https://ezdxf.mozman.de/)
[![AutoCAD](https://img.shields.io/badge/AutoCAD-Core%20Console%20%2B%20COM-e51050?style=flat-square&logo=autodesk&logoColor=white)](docs/installation.md)
[![MCP](https://img.shields.io/badge/MCP-Python%20SDK-000000?style=flat-square)](https://modelcontextprotocol.io/)
[![Tests](https://img.shields.io/badge/unittest-57%20tests-6e7781?style=flat-square)](docs/testing.md)
[![Source](https://img.shields.io/badge/source%20DWG-never%20written-f4c430?style=flat-square)](docs/safety.md)

<sub>**English** · [Türkçe sürüm (Releases)](https://github.com/VMG-Emjan/cad-cizim-istasyonu/releases/tag/turkce)</sub>

<a href="#get-started"><img alt="Get started" src="https://img.shields.io/badge/Get%20started-4493F8?style=for-the-badge" height="40"></a> <a href="docs/safety.md"><img alt="Safety model" src="https://img.shields.io/badge/Safety%20model-24292f?style=for-the-badge" height="40"></a> <a href="docs/reference.md"><img alt="Reference" src="https://img.shields.io/badge/Reference-24292f?style=for-the-badge" height="40"></a>

<br />

<img src="docs/assets/hero.svg" alt="A drafter or Claude Code asks Çizim İstasyonu, over the command line or MCP, to check a DWG. Çizim İstasyonu works on a local copy with rules, mining and a confidentiality filter, and uses AutoCAD Core Console and COM. Results: an HTML / XLSX report, a _AI-ISARET.dwg markup drawing, and a source file that is never written." width="1000" />

<sub>One request, AutoCAD's own engine underneath, the original drawing left alone.</sub>

<img src="docs/assets/readme/screen-report.jpg" alt="The generated rapor.html for the seeded test drawing tohum.dwg: 7 findings (1 error, 5 warnings, 1 info), an overview of the drawing with red revision clouds labelled H-001 to H-006, and the rule summary table." width="1000" />

<sub>Real screen: the <code>rapor.html</code> that <code>cizim kontrol</code> generated for the repository's seeded test drawing (<code>testler/fixture_uret.py</code>, AutoCAD Core Console, no GUI). Top of the page, dark theme.</sub>

</div>

## What Çizim İstasyonu does

A toolkit that reads AutoCAD drawings (DWG) from a **local copy**, checks them against drafting standards and marks up
the findings. It never writes to the source files or to the network share. It runs from the command line, and an MCP
server lets an agent such as Claude Code work in the drafter's open AutoCAD drawing, on its own markup layers only.

What the model may see is limited by a confidentiality class per folder: by default it gets counts only.
[How each rule is enforced →](docs/safety.md)

| Area | What it does |
|---|---|
| **Extraction** | DWG → DXF with AutoCAD `accoreconsole` → normalized, cached JSON (layers, text, dimensions, blocks, geometry) |
| **Checking** | General rules (typed-over / exploded dimensions, `0` / `Defpoints` layer, unclosed polylines, overlaps, distant geometry, missing fonts, xrefs …) plus approved company rules; HTML / XLSX report and a markup drawing |
| **Mining** | Patterns that repeat across projects (layer names, note templates, fixed dimensions) → an **Approval List** (Onay Listesi, XLSX) for the drafter; approved rows become rules |
| **Inventory and comparison** | DWG listing of project folders, revision lineages, incoming (client) ↔ in-house drawing comparison |
| **Library** | Template drawings (`.dwt`), detail blocks and drawing sheets (pafta) from approved definitions |
| **Live session** | 12 MCP tools that query the open drawing and draw only on `_AI-HATA` / `_AI-ONERI` layers |

All commands, rules and tools: [reference](docs/reference.md). Full feature list: [features](docs/features.md).

## Get started

You need Windows, Python 3.10+ and AutoCAD (Core Console for extraction; a running AutoCAD for the live session).

```powershell
git clone https://github.com/VMG-Emjan/cad-cizim-istasyonu.git
cd cad-cizim-istasyonu
powershell -ExecutionPolicy Bypass -File .\kur.ps1
```

`kur.ps1` installs the packages, creates the working folder, writes the protection hook and `.mcp.json`, and runs the tests.
Or manually:

```bash
python -m pip install -r requirements.txt
python -X utf8 -m cizim kontrol <cizim.dwg>
```

Set the working folder, the AutoCAD path and the permitted shares in `ayar.yaml` first (or point `CIZIM_AYAR` to another
settings file). Confidentiality rules are in `veri/gizlilik.yaml`. Details: [installation](docs/installation.md).

## Showcases

### Check a drawing with seeded errors

<img src="docs/assets/readme/check.svg" alt="The seeded test drawing tohum.dwg contains a typed-over dimension, an exploded dimension, a line on layer 0, a Layer1 layer, two identical lines, an unclosed polyline and a distant line; the expected findings are OLC-001, OLC-003, KAT-001, KAT-003, GEO-002, GEO-001 and GEO-003, and the clean entities are never marked." width="800" />

<sub>From the repository's own test drawing (<code>testler/fixture_uret.py</code>) and the findings <code>TohumTesti</code> expects.</sub>

<img src="docs/assets/readme/screen-check-cli.jpg" alt="Terminal output of cizim kontrol on tohum.dwg: 7 findings, H-001 OLC-001 typed-over dimension 150 vs real 100 on handle 245, through H-007 KAT-003 unnamed layer Layer1." width="800" />

<sub>Real output of <code>python -X utf8 -m cizim kontrol testler/fixture/tohum.dwg</code>: the seven expected findings, each tied to its entity handle.</sub>

<img src="docs/assets/readme/screen-findings-xlsx.jpg" alt="The bulgular.xlsx sheets Bulgular and Özet: one row per finding with severity, rule, layer, handle, coordinates, written and expected value and a suggested fix, plus a per-rule count summary." width="800" />

<sub>The <code>bulgular.xlsx</code> from the same run, rendered as an HTML table (cell values only, Excel formatting not shown).</sub>

> *"Check this drawing and mark what is wrong."*

```
python -X utf8 -m cizim kontrol testler/fixture/tohum.dwg
```

Every seeded error is tied to one exact entity handle, and the test checks that each finding points at that entity, that
the clean entities (a `<> mm` dimension, a `DIMLFAC 0.2` dimension, a closed polyline, a Turkish title) are not marked, and
that the source file's size and modification time do not change. Output: `rapor.html`, `bulgular.xlsx` and a
`tohum_AI-ISARET.dwg` markup drawing. [The seeded drawing in detail →](docs/testing.md#the-seeded-error-drawing)

### Turn past drawings into an approved company rule

<img src="docs/assets/readme/approval.svg" alt="Mining five projects with the same ridge detail: four use 0.50 mm galvanized sheet, one 0.60 mm, all five a fixed 150 dimension. The Approval List is filled in, cizim onay writes 3 approved rules, and a new detail with 0.70 mm and 120 gets DTY-SO-001 and NOT-N-001." width="800" />

<sub>The mining → Approval List → rule chain from <code>OnayTesti.test_zincir</code> (synthetic drawings).</sub>

<img src="docs/assets/readme/screen-approval-tests.jpg" alt="Terminal output: 10 tests of OnayTesti and TohumTesti, including test_zincir and test_madencilik_esigi_dusurulemez, all ok in 40 seconds." width="800" />

<sub>Real output of <code>python -X utf8 -m unittest -v testler.test_cekirdek.OnayTesti testler.test_cekirdek.TohumTesti</code> (AutoCAD Core Console, synthetic drawings): 10 tests, OK.</sub>

```
python -X utf8 -m cizim maden --onay
python -X utf8 -m cizim onay "<filled Approval List>.xlsx"
```

The tool never decides a standard on its own. It counts **projects**, not files, lists what repeats, and the drafter marks
each row in the Approval List. Only approved rows become rules in `standartlar/onayli.yaml`. A pattern seen in fewer than
three projects is never shown to the model, even if a lower threshold is asked for.

### Work in the open AutoCAD drawing

<img src="docs/assets/readme/live.svg" alt="The cizim-canli MCP server's tools: durum, kontrol_calistir, bulgu_isaretle, yakinlastir, oneri_ciz, blok_ekle, geri_al, ai_temizle. It writes only to the _AI-HATA and _AI-ONERI layers, one undo group per call, never saves, and returns counts only for confidential drawings." width="800" />

<img src="docs/assets/readme/screen-live-tests.jpg" alt="Terminal output of the HizliTest suite of test_canli: 12 tests pass and 1 is skipped because .mcp.json is not generated on this machine." width="800" />

<sub>Real output of <code>python -X utf8 -m unittest -v testler.test_canli.HizliTest</code>: the MCP server's safety tests against a fake AutoCAD document (12 ok, 1 skipped without <code>.mcp.json</code>). No screenshot of a live AutoCAD session: this round used no desktop GUI.</sub>

> *"Check the drawing I have open and put clouds on the findings."*

```
durum → kontrol_calistir → bulgu_isaretle → yakinlastir handle="…"
```

The `cizim-canli` MCP server works with the drafter's running AutoCAD over COM. Findings appear as red clouds on
`_AI-HATA`, suggestions on `_AI-ONERI`, each call is one undo group, and `ai_temizle` removes everything the server drew.
Saving the drawing stays the drafter's decision.

## How it works

```
DWG (share / local) ──read once──► local working copy ──accoreconsole──► DXF ──ezdxf──► cikarim.json.gz (cache)
                                                                                           │
                         general rules + approved company rules (standartlar/*.yaml) ◄─────┘
                                                   │
                         rapor.html · bulgular.xlsx · bulgular.json · <name>_AI-ISARET.dwg
```

Every write goes through one path guard (`cizim/yol.py`): network paths and anything outside the permitted local roots
are refused. Each source gets a confidentiality class (`yasak` / `veri` / `acik`) from `veri/gizlilik.yaml`, which decides
whether the model sees counts, content or images, and every disclosure is logged. [Safety model →](docs/safety.md)

## Quality

- **57 unittest tests**: rules on synthetic ezdxf drawings, the mining → approval chain, path and confidentiality guards,
  and the MCP server (including a real MCP call over stdio). 21 of them need AutoCAD and are skipped without it.
- **Seeded-error drawing**: each expected finding is tied to an exact entity handle. [Testing →](docs/testing.md)
- **No real data** in the repository: tests use small synthetic drawings; server, share and path values are placeholders.

## Known limitations

- Windows only: it needs AutoCAD Core Console for extraction and pywin32 / COM for the live session.
- `kontrol_calistir` checks the last **saved** version of the open drawing, not unsaved edits.
- Without AutoCAD, the tests that call the Core Console are skipped, and one safety test needs the working folder
  `C:\OrnekCizim\is` that `kur.ps1` creates. [Details →](docs/testing.md#result-on-a-fresh-clone)
- `kur.ps1` has not been tried on another computer yet; if the AutoCAD version differs, fix `acad_konsol` and
  `acad_progid` in `ayar.yaml`.

## Documentation

| Page | Contents |
|---|---|
| [Features](docs/features.md) | What the toolkit does, area by area |
| [Installation](docs/installation.md) | Technologies, install script, manual install, configuration, tests |
| [Safety model](docs/safety.md) | Every rule, where the code enforces it and which test proves it; sample data |
| [Reference](docs/reference.md) | Commands, output folders, rule catalog, MCP tools, `ayar.yaml` keys |
| [Testing](docs/testing.md) | Test modules, the seeded-error drawing, results without AutoCAD |
