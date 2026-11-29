"""Koruma kancası testi: kancayı gerçek girdi biçimiyle (stdin JSON) çalıştırır.

Çalıştır: python -X utf8 -m unittest testler.test_hook -v
"""
import json
import subprocess
import sys
import unittest

from cizim import ayar

KANCA = ayar.PROJE_KOKU / ".claude" / "hooks" / "kaynak_koruma.py"
S = r"\\<SUNUCU_IP>"


def karar(arac, **girdi):
    p = subprocess.run([sys.executable, str(KANCA)], capture_output=True,
                       input=json.dumps({"session_id": "test", "tool_name": arac, "tool_input": girdi}).encode("utf-8"))
    if not p.stdout.strip():
        return "izin"
    return json.loads(p.stdout)["hookSpecificOutput"]["permissionDecision"]


@unittest.skipUnless(KANCA.exists(), "koruma kancası (.claude/hooks/kaynak_koruma.py) bu depoda yok")
class KancaTesti(unittest.TestCase):
    def test_sunucuya_yazma_reddedilir(self):
        self.assertEqual(karar("Write", file_path=S + r"\paylasim_1\x.dwg"), "deny")
        self.assertEqual(karar("Edit", file_path="//<SUNUCU_IP>/paylasim_4/a.txt"), "deny")
        self.assertEqual(karar("PowerShell", command=f"Remove-Item '{S}\\paylasim_4\\a.txt'"), "deny")
        self.assertEqual(karar("PowerShell", command=f"Copy-Item x.dwg '{S}\\paylasim_5\\'"), "deny")
        self.assertEqual(karar("Bash", command="cp x.dwg //<SUNUCU_IP>/paylasim_1/"), "deny")
        self.assertEqual(karar("PowerShell", command=f"Set-Location '{S}\\paylasim_1'"), "deny")

    def test_sunucudan_okuma_serbest(self):
        self.assertEqual(karar("Read", file_path=S + r"\paylasim_1\x.dwg"), "izin")
        self.assertEqual(karar("PowerShell", command=f"Get-ChildItem '{S}\\paylasim_1'"), "izin")
        self.assertEqual(karar("PowerShell", command=f'python -X utf8 -m cizim kontrol "{S}\\paylasim_1\\x.dwg"'), "izin")
        self.assertEqual(karar("PowerShell", command=f"Copy-Item '{S}\\paylasim_1\\x.dwg' C:\\OrnekCizim\\is\\"), "izin")

    def test_hassas_paylasimlar_okunmaz(self):
        self.assertEqual(karar("Read", file_path=S + r"\yasak_1\a.xlsx"), "deny")
        self.assertEqual(karar("Glob", pattern="*", path="//<SUNUCU_IP>/yasak_2"), "deny")
        self.assertEqual(karar("Grep", pattern="x", path=S + r"\YASAK_2\alt"), "deny")
        self.assertEqual(karar("PowerShell", command=f"Get-ChildItem '{S}\\yasak_1'"), "deny")

    def test_yasak_sinif_verisi_okunmaz(self):
        kok = str(ayar.PROJE_KOKU)
        self.assertEqual(karar("Read", file_path=kok + r"\onbellek\yasak\abc\meta.json"), "deny")
        self.assertEqual(karar("Read", file_path=kok + r"\cikti\yasak\PRJ-001\x\kirpim\H-001.png"), "deny")
        self.assertEqual(karar("PowerShell", command=r"Get-Content cikti\yasak\x\bulgular.json"), "deny")
        self.assertEqual(karar("Bash", command="cat onbellek/yasak/abc/meta.json"), "deny")
        self.assertEqual(karar("Read", file_path=kok + r"\cikti\acik\genel\x\rapor.html"), "izin")
        self.assertEqual(karar("Read", file_path=kok + r"\cizim\yol.py"), "izin")


if __name__ == "__main__":
    unittest.main(verbosity=2)
