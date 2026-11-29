"""accoreconsole sarmalayıcı: betiği çalışma klasörüne yazar, süre sınırıyla koşturur, günlüğü çözer.

Çıkış kodu güvenilir değildir; başarı, beklenen çıktı dosyalarının varlığıyla ölçülür.
"""
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from .. import ayar, yol


class AcadHatasi(Exception):
    pass


@dataclass
class Sonuc:
    tamam: bool
    sure: float
    zaman_asimi: bool
    gunluk: str
    eksik: list
    cikis_kodu: int | None


def zaman_asimi_sn(girdi):
    z = ayar.oku()["zaman_asimi"]
    mb = (Path(girdi).stat().st_size / 1e6) if girdi else 0
    return min(z["tavan_sn"], z["taban_sn"] + z["mb_basina_sn"] * mb)


def gunluk_coz(ham):
    """Konsol çıktısı UTF-16 gelir (her karakterden sonra boş bayt); değilse sistem kod sayfası."""
    if ham[:2] in (b"\xff\xfe", b"\xfe\xff") or ham[1:2] == b"\x00" or ham.count(b"\x00") > len(ham) // 4:
        return ham.decode("utf-16-le", "replace").lstrip("﻿")
    for k in ("utf-8", "cp1254"):
        try:
            return ham.decode(k)
        except UnicodeDecodeError:
            continue
    return ham.decode("cp1254", "replace")


def calistir(betik, klasor, girdi=None, ad="is", beklenen=(), salt_okunur=True, sure_siniri=None):
    """betik: .scr metni (yalnız ASCII). girdi: çalışma kökü içindeki DWG ya da None (boş çizim)."""
    a = ayar.oku()
    klasor = yol.calisma_icinde(klasor)
    try:
        betik.encode("ascii")
    except UnicodeEncodeError as e:
        raise AcadHatasi(f"Betik ASCII olmalı (Türkçe karakter \\U+XXXX ile yazılır): {e}")
    if not betik.endswith("\n"):
        betik += "\n"
    scr = klasor / f"{ad}.scr"
    scr.write_text(betik, encoding="ascii", newline="\r\n")

    komut = [str(a["acad_konsol"])]
    if girdi:
        girdi = yol.calisma_icinde(girdi)  # sunucudaki dosya asla doğrudan açılmaz
        komut += ["/i", str(girdi)]
    komut += ["/s", str(scr), "/l", a["acad_dil"]]
    if girdi and salt_okunur:
        komut += ["/readonly"]

    log = klasor / f"{ad}.log"
    sinir = sure_siniri or zaman_asimi_sn(girdi)
    t0 = time.time()
    asim = False
    with open(log, "wb") as lf:
        p = subprocess.Popen(komut, stdout=lf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                             cwd=str(klasor), creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            p.wait(timeout=sinir)
        except subprocess.TimeoutExpired:
            asim = True
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
            p.wait(timeout=30)
    gunluk = gunluk_coz(log.read_bytes())
    eksik = [str(b) for b in beklenen if not Path(b).exists() or Path(b).stat().st_size == 0]
    return Sonuc(tamam=not asim and not eksik, sure=round(time.time() - t0, 1), zaman_asimi=asim,
                 gunluk=gunluk, eksik=eksik, cikis_kodu=p.returncode)


def lisp_yol(p):
    """LISP/komut satırı için ileri eğik çizgili yol."""
    return str(p).replace("\\", "/")
