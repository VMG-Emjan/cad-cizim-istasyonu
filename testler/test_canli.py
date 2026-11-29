"""Canlı oturum (F9) testleri.

Hızlı testler AutoCAD istemez:      python -X utf8 -m unittest testler.test_canli -v
Canlı testler AYRI bir AutoCAD örneği başlatır (çalışan örneğe asla bağlanmaz, yalnız kendi başlattığını kapatır);
yalnız CIZIM_CANLI_TEST=1 iken koşar: $env:CIZIM_CANLI_TEST='1'; python -X utf8 -m unittest testler.test_canli -v
"""
import asyncio
import hashlib
import inspect
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as N
from unittest import mock

import pywintypes

from cizim import ayar, gizlilik
from cizim.canli import acad_com as ac
from cizim.canli import sunucu

ARACLAR = {"durum", "secimi_oku", "varlik_sorgula", "tablo_oku", "kontrol_calistir", "bulgu_isaretle", "yakinlastir",
           "oneri_ciz", "blok_ekle", "goruntu_al", "ai_temizle", "geri_al"}
# Yolda Türkçe harf var: blok dosyası buradan eklenir. `_calisma/test` DEĞİL: test_cekirdek bitince onu siler,
# aynı anda koşan canlı testin blok dosyası kaybolur (yaşandı: "Error saving the document").
GECICI = ayar.PROJE_KOKU / "_calisma" / "test_canli"
KLASOR = ayar.calisma_koku() / "_fixture_canli"            # gizlilik.yaml 'OrnekCizim\is\_fixture' deseni → acik
GORUNTU = ayar.PROJE_KOKU / "_calisma" / "canli"           # goruntu_al çıktıları
MESGUL_HATA = pywintypes.com_error(-2147418111, "Call was rejected by callee.", None, None)


def arac_adlari():
    r = sunucu.mcp.list_tools()
    if inspect.isawaitable(r):
        r = asyncio.run(r)
    return {t.name for t in r}


# ---------- sahte AutoCAD (hızlı testler) ----------

def sahte_varlik(h, metin):
    return N(Handle=h, ObjectName="AcDbText", Layer="ORN-YAZI", InsertionPoint=(1.0, 2.0, 0.0), Height=3.0, TextString=metin)


class SahteDizi:
    def __init__(self, ogeler):
        self.ogeler = list(ogeler)

    @property
    def Count(self):
        return len(self.ogeler)

    def Item(self, i):
        if isinstance(i, str):
            raise pywintypes.com_error(-2147352567, "Exception occurred.", (0, "", "Key not found", "", 0, 0), None)
        return self.ogeler[i]


class SahteSecimler(SahteDizi):
    """SelectionSets: Add → süzgeçsiz bütün varlıkları 'seçen' küme; son süzgeç `suzgec`te tutulur."""
    def __init__(self, varliklar):
        super().__init__([])
        self.varliklar, self.suzgec = varliklar, None

    def Add(self, ad):
        k = SahteDizi([])
        k.Select = lambda mod, p1=None, p2=None, kod=None, deger=None: (
            setattr(self, "suzgec", (kod, deger)), setattr(k, "ogeler", list(self.varliklar)))[0]
        k.Delete = lambda: None
        return k


def sahte_oturum(tam_yol):
    """Sahte uygulama + belge. Plot / çizim nesneleri YOK: bir araç onlara uzanırsa AttributeError ile düşer."""
    v = [sahte_varlik("1A", "GİZLİ NOT"), sahte_varlik("1B", "0.50 mm SAC")]
    doc = N(Name="x.dwg", FullName=tam_yol, Path=str(ayar.PROJE_KOKU / "testler" / "fixture"), Saved=True,
            PickfirstSelectionSet=SahteDizi(v), SelectionSets=SahteSecimler(v),
            Layers=SahteDizi([N(Name="GİZLİ-KATMAN", LayerOn=True, Freeze=False, Lock=False, color=7, Linetype="Continuous")]),
            TextStyles=SahteDizi([N(Name="Standard", fontFile="txt", Height=0.0)]),
            DimStyles=SahteDizi([N(Name="Standard")]), Blocks=SahteDizi([N(Name="GİZLİ-BLOK", IsLayout=False, IsXRef=False)]),
            GetVariable=lambda ad: {"TILEMODE": 1, "TEXTSIZE": 2.5}[ad])
    app = N(Documents=N(Count=1), ActiveDocument=doc, Version="sahte", GetAcadState=lambda: N(IsQuiescent=True))
    return app, doc


class HizliTest(unittest.TestCase):
    """AutoCAD gerektirmez."""

    def setUp(self):
        self.gunluk = mock.patch.object(gizlilik, "gunluge_yaz").start()
        self.addCleanup(mock.patch.stopall)
        self.addCleanup(ac.baglayici_ata, None)

    def baglan(self, tam_yol):
        app, doc = sahte_oturum(tam_yol)
        ac.baglayici_ata(lambda: app)
        return doc

    def test_arac_listesi_kaydet_ac_komut_icermez(self):
        adlar = arac_adlari()
        self.assertEqual(adlar, ARACLAR)
        yasak = ("kaydet", "save", "kapat", "close", "open", "dosya", "komut", "command", "lisp", "gonder", "send",
                 "purge", "script", "eval")
        for a in adlar:
            for y in yasak:
                self.assertNotIn(y, a)

    def test_kaynakta_yasak_com_cagrisi_yok(self):
        """Sunucu kaynağı kaydetme / açma / kapatma / komut gönderme / temizleme / AutoCAD başlatma çağrısı içermez."""
        desen = re.compile(r"\.(Save|SaveAs|Close|Quit|Open|SendCommand|PostCommand|PurgeAll|Wblock|Export|Import|"
                           r"LoadArx|LoadDVB|RunMacro|Eval)\s*\(|Documents\s*\.\s*(Add|Open)|DispatchEx|"
                           r"client\.Dispatch\(|\.Active(Layer|Document|Space|Layout|TextStyle|DimStyle)\s*=[^=]")
        for ad in ("acad_com.py", "sunucu.py"):
            metin = (ayar.PROJE_KOKU / "cizim" / "canli" / ad).read_text(encoding="utf-8")
            self.assertEqual(desen.findall(metin), [], ad)
        self.assertIn("GetActiveObject", (ayar.PROJE_KOKU / "cizim" / "canli" / "acad_com.py").read_text(encoding="utf-8"))

    def test_mesgul_cagri_yinelenir_sonra_anlasilir_hata(self):
        kalan = [3]

        def f():
            if kalan[0]:
                kalan[0] -= 1
                raise MESGUL_HATA
            return 42
        once = ac.SAYAC["yineleme"]
        self.assertEqual(ac.dene(f, 5), 42)
        self.assertEqual(ac.SAYAC["yineleme"] - once, 3)

        def hep():
            raise MESGUL_HATA
        t0 = time.monotonic()
        with self.assertRaises(ac.CanliHata) as c:
            ac.dene(hep, 0.4)
        self.assertLess(time.monotonic() - t0, 3)
        self.assertIn("meşgul", str(c.exception))
        with self.assertRaises(pywintypes.com_error):  # meşgul dışındaki hata yinelenmez
            ac.dene(lambda: SahteDizi([]).Item("yok"), 5)

    def test_sarili_ozellik_ve_yontemi_yineler(self):
        class Nesne:
            n = 0

            @property
            def Ad(self):
                Nesne.n += 1
                if Nesne.n < 3:
                    raise MESGUL_HATA
                return "tamam"

            def Topla(self, a, b):
                Nesne.n += 1
                if Nesne.n % 2:
                    raise MESGUL_HATA
                return a + b
        s = ac.Sarili(Nesne())
        self.assertEqual(s.Ad, "tamam")
        self.assertEqual(s.Topla(2, 3), 5)

    def test_adsiz_belge_yasak_sayilir(self):
        doc = self.baglan("")  # FullName boş; Path fixture klasörünü gösterse de sınıfa etki etmez
        self.assertEqual(sunucu._sinif(doc), "yasak")
        self.assertEqual(sunucu.durum.ham()["sinif"], "yasak")
        self.assertFalse(sunucu.durum.ham()["kayitli"])
        self.assertIn("hata", sunucu.kontrol_calistir.ham())

    def test_yasak_belge_yalniz_sayi_dondurur(self):
        self.baglan(r"D:\Projeler\PRJ-099 - ÖRNEK\x.dwg")  # gizlilik.yaml'da eşleşmeyen yol → varsayılan sınıf
        dokum = json.dumps([sunucu.secimi_oku.ham(), sunucu.tablo_oku.ham(), sunucu.goruntu_al.ham([0, 0, 10, 10]),
                            sunucu.varlik_sorgula.ham(katman="GİZLİ-KATMAN", metin="SAC")], ensure_ascii=False)
        s, t, g, v = json.loads(dokum)
        self.assertEqual((s["sinif"], s["adet"]), ("yasak", 2))
        self.assertEqual(t["adet"], {"katmanlar": 1, "yazi_stilleri": 1, "olcu_stilleri": 1, "bloklar": 1})
        self.assertEqual((v["sinif"], v["toplam"]), ("yasak", 2))
        self.assertEqual(set(g), {"sinif", "not"})
        for gizli in ("GİZLİ", "SAC", "1A", "1B", "varliklar", "kayitlar"):
            self.assertNotIn(gizli, dokum)
        self.gunluk.assert_not_called()

    def test_yasak_sorguda_icerik_suzgeci_uygulanmaz(self):
        doc = self.baglan("")
        sunucu.varlik_sorgula.ham(tip="text", katman="GİZLİ-KATMAN", metin="SAC")
        kod, deger = doc.SelectionSets.suzgec
        self.assertEqual((list(kod.value), list(deger.value)), ([410, 0], ["Model", "TEXT"]))  # katman / metin yok

    def test_acik_belge_icerik_dondurur_ve_gunluge_yazar(self):
        self.baglan(str(ayar.PROJE_KOKU / "testler" / "fixture" / "x.dwg"))
        s = sunucu.secimi_oku.ham()
        self.assertEqual((s["sinif"], [k["h"] for k in s["varliklar"]]), ("acik", ["1A", "1B"]))
        self.assertEqual(s["varliklar"][0]["metin"], "GİZLİ NOT")
        v = sunucu.varlik_sorgula.ham(metin="sac")
        self.assertEqual([k["h"] for k in v["varliklar"]], ["1B"])
        self.assertEqual(sunucu.tablo_oku.ham("katmanlar")["katmanlar"]["kayitlar"][0]["ad"], "GİZLİ-KATMAN")
        self.assertEqual(self.gunluk.call_count, 3)
        self.assertTrue(all(c.args[1] == "acik" for c in self.gunluk.call_args_list))

    def test_veri_sinifi_veri_verir_goruntu_vermez(self):
        self.baglan(r"C:\ornek\x.dwg")
        with mock.patch.object(gizlilik, "sinif", return_value="veri"):
            self.assertEqual(len(sunucu.secimi_oku.ham()["varliklar"]), 2)
            g = sunucu.goruntu_al.ham([0, 0, 10, 10])
        self.assertEqual(set(g), {"sinif", "not"})  # sahte belgede plot nesnesi yok: denenseydi hata dönerdi

    def test_blok_adi_yalniz_kutuphaneden(self):
        self.baglan("")
        with mock.patch.object(sunucu, "BLOK_KLASORU", ayar.PROJE_KOKU / "_calisma" / "yok_boyle_klasor"):
            for ad in ("OLMAYAN", r"..\tohum", "C:/x/y", "a.dwg", "", "x" * 90):
                r = sunucu.blok_ekle.ham(ad, [0, 0])
                self.assertIn("hata", r, ad)

    def test_oge_dogrulama_ve_mtext_kacisi(self):
        self.assertEqual(sunucu._mtext("a{b}\\c\nd"), "a\\{b\\}\\\\c\\Pd")
        for kotu in ({"tip": "daire"}, {"tip": "cizgi", "p1": [0, 0]}, {"tip": "cizgi", "p1": [0, float("nan")], "p2": [1, 1]},
                     {"tip": "yazi", "p": [0, 0], "metin": ""}, {"tip": "yazi", "p": [0, 0], "metin": "a", "yukseklik": -1},
                     {"tip": "polyline", "noktalar": [[0, 0]]}, "cizgi"):
            with self.assertRaises(ac.CanliHata):
                sunucu._oge(kotu, 1, 2.5)
        self.assertEqual(sunucu._oge({"tip": "olcu", "p1": [0, 0], "p2": [0, 9], "konum": [5, 5]}, 1, 2.5)["aci"], 90.0)
        self.assertEqual(ac.joker_kacis("A#1.B*"), "A`#1`.B`*")

    def test_mcp_uzerinden_cagri_sahte_belgeyle(self):
        """Araç çağrısı MCP katmanından geçer (iş parçacığı + JSON dökümü); sahte yasak belge yalnız sayı döndürür."""
        try:
            from mcp import Client
        except ImportError:
            self.skipTest("mcp 2.x Client yok")
        self.baglan("")

        async def cagir():
            async with Client(sunucu.mcp) as c:
                return [(await c.call_tool(ad, {})).content[0].text for ad in ("durum", "secimi_oku", "bulgu_isaretle")]
        d, s, b = (json.loads(x) for x in asyncio.run(asyncio.wait_for(cagir(), 60)))
        self.assertEqual((d["bagli"], d["sinif"], s), (True, "yasak", {"sinif": "yasak", "adet": 2, "not": s["not"]}))
        self.assertIn("hata", b)

    @unittest.skipUnless((ayar.PROJE_KOKU / ".mcp.json").exists(), ".mcp.json yok (kur.ps1 bu bilgisayarın yollarıyla üretir)")
    def test_stdio_ile_baslar_ve_araclari_listeler(self):
        """Sunucu `.mcp.json`'daki komutla, proje DIŞINDA bir çalışma dizininden stdio üzerinden açılır; yalnız araç
        listesi istenir (araç çağrılmaz → çalışan AutoCAD'e dokunulmaz)."""
        a = json.loads((ayar.PROJE_KOKU / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["cizim-canli"]
        self.assertEqual(a["args"][-2:], ["-m", "cizim.canli.sunucu"])
        self.assertTrue(Path(a["command"]).exists(), a["command"])
        self.assertEqual(Path(a["env"]["PYTHONPATH"]), ayar.PROJE_KOKU)

        async def listele():
            from mcp import StdioServerParameters
            p = StdioServerParameters(command=a["command"], args=a["args"], cwd=os.environ["TEMP"],
                                      env={**os.environ, **a["env"]})
            try:
                from mcp import Client  # mcp 2.x
            except ImportError:  # mcp 1.x
                from mcp import ClientSession
                from mcp.client.stdio import stdio_client
                async with stdio_client(p) as (r, w), ClientSession(r, w) as s:
                    await s.initialize()
                    return {t.name for t in (await s.list_tools()).tools}
            async with Client(p) as c:
                return {t.name for t in (await c.list_tools()).tools}
        self.assertEqual(asyncio.run(asyncio.wait_for(listele(), 90)), ARACLAR)


# ---------- canlı testler: ayrı AutoCAD örneği ----------

def acad_pidleri():
    c = subprocess.run(["tasklist", "/FI", "IMAGENAME eq acad.exe", "/FO", "CSV", "/NH"], capture_output=True, text=True)
    return {int(s.split(",")[1].strip('"')) for s in c.stdout.splitlines() if s.lower().startswith('"acad.exe"')}


def otomasyon_pidleri():
    """COM'un başlattığı (/Automation) acad.exe süreçleri — çizimcinin elle açtığı AutoCAD bu listede olmaz."""
    c = subprocess.run(["powershell", "-NoProfile", "-Command",
                        "Get-CimInstance Win32_Process -Filter \"Name='acad.exe'\" | "
                        "ForEach-Object { \"$($_.ProcessId)|$($_.CommandLine)\" }"], capture_output=True, text=True)
    return {int(s.split("|")[0]) for s in c.stdout.splitlines() if "|" in s and "/Automation" in s}


def pencere_basliklari(pid):
    import win32gui
    import win32process
    s = []

    def f(h, _):
        if win32process.GetWindowThreadProcessId(h)[1] == pid and win32gui.IsWindowVisible(h):
            s.append(win32gui.GetWindowText(h))
    win32gui.EnumWindows(f, None)
    return s


def sonlandir(pid):
    """Yalnız verilen (kendi başlattığımız) süreci sonlandırır."""
    subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)


def ornek_baslat(sinir_sn=180):
    """AYRI bir AutoCAD örneği başlatır. Döndürür: (ham COM nesnesi, pid, süre sn). Çalışan örneğe bağlanıldıysa
    (pid önceden vardı) hiçbir şey yapmadan hata verir; yarıda kalırsa yalnız kendi başlattığı süreci kapatır."""
    import pythoncom
    import win32com.client
    import win32process
    once = acad_pidleri()
    pythoncom.CoInitialize()
    t0 = time.monotonic()
    pid = None
    try:
        ham = win32com.client.DispatchEx(ayar.oku()["acad_progid"])
        app = ac.uygulama(ham, sinir_sn)
        pid = win32process.GetWindowThreadProcessId(ac.dene(lambda: app.HWND, sinir_sn))[1]
        if pid in once:
            pid = None  # bizim değil: dokunma, kapatma
            raise RuntimeError("DispatchEx zaten çalışan bir AutoCAD'e bağlandı; test durduruldu, o örneğe dokunulmadı.")
        ust = 0
        while ust < 3:  # açılış sırasında aralıklı meşgul olur; art arda üç kez boşta görülene dek bekle
            if time.monotonic() - t0 > sinir_sn:
                raise RuntimeError(f"AutoCAD {sinir_sn} sn içinde hazır olmadı. Görünen pencereler: {pencere_basliklari(pid)}")
            ust = ust + 1 if ac.dene(lambda: app.GetAcadState().IsQuiescent, sinir_sn) else 0
            time.sleep(1)
        return ham, pid, round(time.monotonic() - t0, 1)
    except BaseException:
        for p in ({pid} if pid else (acad_pidleri() - once) & otomasyon_pidleri()):
            sonlandir(p)
        raise


def ornek_kapat(ham, pid):
    """Belgeleri KAYDETMEDEN kapatır, örnekten çıkar; süreç kalırsa yalnız o pid sonlandırılır. Döndürür: süreç gitti mi."""
    try:
        app = ac.uygulama(ham, 30)
        for i in range(app.Documents.Count - 1, -1, -1):
            try:
                app.Documents.Item(i).Close(False)
            except (pywintypes.com_error, ac.CanliHata):
                pass
        app.Quit()
    except (pywintypes.com_error, ac.CanliHata):
        pass
    for _ in range(60):
        if pid not in acad_pidleri():
            return True
        time.sleep(0.5)
    sonlandir(pid)
    time.sleep(2)
    return pid not in acad_pidleri()


def model(doc):
    ms = doc.ModelSpace
    return list(ac.ogeler(ms))


def parmak_izi(v):
    return json.dumps([ac.kayit(v), ac.kutu(v), v.color, v.Linetype], ensure_ascii=False, sort_keys=True)


@unittest.skipUnless(os.environ.get("CIZIM_CANLI_TEST") == "1", "CIZIM_CANLI_TEST=1 değil (AutoCAD başlatan testler)")
class CanliTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Sınıf temizlikleri ters sırayla ve setUpClass yarıda kalsa da koşar: önce AutoCAD, sonra dosyalar, sonra yamalar
        yamalar = [mock.patch.object(gizlilik, "gunluge_yaz"), mock.patch.object(ac, "bekleme_sn", lambda: 30.0),
                   mock.patch.object(sunucu, "BLOK_KLASORU", GECICI / "bloklar")]
        for y in yamalar:
            cls.addClassCleanup(y.stop)
        cls.gunluk = yamalar[0].start()
        for y in yamalar[1:]:
            y.start()
        for k in (GECICI, KLASOR):
            shutil.rmtree(k, ignore_errors=True)
        cls.onceki_goruntuler = set(GORUNTU.glob("goruntu-*.png"))
        cls.addClassCleanup(cls.dosyalari_topla)
        (GECICI / "bloklar").mkdir(parents=True)
        KLASOR.mkdir(parents=True)
        cls.dosya = KLASOR / "canli_tohum.dwg"
        cls.ham, cls.pid, cls.acilis = ornek_baslat()
        cls.addClassCleanup(cls.ornegi_kapat)
        ac.baglayici_ata(lambda: cls.ham)
        cls.app = app = ac.uygulama(cls.ham)
        cls.gorunmez = not app.Visible
        print(f"\n[canlı] AutoCAD pid={cls.pid}, açılış {cls.acilis} sn, görünmez={cls.gorunmez}", file=sys.stderr)
        # Test bloğu ve kayıtlı test çizimi: testin KENDİ dosyaları (sunucu araçları kaydetmez; bunu test yapar)
        bd = app.Documents.Add()
        bd.ModelSpace.AddCircle(ac.nokta(0, 0, 0), 5.0)
        bd.SaveAs(str(GECICI / "bloklar" / "TESTBLOK.dwg"))
        bd.Close(False)
        cls.kayitli = kd = app.Documents.Add()
        ms = kd.ModelSpace
        for ad in ("ORN-AKSESUAR", "ORN-OLCU", "ORN-YAZI"):
            kd.Layers.Add(ad)

        def ciz(v, katman):
            v.Layer = katman
            return v.Handle
        for i in range(6):
            ciz(ms.AddLine(ac.nokta(i * 20, 200, 0), ac.nokta(i * 20 + 10, 200, 0)), "ORN-AKSESUAR")
        cls.h = {"kopya_1": ciz(ms.AddLine(ac.nokta(170, 0, 0), ac.nokta(170, 40, 0)), "ORN-AKSESUAR"),
                 "kopya_2": ciz(ms.AddLine(ac.nokta(170, 0, 0), ac.nokta(170, 40, 0)), "ORN-AKSESUAR"),
                 "sifir": ciz(ms.AddLine(ac.nokta(150, 0, 0), ac.nokta(150, 40, 0)), "0")}
        olcu = ms.AddDimRotated(ac.nokta(0, 0, 0), ac.nokta(100, 0, 0), ac.nokta(50, 20, 0), 0.0)
        olcu.TextOverride = "150"
        cls.h["olcu"] = ciz(olcu, "ORN-OLCU")
        cls.h["yazi"] = ciz(ms.AddText("MAHYA DETAYI ÖLÇEK 1/5", ac.nokta(0, 60, 0), 5.0), "ORN-YAZI")
        cls.h["not"] = ciz(ms.AddMText(ac.nokta(120, -40, 0), 80.0, "0.50 mm GALVANİZ SAC"), "ORN-YAZI")
        kd.SaveAs(str(cls.dosya))
        cls.dosya_izi = (cls.dosya.stat().st_size, cls.dosya.stat().st_mtime_ns)
        cls.kayitli_izler = {v.Handle: parmak_izi(v) for v in model(kd)}
        # Adsız (hiç kaydedilmemiş) belge + çizimciye ait sayılan üç varlık
        cls.adsiz = ad = app.Documents.Add()
        ad.Layers.Add("KULLANICI")
        ms = ad.ModelSpace
        ms.AddLine(ac.nokta(0, 0, 0), ac.nokta(50, 0, 0))
        ms.AddCircle(ac.nokta(200, 200, 0), 25.0)
        ms.AddText("ÇİZİMCİ NOTU", ac.nokta(0, 30, 0), 3.5).Layer = "KULLANICI"
        cls.adsiz_izler = {v.Handle: parmak_izi(v) for v in model(ad)}
        cls.gunluk.reset_mock()

    @classmethod
    def ornegi_kapat(cls):
        ac.baglayici_ata(None)
        gitti = ornek_kapat(cls.ham, cls.pid)
        print(f"[canlı] AutoCAD pid={cls.pid} kapandı: {gitti}", file=sys.stderr)
        assert gitti, f"AutoCAD süreci kapanmadı: pid={cls.pid}"

    @classmethod
    def dosyalari_topla(cls):
        """Testin ürettiği çıktı / önbellek / çalışma kopyaları (her koşuda farklı sha1) ve geçici klasörler."""
        if cls.dosya.exists():
            sha = hashlib.sha1(cls.dosya.read_bytes()).hexdigest()
            for k in [ayar.calisma_koku() / sha, ayar.PROJE_KOKU / "onbellek" / "acik" / sha,
                      *(ayar.PROJE_KOKU / "cikti" / "acik" / "genel").glob(f"canli-tohum-{sha[:8]}")]:
                shutil.rmtree(k, ignore_errors=True)
        for k in (GECICI, KLASOR):
            shutil.rmtree(k, ignore_errors=True)
        for p in set(GORUNTU.glob("goruntu-*.png")) - cls.onceki_goruntuler:  # yalnız bu koşunun görüntüleri
            p.unlink(missing_ok=True)

    def etkin(self, doc):
        doc.Activate()
        self.assertEqual(self.app.ActiveDocument.Name, doc.Name)
        return doc

    def ai_ayrimi(self, doc, izler):
        """Model alanını ayırır; AI olmayanların tam olarak önceki varlıklar olduğunu ve değişmediğini doğrular.
        Döndürür: AI varlıkları [(varlık, etiket, grup)]."""
        ai, diger = [], {}
        for v in model(doc):
            e = ac.ai_etiketi(v)
            if e:
                ai.append((v, e[0], e[1]))
            else:
                diger[v.Handle] = parmak_izi(v)
        self.assertEqual(diger, izler, "sunucunun üretmediği varlıklar değişti / silindi / çoğaldı")
        return ai

    # --- adsız belge: sınıf yasak ---

    def test_01_durum_adsiz_belge(self):
        self.etkin(self.adsiz)
        d = sunucu.durum.ham()
        self.assertEqual((d["bagli"], d["kayitli"], d["sinif"], d["alan"]), (True, False, "yasak", "model"))
        self.assertEqual(d["belge"], self.adsiz.Name)
        self.assertTrue(d["kaydedilmemis_degisiklik"])
        self.assertIn("hata", sunucu.kontrol_calistir.ham())  # kaydedilmemiş belge denetlenemez
        self.assertIn("hata", sunucu.bulgu_isaretle.ham())

    def test_02_yasak_belge_yalniz_sayi(self):
        self.etkin(self.adsiz)
        v, vt = sunucu.varlik_sorgula.ham(), sunucu.varlik_sorgula.ham(tip="LINE", metin="NOTU", katman="KULLANICI")
        dokum = json.dumps([sunucu.secimi_oku.ham(), v, vt, sunucu.tablo_oku.ham(), sunucu.goruntu_al.ham([0, 0, 100, 100])],
                           ensure_ascii=False)
        self.assertEqual((v["sinif"], v["toplam"], vt["toplam"]), ("yasak", 3, 1))
        for gizli in ("ÇİZİMCİ", "KULLANICI", "varliklar", "kayitlar", "dosya"):
            self.assertNotIn(gizli, dokum)
        self.gunluk.assert_not_called()

    def test_03_oneri_ciz_yalniz_ai_katmaninda_ve_etiketli(self):
        doc = self.etkin(self.adsiz)
        r = sunucu.oneri_ciz.ham([
            {"tip": "cizgi", "p1": [0, 10], "p2": [100, 10]},
            {"tip": "polyline", "noktalar": [[0, 0], [10, 0], [10, 10]], "kapali": True},
            {"tip": "yazi", "p": [0, 50], "metin": "ÖNERİ: damlalık eklenmeli", "yukseklik": 4},
            {"tip": "not", "p": [60, 60], "metin": "iki\nsatır {not}", "yukseklik": 3},
            {"tip": "not", "p": [80, 80], "ok": [50, 0], "metin": "lider notu", "yukseklik": 3},
            {"tip": "olcu", "p1": [0, 0], "p2": [50, 0], "konum": [25, -15]}])
        self.assertEqual(r.get("cizilen"), 6, r)
        ai = self.ai_ayrimi(doc, self.adsiz_izler)
        self.assertEqual(sorted(v.Handle for v, _, _ in ai), sorted(r["handle"]))
        self.assertEqual({v.Layer for v, _, _ in ai}, {ac.KATMAN_ONERI})
        self.assertEqual({(e, g) for _, e, g in ai}, {("oneri", r["grup"])})
        self.assertEqual({ac.tip_adi(v.ObjectName) for v, _, _ in ai}, {"LINE", "LWPOLYLINE", "TEXT", "MTEXT", "MULTILEADER", "DIMENSION"})
        self.assertEqual(doc.ActiveLayer.Name, "0")  # geçerli katman değişmedi
        self.assertIn("hata", sunucu.oneri_ciz.ham([{"tip": "cizgi", "p1": [0, 0], "p2": [1, 1]}, {"tip": "bilinmeyen"}]))
        self.assertEqual(len(self.ai_ayrimi(doc, self.adsiz_izler)), 6)  # geçersiz çağrı hiçbir şey çizmedi

    def test_04_geri_al_varlik_sayisini_geri_getirir(self):
        doc = self.etkin(self.adsiz)
        n = doc.ModelSpace.Count
        r = sunucu.oneri_ciz.ham([{"tip": "cizgi", "p1": [0, 0], "p2": [5, 5]}, {"tip": "yazi", "p": [1, 1], "metin": "x", "yukseklik": 2}])
        self.assertEqual(doc.ModelSpace.Count, n + 2)
        g = sunucu.geri_al.ham()
        self.assertEqual((g["silinen"], g["grup"]), (2, r["grup"]))
        self.assertEqual(doc.ModelSpace.Count, n)
        self.assertEqual(len(self.ai_ayrimi(doc, self.adsiz_izler)), 6)  # önceki grup ve çizimcinin varlıkları duruyor

    def test_05_blok_ekle(self):
        doc = self.etkin(self.adsiz)
        n = doc.ModelSpace.Count
        for ad in ("OLMAYAN_BLOK", r"..\..\tohum", str(self.dosya)):
            self.assertIn("hata", sunucu.blok_ekle.ham(ad, [0, 0]), ad)
        self.assertEqual(doc.ModelSpace.Count, n)
        r = sunucu.blok_ekle.ham("testblok", [300, 0], 2.0, 90)
        self.assertEqual(r.get("eklenen"), "TESTBLOK", r)
        v = doc.HandleToObject(r["handle"])
        self.assertEqual((v.ObjectName, v.Layer, ac.ai_etiketi(v)), ("AcDbBlockReference", ac.KATMAN_ONERI, ("blok:TESTBLOK", r["grup"])))
        r2 = sunucu.blok_ekle.ham("TESTBLOK", [340, 0])  # tanım artık çizimde: ezilmez, o kullanılır
        self.assertIn("not", r2)
        self.assertEqual(len(self.ai_ayrimi(doc, self.adsiz_izler)), 8)

    def test_06_yakinlastir(self):
        doc = self.etkin(self.adsiz)
        daire = next(v for v in model(doc) if v.ObjectName == "AcDbCircle")
        r = sunucu.yakinlastir.ham(handle=daire.Handle)
        self.assertEqual(r, {"tamam": True})  # yasak belgede kutu dönmez
        m = doc.GetVariable("VIEWCTR")
        self.assertAlmostEqual(m[0], 200, delta=1)
        self.assertAlmostEqual(m[1], 200, delta=1)
        self.assertAlmostEqual(doc.GetVariable("VIEWSIZE"), 50 * 1.3, delta=30)
        self.assertEqual(sunucu.yakinlastir.ham(kutu=[0, 0, 100, 40]), {"tamam": True})
        self.assertAlmostEqual(doc.GetVariable("VIEWCTR")[0], 50, delta=1)
        self.assertIn("hata", sunucu.yakinlastir.ham(handle="FFFFF1"))
        self.assertIn("hata", sunucu.yakinlastir.ham(handle="(command)"))
        self.ai_ayrimi(doc, self.adsiz_izler)

    def test_07_kilitli_gecerli_katmanda_yazilmaz(self):
        doc = self.etkin(self.adsiz)
        n, k = doc.ModelSpace.Count, doc.Layers.Item("KULLANICI")
        doc.ActiveLayer = k  # testin kendi belgesinde, test eliyle
        k.Lock = True
        try:
            self.assertIn("kilitli", sunucu.oneri_ciz.ham([{"tip": "cizgi", "p1": [0, 0], "p2": [1, 1]}]).get("hata", ""))
            self.assertEqual(doc.ModelSpace.Count, n)
            self.assertEqual(doc.ActiveLayer.Name, "KULLANICI")
        finally:
            k.Lock = False
            doc.ActiveLayer = doc.Layers.Item("0")

    def test_08_ai_temizle_yalniz_ai_varliklarini_siler(self):
        doc = self.etkin(self.adsiz)
        self.assertEqual(len(self.ai_ayrimi(doc, self.adsiz_izler)), 8)
        self.assertEqual(sunucu.ai_temizle.ham("hata"), {"silinen": 0})
        self.assertEqual(sunucu.ai_temizle.ham(), {"silinen": 8})
        self.assertEqual(self.ai_ayrimi(doc, self.adsiz_izler), [])
        self.assertEqual(doc.ModelSpace.Count, 3)
        self.assertEqual(sunucu.geri_al.ham()["silinen"], 0)

    # --- kayıtlı belge: sınıf acik ---

    def test_10_acik_belge_icerik_ve_gunluk(self):
        doc = self.etkin(self.kayitli)
        self.gunluk.reset_mock()
        d = sunucu.durum.ham()
        self.assertEqual((d["kayitli"], d["sinif"], d["kaydedilmemis_degisiklik"]), (True, "acik", False))
        v = sunucu.varlik_sorgula.ham(tip="dimension")
        self.assertEqual([(k["h"], k["tip"], k["olcum"], k["metin"]) for k in v["varliklar"]], [(self.h["olcu"], "DIMENSION", 100.0, "150")])
        v = sunucu.varlik_sorgula.ham(metin="galvan")
        self.assertEqual([(k["h"], k["k"]) for k in v["varliklar"]], [(self.h["not"], "ORN-YAZI")])
        v = sunucu.varlik_sorgula.ham(katman="ORN-AKSESUAR", kutu=[160, -5, 180, 45])
        self.assertEqual(sorted(k["h"] for k in v["varliklar"]), sorted([self.h["kopya_1"], self.h["kopya_2"]]))
        s1, s2 = sunucu.varlik_sorgula.ham(tip="LINE", sinir=4), sunucu.varlik_sorgula.ham(tip="LINE", baslangic=4, sinir=200)
        self.assertEqual((s1["toplam"], s1["donen"], s1["devam"], s2["donen"], s2["devam"]), (9, 4, 4, 5, None))
        self.assertEqual(len({k["h"] for k in s1["varliklar"] + s2["varliklar"]}), 9)
        t = sunucu.tablo_oku.ham()
        self.assertTrue({"0", "ORN-AKSESUAR", "ORN-OLCU", "ORN-YAZI"} <= {k["ad"] for k in t["katmanlar"]["kayitlar"]})
        self.assertIn("Standard", t["olcu_stilleri"]["kayitlar"])
        self.assertEqual(sunucu.secimi_oku.ham()["adet"], 0)
        self.assertEqual(self.gunluk.call_count, 6)  # içerik dönen altı çağrı (boş seçim ve durum günlüğe yazılmaz)
        self.assertTrue(all(c.args[0] == str(self.dosya) and c.args[1] == "acik" for c in self.gunluk.call_args_list))
        self.assertTrue(doc.Saved)  # okuma araçları belgeyi değiştirmedi

    def test_11_kontrol_ve_bulgu_isaretle(self):
        doc = self.etkin(self.kayitli)
        metin = sunucu.kontrol_calistir.ham()
        self.assertIsInstance(metin, str, metin)
        self.assertIn("Sınıf: acik", metin)
        self.assertIn("kaydedilmemiş değişiklik yok", metin)
        for kural in ("OLC-001", "GEO-002", "KAT-001"):
            self.assertIn(kural, metin)
        r = sunucu.bulgu_isaretle.ham()
        self.assertGreaterEqual(r.get("isaretlenen", 0), 3, r)
        ai = self.ai_ayrimi(doc, self.kayitli_izler)
        self.assertEqual(len(ai), 2 * r["isaretlenen"])  # bulut + etiket
        self.assertEqual({v.Layer for v, _, _ in ai}, {ac.KATMAN_HATA})
        self.assertEqual({g for _, _, g in ai}, {r["grup"]})
        self.assertTrue(all(re.fullmatch(r"H-\d{3}", e) for _, e, _ in ai))
        self.assertEqual({ac.tip_adi(v.ObjectName) for v, _, _ in ai}, {"LWPOLYLINE", "MTEXT"})
        for v, _, _ in ai:
            c = v.TrueColor
            self.assertEqual((c.Red, c.Green, c.Blue), (255, 0, 0))
        r2 = sunucu.bulgu_isaretle.ham()  # yinelenince eskiler yenilenir, çoğalmaz
        self.assertEqual((r2["isaretlenen"], r2["yenilenen_eski_isaret"]), (r["isaretlenen"], len(ai)))
        self.assertEqual(len(self.ai_ayrimi(doc, self.kayitli_izler)), len(ai))
        self.assertFalse(doc.Saved)
        self.assertIn("UYARI: Belgede KAYDEDİLMEMİŞ", sunucu.kontrol_calistir.ham())
        self.assertEqual(sunucu.geri_al.ham()["silinen"], len(ai))
        self.assertEqual(self.ai_ayrimi(doc, self.kayitli_izler), [])

    def test_12_goruntu_al(self):
        doc = self.etkin(self.kayitli)
        ly = doc.ModelSpace.Layout
        ozet = lambda: (ly.ConfigName, ly.CanonicalMediaName, ly.PlotType, ly.StandardScale, ly.UseStandardScale, ly.CenterPlot,
                        ly.PlotRotation, ly.StyleSheet, ly.GetWindowToPlot(), ly.GetCustomScale(), ly.PlotOrigin,
                        doc.PlotConfigurations.Count, doc.GetVariable("BACKGROUNDPLOT"))
        once = ozet()
        self.gunluk.reset_mock()
        r = sunucu.goruntu_al.ham([-20, -60, 200, 220])
        self.assertIsInstance(r, tuple, r)
        bilgi, gorsel = r
        png = Path(bilgi["dosya"])
        self.assertTrue(png.exists() and png.stat().st_size > 2000, png)
        self.assertEqual(png.parent, GORUNTU)
        self.assertEqual(ozet(), once)  # plot ayarları aynen geri yüklendi
        self.assertEqual(self.gunluk.call_count, 1)
        self.assertEqual(list((ayar.calisma_koku() / "_canli").glob("*.pdf")), [])
        with mock.patch.object(gizlilik, "sinif", return_value="veri"):  # veri sınıfı: veri var, görüntü yok
            self.assertEqual(set(sunucu.goruntu_al.ham([0, 0, 10, 10])), {"sinif", "not"})
            self.assertEqual(sunucu.varlik_sorgula.ham(tip="TEXT")["donen"], 1)
        self.ai_ayrimi(doc, self.kayitli_izler)

    def test_13_tek_geri_alma_grubu(self):
        """Bir yazma çağrısı AutoCAD'in geri alma yığınında TEK adımdır (testin kendi örneğinde tek U ile sınanır)."""
        doc = self.etkin(self.adsiz)
        n = doc.ModelSpace.Count
        sunucu.oneri_ciz.ham([{"tip": "cizgi", "p1": [i, 0], "p2": [i, 9]} for i in range(5)])
        self.assertEqual(doc.ModelSpace.Count, n + 5)
        doc.SendCommand("_.U ")  # yalnız TEST gönderir; sunucuda komut gönderen kod yoktur
        self.assertEqual(doc.ModelSpace.Count, n)
        self.ai_ayrimi(doc, self.adsiz_izler)

    def test_14_mcp_uzerinden_gercek_cagri(self):
        """Uçtan uca: MCP istemcisi → araç (sunucunun iş parçacığında) → COM → AutoCAD. Üretimde bağlayıcı her
        çağrıda kendi iş parçacığında GetActiveObject yapar; burada test örneği o iş parçacığına taşınır."""
        try:
            from mcp import Client
        except ImportError:
            self.skipTest("mcp 2.x Client yok")
        import pythoncom
        import win32com.client.dynamic
        doc = self.etkin(self.kayitli)
        n = doc.ModelSpace.Count
        cizgi = [{"tip": "cizgi", "p1": [0, -10], "p2": [30, -10]}]
        cagrilar = [("durum", {}), ("varlik_sorgula", {"tip": "DIMENSION"}), ("oneri_ciz", {"ogeler": cizgi}),
                    ("goruntu_al", {"kutu": [-20, -60, 200, 220], "uzun_kenar": 400}), ("geri_al", {})]
        akislar = [pythoncom.CoMarshalInterThreadInterfaceInStream(pythoncom.IID_IDispatch, self.ham._oleobj_)
                   for _ in cagrilar]

        def baglayici():
            pythoncom.CoInitialize()
            return win32com.client.dynamic.Dispatch(
                pythoncom.CoGetInterfaceAndReleaseStream(akislar.pop(), pythoncom.IID_IDispatch))

        async def cagir():
            async with Client(sunucu.mcp) as c:
                return [(await c.call_tool(ad, girdi)).content for ad, girdi in cagrilar]
        ac.baglayici_ata(baglayici)
        try:
            d, v, o, g, a = asyncio.run(asyncio.wait_for(cagir(), 120))
        finally:
            ac.baglayici_ata(lambda: self.ham)
        self.assertEqual(json.loads(d[0].text)["belge"], "canli_tohum.dwg")
        self.assertEqual(json.loads(v[0].text)["varliklar"][0]["h"], self.h["olcu"])
        self.assertEqual(json.loads(o[0].text)["cizilen"], 1)
        self.assertEqual([x.type for x in g], ["text", "image"])
        self.assertGreater(len(g[1].data), 1000)
        self.assertEqual(json.loads(a[0].text)["silinen"], 1)
        self.assertEqual(doc.ModelSpace.Count, n)
        self.ai_ayrimi(doc, self.kayitli_izler)

    def test_99_hicbir_arac_belgeyi_kaydetmedi(self):
        self.assertEqual(ac.belge_yolu(self.adsiz), "")  # adsız belge hâlâ adsız: dosyası yok
        self.assertFalse(self.adsiz.Saved)
        self.assertFalse((Path(self.adsiz.Path) / self.adsiz.Name).exists())
        s = self.dosya.stat()
        self.assertEqual((s.st_size, s.st_mtime_ns), self.dosya_izi)  # kayıtlı belgenin dosyası ilk hâliyle duruyor
        self.assertEqual(sorted(p.name for p in KLASOR.iterdir() if p.suffix.lower() in (".dwg", ".bak")), ["canli_tohum.dwg"])
        self.assertEqual(self.app.Documents.Count, 3)  # Drawing1 + kayıtlı + adsız: araçlar belge açmadı / kapatmadı


if __name__ == "__main__":
    unittest.main(verbosity=2)
