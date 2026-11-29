"""Çekirdek testler. Çalıştır: python -X utf8 -m unittest testler.test_cekirdek -v

Birim testleri AutoCAD gerektirmez (ezdxf ile üretilen küçük DXF'ler). TohumTesti AutoCAD konsolu
ve testler/fixture/tohum.dwg ister (python -X utf8 -m testler.fixture_uret); yoksa atlanır.
"""
import json
import os
import shutil
import unittest

import ezdxf

from cizim import ayar, gizlilik, yol
from cizim.acad import calistir as acad
from cizim.cikarim import dxf_oku
from cizim.kural import genel, motor

GECICI = ayar.PROJE_KOKU / "_calisma" / "test"
STANDART = GECICI / "standartlar"
STANDART.mkdir(parents=True, exist_ok=True)
os.environ["CIZIM_STANDART"] = str(STANDART)  # testler onaylı gerçek kurallardan etkilenmesin
FIXTURE = ayar.PROJE_KOKU / "testler" / "fixture"


def dxf_uret(ad, ciz):
    GECICI.mkdir(parents=True, exist_ok=True)
    doc = ezdxf.new("R2018", setup=True)
    doc.header["$INSUNITS"] = 4
    for k in ("ORN-AKSESUAR", "ORN-OLCU", "ORN-YAZI"):
        doc.layers.add(k)
    msp = doc.modelspace()
    # Uzak geometri denetimi en az 5 varlık ister; her çizimde ortak, hatasız bir zemin
    for i in range(6):
        msp.add_line((i * 20, 200), (i * 20 + 10, 200), dxfattribs={"layer": "ORN-AKSESUAR"})
    ciz(doc, msp)
    hedef = GECICI / f"{ad}.dxf"
    doc.saveas(hedef)
    return dxf_oku.cikar(hedef)


def kurallar(veri):
    return sorted(b["kural"] for b in motor.denetle(veri)["bulgular"] if b["sonuc"] == "aykiri")


class BirimTesti(unittest.TestCase):
    def test_temiz_cizim_bulgu_vermez(self):
        def ciz(doc, msp):
            msp.add_line((0, 0), (100, 0), dxfattribs={"layer": "ORN-AKSESUAR"})
            msp.add_linear_dim(base=(50, 20), p1=(0, 0), p2=(100, 0), dimstyle="Standard", dxfattribs={"layer": "ORN-OLCU"}).render()
            msp.add_linear_dim(base=(50, 40), p1=(0, 0), p2=(100, 0), dimstyle="Standard", text="<> mm", dxfattribs={"layer": "ORN-OLCU"}).render()
            msp.add_lwpolyline([(0, 60), (50, 60), (50, 90), (0, 90)], close=True, dxfattribs={"layer": "ORN-AKSESUAR"})
            msp.add_text("MAHYA DETAYI", height=5, dxfattribs={"layer": "ORN-YAZI", "style": "Standard"}).set_placement((0, 100))
        self.assertEqual(kurallar(dxf_uret("temiz", ciz)), [])

    def test_sayisal_override(self):
        def ciz(doc, msp):
            msp.add_linear_dim(base=(50, 20), p1=(0, 0), p2=(100, 0), dimstyle="Standard", text="150", dxfattribs={"layer": "ORN-OLCU"}).render()
        veri = dxf_uret("override", ciz)
        o = veri["varliklar"]["olculer"][0]
        self.assertEqual((o["override"], o["olcum_olcekli"], o["sapma"]), ("sayisal", 100.0, 50.0))
        self.assertEqual(kurallar(veri), ["OLC-001"])

    def test_override_tolerans_icinde(self):
        def ciz(doc, msp):
            msp.add_linear_dim(base=(50, 20), p1=(0, 0), p2=(100.2, 0), dimstyle="Standard", text="100", dxfattribs={"layer": "ORN-OLCU"}).render()
        self.assertEqual(kurallar(dxf_uret("tolerans", ciz)), [])

    def test_dimlfac_olcege_katilir(self):
        def ciz(doc, msp):
            doc.dimstyles.duplicate_entry("Standard", "ORN-D5").dxf.dimlfac = 0.2
            msp.add_linear_dim(base=(250, 20), p1=(0, 0), p2=(500, 0), dimstyle="ORN-D5", text="100",
                               dxfattribs={"layer": "ORN-OLCU"}).render()
        veri = dxf_uret("dimlfac", ciz)
        o = veri["varliklar"]["olculer"][0]
        self.assertEqual((o["olcum_ham"], o["olcum_olcekli"]), (500.0, 100.0))
        self.assertEqual(kurallar(veri), [])

    def test_katman_ve_geometri(self):
        def ciz(doc, msp):
            msp.add_line((0, 0), (0, 40))  # 0 katmanı
            msp.add_line((10, 0), (10, 40), dxfattribs={"layer": "ORN-AKSESUAR"})
            msp.add_line((10, 40), (10, 0), dxfattribs={"layer": "ORN-AKSESUAR"})  # ters yönlü kopya
            msp.add_lwpolyline([(20, 0), (80, 0), (80, 40), (20, 40), (20, 0.05)], dxfattribs={"layer": "ORN-AKSESUAR"})
            msp.add_line((1e7, 1e7), (1e7 + 100, 1e7), dxfattribs={"layer": "ORN-AKSESUAR"})
        self.assertEqual(kurallar(dxf_uret("geometri", ciz)), ["GEO-001", "GEO-002", "GEO-003", "KAT-001"])

    def test_cok_bulgu_ozetlenir(self):
        n = genel.AZAMI + 15

        def ciz(doc, msp):
            for i in range(n):
                msp.add_line((i, 0), (i, 5))  # 0 katmanı: eşik aşılınca tek özet satırı
                for _ in range(2):  # kopya çiftleri: AZAMI kadarı tek tek, kalanı özet
                    msp.add_line((i, 20), (i, 25), dxfattribs={"layer": "ORN-AKSESUAR"})
        sonuc = motor.denetle(dxf_uret("cok", ciz))
        say = lambda kural: len([b for b in sonuc["bulgular"] if b["kural"] == kural])
        self.assertEqual((say("KAT-001"), say("GEO-002")), (1, genel.AZAMI + 1))
        self.assertEqual(sonuc["ozet"]["kural"], {"KAT-001": n, "GEO-002": n})
        self.assertEqual(sonuc["ozet"]["toplam"], 2 * n)

    def test_turkce_metin(self):
        def ciz(doc, msp):
            msp.add_text("ÖLÇEK ğüşıöç ĞÜŞİÖÇ", height=3, dxfattribs={"layer": "ORN-YAZI"}).set_placement((0, 0))
        veri = dxf_uret("turkce", ciz)
        self.assertEqual(veri["varliklar"]["metinler"][0]["icerik_duz"], "ÖLÇEK ğüşıöç ĞÜŞİÖÇ")


class BolutTesti(unittest.TestCase):
    def test_uc_detay_ayrilir_ve_adlandirilir(self):
        from cizim import bolut
        basliklar = ["MAHYA DETAYI ÖLÇEK 1/5", "SAÇAK DETAYI", "DETAY 3"]

        def ciz(doc, msp):
            for n, baslik in enumerate(basliklar):
                x = n * 900
                for i in range(10):
                    msp.add_line((x + i * 20, 0), (x + i * 20 + 15, 60), dxfattribs={"layer": "ORN-AKSESUAR"})
                msp.add_linear_dim(base=(x + 100, 90), p1=(x, 60), p2=(x + 195, 60), dimstyle="Standard",
                                   dxfattribs={"layer": "ORN-OLCU"}).render()
                msp.add_text("0.50 mm GALVANİZ SAC", height=3, dxfattribs={"layer": "ORN-YAZI"}).set_placement((x + 20, 70))
                msp.add_text(baslik, height=8, dxfattribs={"layer": "ORN-YAZI"}).set_placement((x, -25))
        d = bolut.detaylar(dxf_uret("bolut", ciz))
        self.assertEqual([x["baslik"] for x in d], basliklar)
        self.assertEqual([x["tip"] for x in d], ["mahya", "sacak", None])
        self.assertEqual([x["olcek"] for x in d], [5, None, None])
        self.assertEqual([len(x["uyeler"]["olculer"]) for x in d], [1, 1, 1])

    def test_detay_tipi_sozlugu(self):
        from cizim.bolut import detay_tipi
        for baslik, tip in (("ÇATI MAHYA DETAYI", "mahya"), ("Dere Oluğu Kesiti", "dere"), ("PARAPET HARPUŞTA DETAYI", "parapet"),
                            ("İÇ KÖŞE AKSESUARI", "kose"), ("SANDVİÇ PANEL BİRLEŞİM", "panel"), ("A-A KESİTİ", None)):
            self.assertEqual(detay_tipi(baslik), tip, baslik)


class OnayTesti(unittest.TestCase):
    """Madencilik -> Onay Listesi -> doldurma -> onaylı kural -> denetim zinciri (yapay özetlerle)."""

    def setUp(self):
        for f in STANDART.glob("*.yaml"):
            f.unlink()

    tearDown = setUp

    def _detay(self, sac, bini):
        def ciz(doc, msp):
            for i in range(10):
                msp.add_line((i * 20, 0), (i * 20 + 15, 60), dxfattribs={"layer": "ORN-AKSESUAR"})
            msp.add_linear_dim(base=(100, 95), p1=(0, 60), p2=(bini, 60), dimstyle="Standard",
                               dxfattribs={"layer": "ORN-OLCU"}).render()
            msp.add_text(f"{sac} mm GALVANİZ SAC", height=3, dxfattribs={"layer": "ORN-YAZI"}).set_placement((20, 75))
            msp.add_text("MAHYA DETAYI", height=8, dxfattribs={"layer": "ORN-YAZI"}).set_placement((0, -25))
        return dxf_uret(f"onay_{sac}_{bini}".replace(".", "_"), ciz)

    def test_zincir(self):
        from openpyxl import load_workbook
        from cizim import maden, onay
        ozetler = []
        for i in range(5):  # beş "proje": dördünde 0.50 mm / 150, birinde 0.60 mm / 150
            o = maden.dosya_ozeti(self._detay("0.60" if i == 4 else "0.50", 150))
            o["proje"] = f"PRJ2{i}-01"
            ozetler.append(o)
        T = maden.topla(ozetler)
        sac = next(s for s in T["not"] if s["sablon"] == "# mm galvaniz sac")
        self.assertEqual((sac["n_proje"], sac["degerler"][0]), (5, [[0.5], 4]))
        bini = next(s for s in T["sabit_olcu"] if s["tip"] == "mahya" and s["deger"] == 150.0)
        self.assertEqual((bini["n_proje"], bini["yon"], bini["yakin_not"][0][0]), (5, "yatay", "# mm galvaniz sac"))

        bos = {"cift": 0, "karsilastirilan": 0, "olcu_degisen_proje": 0, "hacim": [], "kural": [], "not": [], "override": [], "katman_tasima": []}
        xlsx = onay.yaz(T, bos, {"n_proje": 0, "miras_ortanca": None, "miras_dosya": 0, "not": []}, hedef=GECICI / "onay.xlsx")
        wb = load_workbook(xlsx)

        def karar(sayfa, kosul, deger, **ek):
            ws = wb[sayfa]
            b = [h.value for h in ws[2]]
            for satir in ws.iter_rows(min_row=3):
                if kosul(dict(zip(b, [h.value for h in satir]))):
                    satir[b.index("Karar")].value = deger
                    for alan, v in ek.items():
                        satir[b.index(alan)].value = v
        karar("Notlar", lambda s: s["Not şablonu"] == "# mm galvaniz sac", "Onay")
        karar("Sabit Ölçüler", lambda s: s["Değer"] == 150, "Onay", **{"Bu ölçü nedir": "Mahya bini payı"})
        karar("Katmanlar", lambda s: s["Katman"] in ("ORN-AKSESUAR", "ORN-OLCU", "ORN-YAZI"), "Onay")
        karar("Sorular", lambda s: "KAT-001" in s["Öneri"], "Kapat")
        wb.save(xlsx)
        oz = onay.isle(xlsx, hedef=STANDART / "onayli.yaml")
        self.assertEqual(oz["kural"], 3)
        self.assertEqual(oz["siddet"], {})  # KAT-001 bu yapay veride hiç görülmediği için soru satırı da yok

        self.assertEqual(kurallar_sirket(self._detay("0.50", 150)), [])
        yanlis = motor.denetle(self._detay("0.70", 120))
        self.assertEqual(sorted(b["kural"] for b in yanlis["bulgular"]), ["DTY-SO-001", "NOT-N-001"])
        self.assertIn("0.7", next(b["mesaj"] for b in yanlis["bulgular"] if b["kural"] == "NOT-N-001"))

    def test_madencilik_esigi_dusurulemez(self):
        import contextlib
        import io
        from cizim import maden
        ozetler = []
        for i in range(2):  # yalnız iki projede geçen not: modele gösterilmemeli
            o = maden.dosya_ozeti(self._detay("0.50", 150))
            o["proje"] = f"PRJ2{i}-01"
            ozetler.append(o)
        bos = {"cift": 0, "karsilastirilan": 0, "olcu_degisen_proje": 0, "hacim": [], "kural": [], "not": [], "override": [], "katman_tasima": []}
        cikti = io.StringIO()
        with contextlib.redirect_stdout(cikti):
            maden.esikli_yazdir(maden.topla(ozetler), bos, {"n_proje": 0, "miras_ortanca": None, "miras_dosya": 0, "not": []}, esik=1)
        self.assertNotIn("galvaniz", cikti.getvalue())
        self.assertNotIn("ORN-AKSESUAR", cikti.getvalue())

    def test_hedef_bulunamazsa_dogrulanamadi(self):
        (STANDART / "k.yaml").write_text(
            "- {id: DTY-X, ad: Mahya bini, tur: detay_olcu, kapsam: {detay_tipi: mahya}, durum: onayli,\n"
            "   secici: {yon: dikey, yakin_not: 'yok boyle not'}, beklenen: {deger: 150}}\n", encoding="utf-8")
        sonuc = motor.denetle(self._detay("0.50", 150))
        self.assertEqual([(b["kural"], b["sonuc"]) for b in sonuc["bulgular"]], [("DTY-X", "dogrulanamadi")])
        self.assertEqual(sonuc["ozet"]["toplam"], 0)

    def test_kural_kapatma_ve_siddet(self):
        def ciz(doc, msp):
            msp.add_line((0, 0), (0, 40))
        (STANDART / "p.yaml").write_text("kurallar: []\nparametre: {siddet: {KAT-001: kapali}}\n", encoding="utf-8")
        self.assertEqual(kurallar_sirket(dxf_uret("kapali", ciz)), [])
        (STANDART / "p.yaml").write_text("kurallar: []\nparametre: {siddet: {KAT-001: hata}}\n", encoding="utf-8")
        self.assertEqual([b["siddet"] for b in motor.denetle(dxf_uret("kapali", ciz))["bulgular"]], ["hata"])


def kurallar_sirket(veri):
    return sorted(b["kural"] for b in motor.denetle(veri)["bulgular"] if b["sonuc"] == "aykiri")


class EnvanterTesti(unittest.TestCase):
    def test_revizyon_soylari(self):
        from cizim.envanter import soy_ve_rev
        beklenen = {
            "ORN-ABC-B100-00.dwg": ("orn abc b100", 0.0),
            "ORN-ABC-B100-01-KABUL GÖRMEDİ.dwg": ("orn abc b100", 1.0),
            "ORN-ABC-B100-04.01.dwg": ("orn abc b100", 4.01),
            "ORN-XYZ-B200-ORNEK BINA.dwg": ("orn xyz b200 ornek bina", 0.0),
            "ORN-XYZ-B200-ORNEK BINA.r1.dwg": ("orn xyz b200 ornek bina", 1.0),
            "ORN-XYZ-B200-ORNEK BINA.R4.dwg": ("orn xyz b200 ornek bina", 4.0),
            "ORN-300-NOKTA DETAYLAR.R8.dwg": ("orn 300 nokta detaylar", 8.0),
            "ORN_KLM_PRS_002.dwg": ("orn klm prs", 2.0),
            "ORNEK-NOKTA DETAYLAR-01.dwg": ("ornek nokta detaylar", 1.0),
            "ORN-X_R10 21.02.2023.dwg": ("orn x", 10.0),
            "B200_Cephe_Kesitler_ORNEK.dwg": ("b200 cephe kesitler ornek", 0.0),
        }
        for ad, sonuc in beklenen.items():
            self.assertEqual(soy_ve_rev(ad), sonuc, ad)


class GuvenlikTesti(unittest.TestCase):
    def test_ag_yoluna_yazilmaz(self):
        for p in (r"\\<SUNUCU_IP>\paylasim_1\x.dwg", r"\\?\UNC\<SUNUCU_IP>\paylasim_2\x.dwg", "//<SUNUCU_IP>/paylasim_4/x"):
            with self.assertRaises(yol.YolHatasi):
                yol.yazma_hedefi(p)

    def test_izinli_kok_disina_yazilmaz(self):
        with self.assertRaises(yol.YolHatasi):
            yol.yazma_hedefi(ayar.PROJE_KOKU / "cizim" / "x.py")
        with self.assertRaises(yol.YolHatasi):
            yol.yazma_hedefi(r"C:\Windows\Temp\x.dwg")
        yol.yazma_hedefi(ayar.PROJE_KOKU / "cikti" / "x")

    def test_yasak_paylasim_okunmaz(self):
        for p in (r"\\<SUNUCU_IP>\yasak_1\a.xlsx", r"\\<SUNUCU_IP>\YASAK_2\b", r"\\baska-sunucu\x\y.dwg",
                  r"\\<SUNUCU_IP>\tanimsiz_paylasim\c"):
            with self.assertRaises(yol.YolHatasi):
                yol.kaynak_denetle(p)
        yol.kaynak_denetle(r"\\<SUNUCU_IP>\paylasim_1\x.dwg")

    def test_konsol_yalniz_calisma_kokunde(self):
        with self.assertRaises(yol.YolHatasi):
            acad.calistir("(princ)\n", ayar.calisma_koku(), girdi=r"\\<SUNUCU_IP>\paylasim_1\x.dwg")
        with self.assertRaises(yol.YolHatasi):
            acad.calistir("(princ)\n", ayar.PROJE_KOKU / "cikti")

    def test_betik_ascii_olmali(self):
        with self.assertRaises(acad.AcadHatasi):
            acad.calistir('(princ "ş")\n', ayar.calisma_koku())

    def test_gizlilik_varsayilani_yasak(self):
        self.assertEqual(gizlilik.sinif(r"\\<SUNUCU_IP>\paylasim_1\PRJ-099 - ÖRNEK\x.dwg"), "yasak")
        self.assertEqual(gizlilik.sinif(str(FIXTURE / "tohum.dwg")), "acik")
        self.assertFalse(gizlilik.gosterilebilir("yasak", "veri"))
        self.assertFalse(gizlilik.gosterilebilir("veri", "gorsel"))


@unittest.skipUnless(ayar.oku()["acad_konsol"].exists() and (FIXTURE / "tohum.dwg").exists(),
                     "AutoCAD konsolu ya da tohum çizimi yok")
class TohumTesti(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from cizim import kontrol
        cls.h = json.loads((FIXTURE / "tohum_handle.json").read_text(encoding="utf-8"))
        cls.once = (FIXTURE / "tohum.dwg").stat()
        cls.r = kontrol.kontrol(str(FIXTURE / "tohum.dwg"), gorsel=True, yenile=True)
        cls.b = cls.r["bulgular"]

    def kural_handle(self, kural):
        return {h for b in self.b if b["kural"] == kural for h in b["h"]}

    def test_tohumlanan_hatalar_dogru_handle_ile_bulunur(self):
        h = self.h
        self.assertEqual(self.kural_handle("OLC-001"), {h["olcu_sayisal_override"]})
        self.assertEqual(self.kural_handle("GEO-001"), {h["kapanmamis_polyline"]})
        self.assertEqual(self.kural_handle("GEO-002"), {h["kopya_1"], h["kopya_2"]})
        self.assertEqual(self.kural_handle("GEO-003"), {h["uzak_geometri"]})
        self.assertEqual(self.kural_handle("KAT-001"), {h["sifir_katman"]})
        self.assertEqual(len(self.kural_handle("OLC-003")), 3)
        self.assertEqual([b.get("deger") for b in self.b if b["kural"] == "KAT-003"], ["Layer1"])

    def test_temiz_varliklar_isaretlenmez(self):
        isaretli = {x for b in self.b for x in b["h"]}
        for ad in ("temiz_cizgi", "temiz_olcu", "olcu_ek_override", "olcu_dimlfac", "kapali_polyline", "baslik", "malzeme_notu"):
            self.assertNotIn(self.h[ad], isaretli, ad)

    def test_ciktilar_uretilir(self):
        k = self.r["klasor"]
        for ad in ("rapor.html", "bulgular.xlsx", "bulgular.json", "tohum_AI-ISARET.dwg", "kirpim/genel.png"):
            self.assertTrue((k / ad).exists(), ad)
        konumlu = [b for b in self.b if b.get("bb")]
        self.assertEqual(set(self.r["gorseller"]) - {"genel"}, {b["id"] for b in konumlu})

    def test_sablon_uretilir(self):
        from cizim import kutuphane
        from cizim.cikarim import dxf_oku, hat
        tanim = {"insunits": 4,
                 "katmanlar": [{"ad": "E_ÇATI PANELİ", "renk": 6, "cizgi_tipi": "Continuous"},
                               {"ad": "E_TASYUNU", "renk": 52, "cizgi_tipi": "BATTING"}],
                 "yazi_stilleri": [{"ad": "ORNEK YAZI", "font": "arial.ttf"}],
                 "olcu_stilleri": [{"ad": "ORNEK ÖLÇÜ", "dimtxt": 2.5, "dimasz": 2.5, "dimscale": 1.0, "dimlfac": 1.0}]}
        hedef, notlar = kutuphane.sablon_uret(tanim, GECICI / "ORNEK-test.dwt")
        self.assertEqual(notlar, [])
        klasor, _ = hat.cikar(self._dwg(hedef), yenile=True)
        t = hat.yukle(klasor)["tablolar"]
        katman = {k["ad"]: (k["renk"], k["cizgi_tipi"]) for k in t["katmanlar"]}
        self.assertEqual(katman["E_ÇATI PANELİ"], (6, "Continuous"))
        self.assertEqual(katman["E_TASYUNU"], (52, "BATTING"))
        self.assertIn("ORNEK YAZI", [s["ad"] for s in t["yazi_stilleri"]])
        self.assertIn("ORNEK ÖLÇÜ", [s["ad"] for s in t["olcu_stilleri"]])

    def _dwg(self, dwt):
        """Çıkarım hattı .dwg bekler; şablon, uzantısı farklı bir DWG olduğu için kopyası verilir."""
        hedef = dwt.with_suffix(".dwg")
        shutil.copyfile(dwt, hedef)
        return str(hedef)

    def test_blok_cikarilir(self):
        from cizim import kutuphane
        try:
            hedef = kutuphane.blok_cikar(str(FIXTURE / "tohum.dwg"), [-5, -5, 110, 25], "TEST-BLOK")
            self.assertGreater(hedef.stat().st_size, 5000)
            with self.assertRaises(ValueError):
                kutuphane.blok_cikar(str(FIXTURE / "tohum.dwg"), [0, 0, 1, 1], "ÇATI DETAYI")
            # Kütüphaneden pafta: aynı blok iki kez yan yana, başlıklarıyla
            from cizim.cikarim import hat
            pafta = kutuphane.pafta_uret([("TEST-BLOK", "MAHYA DETAYI"), ("TEST-BLOK", "SAÇAK DETAYI")], "test-pafta",
                                         klasor=GECICI)
            v = hat.yukle(hat.cikar(str(pafta), yenile=True)[0])["varliklar"]
            self.assertEqual(sorted(m["icerik_duz"] for m in v["metinler"]), ["MAHYA DETAYI", "SAÇAK DETAYI"])
            self.assertEqual(len(v["olculer"]), 2)
            with self.assertRaises(ValueError):
                kutuphane.pafta_uret([("YOK-BOYLE-BLOK", "X")], "olmaz", klasor=GECICI)
        finally:
            (ayar.PROJE_KOKU / "standartlar" / "bloklar" / "TEST-BLOK.dwg").unlink(missing_ok=True)

    def test_kaynak_degismez(self):
        sonra = (FIXTURE / "tohum.dwg").stat()
        self.assertEqual((self.once.st_size, self.once.st_mtime), (sonra.st_size, sonra.st_mtime))
        self.assertFalse(list(FIXTURE.glob("*.dwl*")) + list(FIXTURE.glob("*.bak")))


def tearDownModule():
    shutil.rmtree(GECICI, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
