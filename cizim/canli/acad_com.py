"""Canlı AutoCAD oturumu: COM bağlantısı, meşgul yeniden denemesi, etiketli ve geri alınabilir yazma.

Üretimde yalnız ÇALIŞAN AutoCAD'e bağlanılır (GetActiveObject). Bu modül AutoCAD başlatmaz; belge açmaz,
kaydetmez, kapatmaz; komut satırına komut göndermez. Testler `baglayici_ata` ile kendi başlattıkları örneği verir.
Ürettiği her varlık _AI-HATA / _AI-ONERI katmanındadır ve ORNEK_AI xdata'sı taşır; yalnız bunlar silinir.
"""
import math
import re
import time
from contextlib import contextmanager

import pythoncom
import pywintypes
import win32com.client
import win32com.client.dynamic
from win32com.client import VARIANT

from .. import ayar

REGAPP = "ORNEK_AI"
KATMAN_HATA, KATMAN_ONERI = "_AI-HATA", "_AI-ONERI"
RENK = {KATMAN_HATA: (255, 0, 0), KATMAN_ONERI: (0, 128, 255)}  # gerçek renk: monochrome.ctb siyaha çevirmez
MESGUL = (-2147418111, -2147417846)  # RPC_E_CALL_REJECTED, RPC_E_SERVERCALL_RETRYLATER
SECIM_ADI = "ORNEK_AI_SECIM"
PLOT_YEDEK = "_AI_PLOT_YEDEK"
PLOT_AYGIT, PLOT_STIL = "DWG To PDF.pc3", "monochrome.ctb"
KAGIT_YATAY, KAGIT_DIKEY = "ISO_full_bleed_A3_(420.00_x_297.00_MM)", "ISO_full_bleed_A3_(297.00_x_420.00_MM)"
SAYAC = {"yineleme": 0}

TIP = {"AcDbLine": "LINE", "AcDbPolyline": "LWPOLYLINE", "AcDb2dPolyline": "POLYLINE", "AcDb3dPolyline": "POLYLINE",
       "AcDbCircle": "CIRCLE", "AcDbArc": "ARC", "AcDbEllipse": "ELLIPSE", "AcDbSpline": "SPLINE", "AcDbPoint": "POINT",
       "AcDbText": "TEXT", "AcDbMText": "MTEXT", "AcDbAttributeDefinition": "ATTDEF", "AcDbBlockReference": "INSERT",
       "AcDbMLeader": "MULTILEADER", "AcDbLeader": "LEADER", "AcDbHatch": "HATCH", "AcDbSolid": "SOLID"}
METIN_TIPLERI = "TEXT,MTEXT,DIMENSION,MULTILEADER,ATTDEF"


class CanliHata(Exception):
    """Araç çağrısına anlaşılır metinle dönen hata (bağlantı yok, AutoCAD meşgul, geçersiz girdi)."""


# ---------- bağlantı ve yeniden deneme ----------

def bekleme_sn():
    return float(ayar.oku().get("canli_bekleme_sn", 6))


def dene(f, sure=None):
    """AutoCAD meşgulken reddedilen COM çağrısını kısa aralarla yineler; süre dolunca CanliHata (asılı kalmaz).

    Reddedilen çağrı çalışmamıştır; yinelemek güvenlidir.
    """
    sure = bekleme_sn() if sure is None else sure
    bitis, ara = time.monotonic() + sure, 0.05
    while True:
        try:
            return f()
        except pywintypes.com_error as e:
            if e.hresult not in MESGUL:
                raise
            if time.monotonic() >= bitis:
                raise CanliHata(f"AutoCAD meşgul: çağrı {sure:g} sn boyunca reddedildi (etkin komut ya da açık bir "
                                "iletişim kutusu olabilir). AutoCAD boşta iken yeniden deneyin.") from e
            SAYAC["yineleme"] += 1
            time.sleep(ara)
            ara = min(ara * 2, 0.8)


def _oku(n, ad):
    try:
        return getattr(n, ad)
    except AttributeError:
        # pywin32 meşgul reddini AttributeError'a çevirebilir (ad araması reddedilince); asıl hatayı ortaya çıkar
        ole = getattr(n, "_oleobj_", None)
        if ole is None:
            raise
        ole.GetIDsOfNames(0, ad)
        return getattr(n, ad)


def _yaz(n, ad, deger):
    try:
        setattr(n, ad, deger)
    except AttributeError:
        ole = getattr(n, "_oleobj_", None)
        if ole is None:
            raise
        ole.GetIDsOfNames(0, ad)
        setattr(n, ad, deger)


def _dinamik(ole, sure=None):
    """Geç bağlamalı (dynamic) nesne. Tip bilgisi meşgulken alınamazsa pywin32 sessizce 'tipsiz' nesne üretir;
    böyle bir nesnede çıkış parametreli yöntemler (GetBoundingBox, GetXData) çalışmaz. Önce tip bilgisi beklenir."""
    try:
        dene(ole.GetTypeInfo, sure)
    except pywintypes.com_error:
        pass  # tip bilgisi hiç olmayan nesne
    return win32com.client.dynamic.Dispatch(ole)


def sar(d):
    if isinstance(d, win32com.client.dynamic.CDispatch):
        if d.__dict__.get("_lazydata_", 0) is None:
            d = _dinamik(d._oleobj_)
        return Sarili(d)
    if isinstance(d, tuple):
        return tuple(sar(x) for x in d)
    return d


def coz(d):
    return d._n if isinstance(d, Sarili) else d


class Sarili:
    """COM nesnesi sarmalayıcı: her özellik okuma/yazma ve yöntem çağrısı `dene` ile yapılır."""
    __slots__ = ("_n",)

    def __init__(self, n):
        object.__setattr__(self, "_n", n)

    def __getattr__(self, ad):
        n = self._n
        d = dene(lambda: _oku(n, ad))
        if callable(d) and not isinstance(d, win32com.client.dynamic.CDispatch):
            return lambda *a: sar(dene(lambda: d(*[coz(x) for x in a])))
        return sar(d)

    def __setattr__(self, ad, deger):
        n = self._n
        dene(lambda: _yaz(n, ad, coz(deger)))


def varsayilan_baglayici():
    """Çalışan AutoCAD örneğine bağlanır; AutoCAD başlatmaz."""
    pythoncom.CoInitialize()
    progid = ayar.oku()["acad_progid"]
    try:
        return win32com.client.GetActiveObject(progid)
    except pywintypes.com_error as e:
        raise CanliHata(f"Çalışan AutoCAD bulunamadı ({progid}). AutoCAD'i açın; sürüm farklıysa ayar.yaml "
                        "'acad_progid' düzeltilir.") from e


_baglayici = varsayilan_baglayici


def baglayici_ata(f=None):
    """Bağlantı işlevini değiştirir (testler kendi başlattıkları örneği verir). None → varsayılan."""
    global _baglayici
    _baglayici = f or varsayilan_baglayici


def uygulama(ham, sure=None):
    """Ham COM nesnesini (ya da testteki sahte nesneyi) sarmalar."""
    ole = getattr(ham, "_oleobj_", None)
    return Sarili(_dinamik(ole, sure) if ole is not None else ham)


def baglan(belge_gerekli=True):
    """Döndürür: (uygulama, etkin belge) — sarmalanmış. Her araç çağrısında yeniden alınır (iş parçacığına bağlı)."""
    app = uygulama(_baglayici())
    if not app.Documents.Count:
        if belge_gerekli:
            raise CanliHata("AutoCAD'de açık çizim yok.")
        return app, None
    return app, app.ActiveDocument


def com_metni(e):
    """com_error için kısa açıklama."""
    ek = e.excepinfo[2] if getattr(e, "excepinfo", None) and e.excepinfo[2] else e.strerror
    return f"{ek} (0x{e.hresult & 0xFFFFFFFF:08X})"


def bosta_mi(app):
    return bool(app.GetAcadState().IsQuiescent)


def belge_yolu(doc):
    """Belgenin kayıtlı tam yolu; hiç kaydedilmemiş (adsız) belgede boş dizgi. `Path` adsız belgede de doludur, güvenilmez."""
    return str(doc.FullName or "")


def model_sekmesi(doc):
    return int(doc.GetVariable("TILEMODE")) == 1


# ---------- değer dönüştürme ----------

def nokta(*k):
    """pywin32 düz demeti VARIANT dizisine çevirir, AutoCAD reddeder; nokta/köşe dizileri açıkça double dizisi olmalı."""
    return VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [float(x) for x in k])


def _i2(d):
    return VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_I2, list(d))


def _var(d):
    return VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_VARIANT, list(d))


def yuvarla(d, hane=3):
    return [round(float(x), hane) for x in d]


def joker_kacis(s):
    """Seçim süzgecinde joker sayılan karakterleri (# @ . * ? ~ [ ] , `) düz karakter yapar."""
    return re.sub(r"([#@.*?~\[\],`])", r"`\1", s)


def kutu(v):
    """Varlığın sınır kutusu [x1, y1, x2, y2]; hesaplanamıyorsa None."""
    try:
        a, b = v.GetBoundingBox()
        return yuvarla((a[0], a[1], b[0], b[1]))
    except pywintypes.com_error:
        return None


# ---------- okuma ----------

def tip_adi(nesne_adi):
    return TIP.get(nesne_adi) or ("DIMENSION" if "Dimension" in nesne_adi else nesne_adi)


def metni(v, tip):
    """Varlığın yazı içeriği (yoksa boş)."""
    if tip in ("TEXT", "MTEXT", "MULTILEADER", "ATTDEF"):
        return str(v.TextString or "")
    if tip == "DIMENSION":
        return str(v.TextOverride or "")
    return ""


def kayit(v, azami_metin=300):
    """Modele gösterilecek kısa varlık kaydı: handle, tip, katman, anahtar geometri / yazı."""
    tip = tip_adi(v.ObjectName)
    k = {"h": v.Handle, "tip": tip, "k": v.Layer}
    try:
        if tip == "LINE":
            k["p1"], k["p2"] = yuvarla(v.StartPoint[:2]), yuvarla(v.EndPoint[:2])
        elif tip == "LWPOLYLINE":
            c = v.Coordinates
            k.update(nokta=len(c) // 2, kapali=bool(v.Closed), bas=yuvarla(c[:2]), bb=kutu(v))
        elif tip in ("CIRCLE", "ARC"):
            k.update(m=yuvarla(v.Center[:2]), r=round(v.Radius, 3))
            if tip == "ARC":
                k["aci"] = [round(math.degrees(v.StartAngle), 2), round(math.degrees(v.EndAngle), 2)]
        elif tip in ("TEXT", "MTEXT", "ATTDEF"):
            k.update(p=yuvarla(v.InsertionPoint[:2]), yukseklik=round(v.Height, 3), metin=metni(v, tip)[:azami_metin])
        elif tip == "DIMENSION":
            k.update(olcum=round(v.Measurement, 4), metin=metni(v, tip)[:azami_metin], stil=v.StyleName, bb=kutu(v))
        elif tip == "INSERT":
            k.update(ad=v.EffectiveName, p=yuvarla(v.InsertionPoint[:2]), olcek=round(v.XScaleFactor, 4),
                     aci=round(math.degrees(v.Rotation), 2))
        elif tip == "MULTILEADER":
            k.update(metin=metni(v, tip)[:azami_metin], bb=kutu(v))
        else:
            k["bb"] = kutu(v)
    except (pywintypes.com_error, AttributeError):
        k["okunamadi"] = True
    return k


@contextmanager
def secim(doc, kodlar=(), degerler=()):
    """Süzgeçli geçici seçim kümesi (bütün çizim; ekrandaki seçimi etkilemez). Çıkışta küme silinir."""
    try:
        doc.SelectionSets.Item(SECIM_ADI).Delete()
    except pywintypes.com_error:
        pass
    ss = doc.SelectionSets.Add(SECIM_ADI)
    try:
        if kodlar:  # nokta yerine pythoncom.Missing verilirse süzgeç sessizce düşer ve BÜTÜN çizim seçilir
            ss.Select(5, pythoncom.Empty, pythoncom.Empty, _i2(kodlar), _var(degerler))
        else:
            ss.Select(5)
        yield ss
    finally:
        try:
            ss.Delete()
        except (pywintypes.com_error, CanliHata):
            pass


def ogeler(kume, bas=0, adet=None):
    n = kume.Count
    son = n if adet is None else min(n, bas + adet)
    for i in range(bas, son):
        yield kume.Item(i)


def yakinlastir(doc, bb, pay=0.15):
    """Etkin model görünümünü kutuya getirir. Uygulamanın Zoom* yöntemleri ana pencere görünmezken hata verir;
    görünüm alanı (ActiveViewport) her durumda çalışır. Genişlik de yazılmalı, yoksa merkez kayar."""
    vp = doc.ActiveViewport
    oran = vp.Width / vp.Height
    g, y = bb[2] - bb[0], bb[3] - bb[1]
    h = max(y, g / oran) * (1 + 2 * pay)
    if h <= 0:
        h = vp.Height
    vp.Center = nokta((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2)
    vp.Height = h
    vp.Width = h * oran
    doc.ActiveViewport = vp


def pencere_plot(app, doc, bb, pdf):
    """Model alanından pencere plotu (PDF, sığdırılmış, ortalı). Model yerleşiminin plot ayarları geçici değişir;
    önce adlı bir sayfa düzenine yedeklenir, sonunda aynen geri yüklenir ve yedek silinir (tek geri alma grubu)."""
    if not model_sekmesi(doc):
        raise CanliHata("Model sekmesi etkin değil; görüntü yalnız model alanından alınır.")
    if not bosta_mi(app):
        raise CanliHata("AutoCAD'de etkin bir komut var; komut bitince yeniden deneyin.")
    try:
        doc.PlotConfigurations.Item(PLOT_YEDEK).Delete()  # yarıda kalmış önceki çağrının yedeği
    except pywintypes.com_error:
        pass
    ly = doc.ModelSpace.Layout
    arka = doc.GetVariable("BACKGROUNDPLOT")
    doc.StartUndoMark()
    try:
        yedek = doc.PlotConfigurations.Add(PLOT_YEDEK, True)
        try:
            yedek.CopyFrom(ly)
        except BaseException:
            yedek.Delete()  # yedek alınamadıysa yerleşime hiç dokunulmaz
            raise
        try:
            doc.SetVariable("BACKGROUNDPLOT", 0)  # 2 iken bile COM plotu arka planda koşar; dosya dönüşte hazır olmaz
            ly.ConfigName = PLOT_AYGIT
            ly.CanonicalMediaName = KAGIT_YATAY if bb[2] - bb[0] >= bb[3] - bb[1] else KAGIT_DIKEY
            ly.SetWindowToPlot(nokta(bb[0], bb[1]), nokta(bb[2], bb[3]))
            ly.PlotType = 4          # acWindow
            ly.UseStandardScale = True
            ly.StandardScale = 0     # acScaleToFit
            ly.CenterPlot = True
            ly.PlotRotation = 0
            try:
                ly.StyleSheet = PLOT_STIL
            except pywintypes.com_error:
                pass  # adlı plot stili (STB) kullanan çizim: stil tablosu olduğu gibi kalır
            cizici = doc.Plot
            cizici.QuietErrorMode = True
            if not cizici.PlotToFile(str(pdf), PLOT_AYGIT):
                raise CanliHata("Plot alınamadı.")
        finally:
            try:
                ly.CopyFrom(yedek)
            finally:
                yedek.Delete()
    finally:
        try:
            doc.SetVariable("BACKGROUNDPLOT", arka)
        finally:
            doc.EndUndoMark()


def ai_etiketi(v):
    """Varlık sunucunun ürettiği bir varlıksa (etiket, grup); değilse None."""
    try:
        _, d = v.GetXData(REGAPP)
    except pywintypes.com_error:
        return None
    if not d or d[0] != REGAPP:
        return None
    return (d[1] if len(d) > 1 else "", d[2] if len(d) > 2 else "")


def ai_varliklari(doc, katman=None):
    """ORNEK_AI xdata'sı taşıyan varlıklar: [(varlık, etiket, grup)]. Xdata'sı doğrulanmayan hiçbir varlık dönmez."""
    kod, deger = [1001], [REGAPP]
    if katman:
        kod, deger = [8, 1001], [joker_kacis(katman), REGAPP]
    sonuc = []
    with secim(doc, kod, deger) as ss:
        for v in ogeler(ss):
            e = ai_etiketi(v)
            if e:
                sonuc.append((v, e[0], e[1]))
    return sonuc


# ---------- yazma ----------

_sira = 0


def _grup_kimligi():
    global _sira
    _sira += 1
    return time.strftime("%Y%m%dT%H%M%S") + f"-{_sira:04d}"


def _renk(app, rgb):
    surum = ayar.oku()["acad_progid"].rsplit(".", 1)[-1]
    r = app.GetInterfaceObject(f"AutoCAD.AcCmColor.{surum}")
    r.SetRGB(*rgb)
    return r


def katman_hazirla(app, doc, ad):
    """_AI-* katmanı yoksa gerçek renkle açar; varsa dokunmaz. Geçerli katmanı değiştirmez."""
    if ad not in RENK:
        raise CanliHata(f"Yalnız {KATMAN_HATA} ve {KATMAN_ONERI} katmanlarına çizilir: {ad}")
    try:
        k = doc.Layers.Item(ad)
    except pywintypes.com_error:
        k = doc.Layers.Add(ad)
        k.TrueColor = _renk(app, RENK[ad])
    if k.Lock:
        raise CanliHata(f"{ad} katmanı kilitli; kilidi açıp yeniden deneyin.")
    return k


class Yazma:
    """Tek yazma çağrısı = tek geri alma grubu. `ekle` ile verilen her varlık _AI-* katmanına alınır ve etiketlenir.

    Hata olursa bu çağrıda üretilen varlıklar silinir (yarım iş kalmaz); grup her durumda kapatılır.
    """

    def __init__(self, app, doc, katman=None):
        self.app, self.doc, self.katman = app, doc, katman
        self.grup, self.uretilen = _grup_kimligi(), []

    def __enter__(self):
        app, doc = self.app, self.doc
        if not bosta_mi(app):
            raise CanliHata("AutoCAD'de etkin bir komut var; komut bitince yeniden deneyin.")
        if self.katman:
            if doc.ActiveLayer.Lock:  # yeni varlık önce geçerli katmanda doğar; kilitliyse _AI-* katmanına alınamaz
                raise CanliHata("Geçerli katman kilitli; öneri/işaret çizilemez. Kilitsiz bir katmanı geçerli yapın.")
        doc.StartUndoMark()
        try:
            if self.katman:
                doc.RegisteredApplications.Add(REGAPP)
                katman_hazirla(app, doc, self.katman)
                self.model = doc.ModelSpace
                if self.katman == KATMAN_HATA:
                    self.renk = _renk(app, RENK[KATMAN_HATA])
        except BaseException:
            doc.EndUndoMark()
            raise
        return self

    def ekle(self, v, etiket):
        self.uretilen.append(v)
        v.Layer = self.katman
        if self.katman == KATMAN_HATA:
            v.TrueColor = self.renk
        v.SetXData(_i2([1001, 1000, 1000]), _var([REGAPP, str(etiket), self.grup]))
        return v

    def __exit__(self, tur, hata, iz):
        try:
            if tur is not None:
                for v in self.uretilen:
                    try:
                        v.Erase()
                    except (pywintypes.com_error, CanliHata):
                        pass
        finally:
            self.doc.EndUndoMark()
        return False


def bulut_ciz(y, kose, genislik, etiket):
    """`isaret.bulut` köşelerinden (x, y, bombe) kapalı polyline."""
    duz = [c for x, yy, _ in kose for c in (x, yy)]
    pl = y.model.AddLightWeightPolyline(nokta(*duz))
    y.ekle(pl, etiket)
    for i, (_, _, bombe) in enumerate(kose):
        pl.SetBulge(i, bombe)
    pl.Closed = True
    pl.ConstantWidth = genislik
    return pl


def yazi_ciz(y, p, metin, yukseklik, etiket, cok_satir=True, hiza=None):
    if cok_satir:
        t = y.model.AddMText(nokta(p[0], p[1], 0), 0.0, metin)
        y.ekle(t, etiket)
        t.Height = yukseklik
        if hiza:
            t.AttachmentPoint = hiza
            t.InsertionPoint = nokta(p[0], p[1], 0)  # hizalama değişince ekleme noktası kayar; yeniden yazılır
    else:
        t = y.ekle(y.model.AddText(metin, nokta(p[0], p[1], 0), yukseklik), etiket)
    return t
