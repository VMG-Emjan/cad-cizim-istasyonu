[← Back to README](../README.md)

# Testing

The suite uses Python's `unittest` and contains **57 tests** in three modules.

| Module | Tests | What it covers | Needs |
|---|---|---|---|
| `testler/test_cekirdek.py` | 26 | Rules on small synthetic DXF drawings made with ezdxf, detail splitting, mining → Approval List → approved rule chain, revision lineages, path and confidentiality guards; `TohumTesti` checks the seeded-error drawing end to end | `TohumTesti` (6 tests) needs AutoCAD Core Console and `testler/fixture/tohum.dwg` |
| `testler/test_canli.py` | 27 | Live-session MCP server: tool list, forbidden COM calls, confidentiality filtering, input validation, a real MCP call over stdio with a fake document; `CanliTest` runs against an open AutoCAD | `CanliTest` (15 tests) needs a running AutoCAD |
| `testler/test_hook.py` | 4 | The `PreToolUse` protection hook | `.claude/hooks/kaynak_koruma.py` |

Run the tests that do not need AutoCAD:

```bash
python -X utf8 -m unittest testler.test_cekirdek testler.test_canli
```

Generate the seeded-error drawing first if AutoCAD Core Console is installed (`kur.ps1` does this):

```bash
python -X utf8 -m testler.fixture_uret
```

## The seeded-error drawing

`testler/fixture_uret.py` draws `tohum.dwg` with AutoCAD Core Console and records the handle of every entity, so each
expected finding is tied to one exact entity:

| Seeded entity | Expected finding |
|---|---|
| Dimension of 100 with typed text `150` | `OLC-001` |
| Exploded dimension | `OLC-003` |
| Line on layer `0` | `KAT-001` |
| Line on layer `Layer1` | `KAT-003` |
| Two identical lines | `GEO-002` |
| Unclosed polyline (end 0.05 from the start) | `GEO-001` |
| Line at (10 000 000, 10 000 000) | `GEO-003` |
| Clean line, clean dimension, `<> mm` dimension, `DIMLFAC 0.2` dimension, closed polyline, Turkish title, material note | none (must not be marked) |

`TohumTesti` also checks that `rapor.html`, `bulgular.xlsx`, `bulgular.json`, `tohum_AI-ISARET.dwg` and `kirpim/genel.png`
are produced and that the size and modification time of the source drawing do not change.

## Result on a fresh clone

Run on a fresh clone of this repository (Windows, Python 3.12, without AutoCAD):

| Module | Ran | Passed | Skipped | Failed / error |
|---|---|---|---|---|
| `test_canli` | 27 | 12 | 15 | 0 |
| `test_cekirdek` | 26 | 14 | 6 | 6 |
| `test_hook` | 4 | 0 | 4 | 0 |

The six `test_cekirdek` failures come from files that are not in the repository: `standartlar/genel.yaml` and
`standartlar/detay_tipleri.yaml` (detail types), and the working folder `C:\OrnekCizim\is` from `ayar.yaml`, which `kur.ps1`
creates. See [Known limitations](../README.md#known-limitations).

[← Back to README](../README.md)
