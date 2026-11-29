"""Yol güvenliği.

Kural: sunucu yalnız okunur; her yazma yerel ve izinli bir kökün altına düşer. Bu modül
asıl korumadır — hook yalnız ikinci hattır (betik dosyalarının içini göremez).
"""
import hashlib
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import ayar


class YolHatasi(Exception):
    pass


def normal(p):
    s = str(p).replace("/", "\\")
    if s.lower().startswith("\\\\?\\unc\\"):
        s = "\\\\" + s[8:]
    elif s.startswith("\\\\?\\"):
        s = s[4:]
    return s


def uzun(p):
    """260 karakter sınırını aşan yollar için \\\\?\\ önekli biçim."""
    s = normal(os.path.abspath(normal(p)))
    if s.startswith("\\\\"):
        return "\\\\?\\UNC\\" + s[2:]
    return "\\\\?\\" + s


def gercek(p):
    """Bağlantı, junction ve eşlenmiş sürücü çözülmüş yol (var olan en yakın üst klasörden)."""
    s = os.path.abspath(normal(p))
    kalan = []
    while not os.path.exists(uzun(s)):
        ust, son = os.path.split(s)
        if ust == s:
            break
        kalan.insert(0, son)
        s = ust
    return normal(os.path.join(os.path.realpath(s), *kalan))


def ag_yolu_mu(p):
    s = gercek(p)
    if s.startswith("\\\\"):
        return True
    if len(s) >= 2 and s[1] == ":":
        import ctypes
        return ctypes.windll.kernel32.GetDriveTypeW(s[:2] + "\\") == 4  # DRIVE_REMOTE
    return False


def _altinda(p, kok):
    p, kok = gercek(p).lower().rstrip("\\"), gercek(kok).lower().rstrip("\\")
    return p == kok or p.startswith(kok + "\\")


def yazma_kokleri():
    k = ayar.PROJE_KOKU
    return [ayar.calisma_koku(), k / "onbellek", k / "cikti", k / "_calisma", k / "veri", k / "testler" / "fixture",
            k / "standartlar"]


def yazma_hedefi(p):
    """Yazılacak yolu doğrular; ağ yolu ya da izinli kök dışıysa YolHatasi."""
    if ag_yolu_mu(p):
        raise YolHatasi(f"Ağ yoluna yazılamaz: {p}")
    if not any(_altinda(p, k) for k in yazma_kokleri()):
        raise YolHatasi(f"İzinli yazma kökü dışında: {p}")
    return Path(gercek(p))


def calisma_icinde(p):
    if not _altinda(p, ayar.calisma_koku()):
        raise YolHatasi(f"Çalışma kökü dışında: {p}")
    return Path(gercek(p))


def kaynak_denetle(p):
    """Okunacak kaynağı doğrular: sunucuda yalnız izinli paylaşımlar; yasaklılar hiç okunmaz."""
    s = gercek(p)
    a = ayar.oku()
    if s.startswith("\\\\"):
        parca = s.strip("\\").split("\\")
        sunucu = "\\\\" + parca[0]
        paylasim = parca[1].lower() if len(parca) > 1 else ""
        if sunucu.lower() != a["sunucu"].lower():
            raise YolHatasi(f"Tanımsız sunucu: {sunucu}")
        if paylasim in [x.lower() for x in a["yasak_paylasimlar"]]:
            raise YolHatasi(f"Yasak paylaşım: {paylasim}")
        if paylasim not in [x.lower() for x in a["izinli_paylasimlar"]]:
            raise YolHatasi(f"İzin listesinde olmayan paylaşım: {paylasim}")
    return s


@dataclass
class Is:
    """Bir kaynağın yerel çalışma kopyası."""
    sha1: str
    klasor: Path
    girdi: Path
    kaynak: str
    boyut: int
    mtime: float
    dwg_surum: str
    dwl_var: bool
    notlar: list = field(default_factory=list)


def kaynagi_al(kaynak):
    """Kaynağı tek geçişte okuyup çalışma köküne kopyalar; kaynağa hiçbir şey yazmaz."""
    s = kaynak_denetle(kaynak)
    u = uzun(s)
    once = os.stat(u)
    kok = ayar.calisma_koku()
    kok.mkdir(parents=True, exist_ok=True)
    gecici = kok / f"_al_{os.getpid()}_{int(time.time() * 1000)}.tmp"
    h = hashlib.sha1()
    bas = b""
    with open(u, "rb") as kf, open(gecici, "wb") as hf:
        while True:
            parca = kf.read(1 << 20)
            if not parca:
                break
            if not bas:
                bas = parca[:6]
            h.update(parca)
            hf.write(parca)
    sonra = os.stat(u)
    sha1 = h.hexdigest()
    klasor = kok / sha1
    klasor.mkdir(exist_ok=True)
    uzanti = os.path.splitext(s)[1].lower() or ".dwg"
    girdi = klasor / f"in{uzanti}"
    if girdi.exists():
        gecici.unlink()
    else:
        gecici.replace(girdi)
    govde = os.path.splitext(u)[0]
    isk = Is(sha1=sha1, klasor=klasor, girdi=girdi, kaynak=s, boyut=once.st_size, mtime=once.st_mtime,
             dwg_surum=bas.decode("ascii", "replace"),
             dwl_var=os.path.exists(govde + ".dwl") or os.path.exists(govde + ".dwl2"))
    if (once.st_size, once.st_mtime) != (sonra.st_size, sonra.st_mtime):
        isk.notlar.append("Kaynak kopyalama sırasında değişti; kopya tutarsız olabilir.")
    if isk.dwl_var:
        isk.notlar.append("Kaynak şu an AutoCAD'de açık (.dwl); kopya son kaydedilen hâlidir.")
    return isk
