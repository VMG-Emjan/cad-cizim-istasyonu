"""ayar.yaml okuyucu. Ortam değişkeni CIZIM_AYAR başka bir dosyayı gösterebilir (testler)."""
import os
from functools import lru_cache
from pathlib import Path

import yaml

PROJE_KOKU = Path(__file__).resolve().parent.parent


@lru_cache(maxsize=1)
def oku():
    yol = Path(os.environ.get("CIZIM_AYAR") or PROJE_KOKU / "ayar.yaml")
    with open(yol, encoding="utf-8") as f:
        a = yaml.safe_load(f)
    a["calisma_koku"] = Path(a["calisma_koku"])
    a["acad_konsol"] = Path(a["acad_konsol"])
    return a


def calisma_koku():
    return oku()["calisma_koku"]
