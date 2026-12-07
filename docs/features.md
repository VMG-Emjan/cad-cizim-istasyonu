[← Back to README](../README.md)

# Features

> 🇹🇷 **Türkçe sürüm:** Bu projenin Türkçe belgeli hâli [Releases → Türkçe sürüm](https://github.com/VMG-Emjan/cad-cizim-istasyonu/releases/tag/turkce) altında. *(A Turkish-language edition is available under Releases.)*

A toolkit that reads AutoCAD drawings (DWG) from a **local copy**, checks them against drafting standards and marks up the findings.
It never writes to the source files or to the network share.

## What it does

- **Extraction:** DWG → DXF (AutoCAD `accoreconsole`) → normalized JSON (layers, text, dimensions, blocks, geometry); cached.
- **Checking:** general rules (manually typed / exploded dimensions, `0` / `Defpoints` layer, unclosed polylines, overlapping entities,
  distant geometry, missing fonts, xrefs …) and approved company rules; produces a report (HTML / XLSX) and a markup drawing.
- **Mining:** collects patterns that repeat across projects in past drawings (layer names, note templates, fixed dimensions) and
  produces an **Approval List** (Onay Listesi, XLSX) for the drafter to decide on; approved rows become rules.
- **Inventory and comparison:** DWG listing of project folders, revision lineages, incoming (client) ↔ in-house drawing comparison.
- **Library:** generates template drawings (`.dwt`), detail blocks and drawing sheets (pafta) from approved definitions.
- **Live session:** an MCP server that draws only on suggestion / markup layers in an open AutoCAD session (COM).
- **Security:** the server is read-only, writes go only to permitted local roots; content shown to the model is limited by confidentiality class.


[← Back to README](../README.md)
