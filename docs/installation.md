[← Back to README](../README.md)

# Installation

## Technologies

- Python 3.10+, ezdxf, PyYAML, openpyxl, PyMuPDF
- pywin32 (AutoCAD COM), MCP Python SDK
- AutoCAD Core Console (for extraction and output)

## Installation

```powershell
powershell -ExecutionPolicy Bypass -File .\kur.ps1
```

or manually:

```bash
python -m pip install -r requirements.txt
python -X utf8 -m cizim kontrol <cizim.dwg>
```

Configuration lives in `ayar.yaml` (working folder, AutoCAD path, `<SUNUCU_IP>` and permitted shares);
the `CIZIM_AYAR` environment variable can point to a different settings file. Confidentiality rules are in `veri/gizlilik.yaml`.

Tests (those that do not require AutoCAD): `python -X utf8 -m unittest testler.test_cekirdek testler.test_canli`


[← Back to README](../README.md)
