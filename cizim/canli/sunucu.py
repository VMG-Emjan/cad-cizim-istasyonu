"""Canlı oturum MCP sunucusu (stdio). Çalıştır: python -X utf8 -m cizim.canli.sunucu

Çizimcinin ÇALIŞAN AutoCAD'indeki etkin çizimle çalışır. Kurallar (testler/test_canli.py kanıtlar):
  - Çizim yalnız _AI-HATA / _AI-ONERI katmanına, ORNEK_AI xdata'sıyla; her yazma çağrısı tek geri alma grubu.
  - Sunucunun üretmediği hiçbir varlık değiştirilmez / silinmez. Belge kaydedilmez, açılmaz, kapatılmaz;
    komut satırına komut ya da LISP gönderen araç yoktur.
  - İçerik döndüren her araç belgenin gizlilik sınıfına bakar (yasak → yalnız sayı) ve gösterimi günlüğe yazar.
"""
import contextlib
import functools
import json
import math
import re
import string
import sys
import time
from pathlib import Path

import pywintypes

try:
    from mcp.server.mcpserver import Image, MCPServer as _Sunucu  # mcp 2.x
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Sunucu, Image

from .. import ayar, bicim, gizlilik, yol
from . import acad_com as ac

TALIMAT = (
    "Çizimcinin açık AutoCAD çizimiyle çalışır. Önce `durum`: belge adı, kaydedilmemiş değişiklik, gizlilik sınıfı. "
    "Sınıf 'yasak' ise araçlar yalnız sayı döndürür; içerik uydurma. `kontrol_calistir` çizimin SON KAYDEDİLEN hâlini "
    "denetler. Çizim yalnız _AI-HATA / _AI-ONERI katmanına yapılır; `ai_temizle` hepsini, `geri_al` son yazmayı kaldırır. "
    "Sunucu belgeyi kaydetmez; kaydetme kararı çizimcinindir."
)
mcp = _Sunucu("cizim-canli", instructions=TALIMAT)

KAYIT_AZAMI = 200     # tek çağrıda dönen varlık / tablo kaydı
TARAMA_AZAMI = 5000   # kutu / metin süzgeci için tek tek bakılan varlık
ISARET_AZAMI = 150
OGE_AZAMI = 60
METIN_AZAMI = 500
BLOK_KLASORU = None   # testler değiştirir; None → ayar.yaml 'blok_klasoru' ya da standartlar/bloklar
_SON = {}             # son kontrol_calistir: {"yol", "yuk", "isaretler", "konumsuz"}

YASAK_NOTU = ("İçerik gösterilmedi (sınıf '{s}'): yalnız sayılar. Sınıfı yalnız kullanıcı veri/gizlilik.yaml'da "
              "değiştirir; adsız (hiç kaydedilmemiş) belge sınıflanamaz, 'yasak' sayılır.")


# ---------- ortak ----------

def _disari(r):
    """Araç sonucu: sıkı JSON metni (FastMCP'nin girintili dökümü yerine); görüntü varsa [metin, Image]."""
    if isinstance(r, tuple):
        return [_disari(r[0]), r[1]]
    return r if isinstance(r, str) else json.dumps(r, ensure_ascii=False, separators=(",", ":"))


def _guvenli(f):
    @functools.wraps(f)
    def g(*a, **k):
        try:
            return f(*a, **k)
        except ac.CanliHata as e:
            return {"hata": str(e)}
        except pywintypes.com_error as e:
            return {"hata": "AutoCAD çağrısı başarısız: " + ac.com_metni(e)}
        except yol.YolHatasi as e:
            return {"hata": f"Yol reddedildi: {e}"}
    return g


def arac(f):
    """Aracı kaydeder. `f.ham` sözlük döndüren hâlidir (testler onu çağırır)."""
    ham = _guvenli(f)

    @functools.wraps(f)
    def g(*a, **k):
        return _disari(ham(*a, **k))
    g.ham = ham
    return mcp.tool()(g)


def _sinif(doc):
    y = ac.belge_yolu(doc)
    return gizlilik.sinif(y) if y else "yasak"


def _izin(doc, tur="veri"):
    """Döndürür: (sınıf, içerik gösterilebilir mi). tur: 'veri' ya da 'gorsel'."""
    s = _sinif(doc)
    return s, gizlilik.gosterilebilir(s, tur)


def _gunluk(doc, s, ne):
    """Modele içerik dönen her çağrı kaydedilir."""
    gizlilik.gunluge_yaz(ac.belge_yolu(doc), s, f"canlı {ne}")


def _sinir(n):
    return max(1, min(int(n), KAYIT_AZAMI))


def _sayilar(d, ad, adet):
    try:
        s = [float(x) for x in d]
    except (TypeError, ValueError):
        s = []
    if len(s) not in adet or not all(math.isfinite(x) for x in s):
        raise ac.CanliHata(f"'{ad}' {' ya da '.join(map(str, adet))} sonlu sayı olmalı: {d!r}")
    return s


def _kutu(d):
    x1, y1, x2, y2 = _sayilar(d, "kutu", (4,))
    return [min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)]


def _handle(h):
    h = str(h).strip()
    if not re.fullmatch(r"[0-9A-Fa-f]{1,16}", h):
        raise ac.CanliHata(f"Geçersiz handle: {h!r}")
    return h


def _varlik(doc, h):
    try:
        return doc.HandleToObject(_handle(h))
    except pywintypes.com_error:
        raise ac.CanliHata(f"Handle çizimde yok: {h}")


# ---------- okuma araçları ----------

@arac
def durum():
    """Bağlantı durumu, etkin belgenin adı, kaydedilmemiş değişiklik olup olmadığı ve gizlilik sınıfı (yasak/veri/acik)."""
    try:
        app, doc = ac.baglan(belge_gerekli=False)
    except ac.CanliHata as e:
        return {"bagli": False, "hata": str(e)}
    if doc is None:
        return {"bagli": True, "belge": None, "not": "AutoCAD'de açık çizim yok."}
    y = ac.belge_yolu(doc)
    return {"bagli": True, "surum": app.Version, "belge": doc.Name, "kayitli": bool(y),
            "kaydedilmemis_degisiklik": not doc.Saved, "sinif": _sinif(doc),
            "alan": "model" if ac.model_sekmesi(doc) else "kagit", "bosta": ac.bosta_mi(app),
            "acik_belge": app.Documents.Count}


@arac
def secimi_oku(sinir: int = 50):
    """Çizimcinin o an seçili tuttuğu varlıklar (pickfirst): handle, tip, katman, anahtar geometri / yazı. En çok 200."""
    app, doc = ac.baglan()
    ss = doc.PickfirstSelectionSet
    n = ss.Count
    s, goster = _izin(doc)
    if not goster:
        return {"sinif": s, "adet": n, "not": YASAK_NOTU.format(s=s)}
    kayitlar = [ac.kayit(v) for v in ac.ogeler(ss, 0, _sinir(sinir))]
    if kayitlar:
        _gunluk(doc, s, f"seçim ({len(kayitlar)} varlık)")
    return {"sinif": s, "adet": n, "donen": len(kayitlar), "varliklar": kayitlar}


@arac
def varlik_sorgula(tip: str = "", katman: str = "", kutu: list[float] | None = None, metin: str = "",
                   baslangic: int = 0, sinir: int = 50):
    """Model alanındaki varlıkları süzer. tip: DXF adları, virgüllü (LINE,LWPOLYLINE,TEXT,MTEXT,DIMENSION,INSERT…);
    katman: tam katman adı; kutu: [x1,y1,x2,y2] ile kesişenler; metin: yazı içeriğinde aranan düzenli ifade
    (ölçüde yalnız elle yazılmış metin). Sayfalı: baslangic + sinir (en çok 200); 'devam' sonraki başlangıçtır."""
    app, doc = ac.baglan()
    tip = tip.replace(" ", "").translate(str.maketrans(string.ascii_lowercase, string.ascii_uppercase))
    if tip and not re.fullmatch(r"[A-Z0-9_]+(,[A-Z0-9_]+)*", tip):
        raise ac.CanliHata(f"Geçersiz tip listesi: {tip!r}")
    s, goster = _izin(doc)
    kod, deger = [410], ["Model"]
    if tip:
        kod.append(0)
        deger.append(tip)
    if not goster:  # katman / kutu / metin süzgeçleri sayı üzerinden içerik yoklamaya yarar; uygulanmaz
        with ac.secim(doc, kod, deger) as ss:
            return {"sinif": s, "toplam": ss.Count,
                    "not": YASAK_NOTU.format(s=s) + " Yalnız 'tip' süzgeci uygulandı."}
    try:
        desen = re.compile(metin, re.I) if metin else None
    except re.error as e:
        raise ac.CanliHata(f"Geçersiz düzenli ifade: {e}")
    alan = _kutu(kutu) if kutu else None
    if desen and not tip:
        kod.append(0)
        deger.append(ac.METIN_TIPLERI)
    if katman:
        kod.append(8)
        deger.append(ac.joker_kacis(katman))
    bas, adet, notlar = max(0, int(baslangic)), _sinir(sinir), []
    with ac.secim(doc, kod, deger) as ss:
        n = ss.Count
        if alan or desen:
            eslesen = []
            for v in ac.ogeler(ss, 0, TARAMA_AZAMI):
                if alan:
                    bb = ac.kutu(v)
                    if not bb or bb[2] < alan[0] or bb[0] > alan[2] or bb[3] < alan[1] or bb[1] > alan[3]:
                        continue
                if desen and not desen.search(ac.metni(v, ac.tip_adi(v.ObjectName))):
                    continue
                eslesen.append(v)
            if n > TARAMA_AZAMI:
                notlar.append(f"{n} varlığın ilk {TARAMA_AZAMI} tanesi tarandı; tip / katman ile daraltın.")
            toplam, secilen = len(eslesen), eslesen[bas:bas + adet]
        else:
            toplam, secilen = n, list(ac.ogeler(ss, bas, adet))
        kayitlar = [ac.kayit(v) for v in secilen]
    if kayitlar:
        _gunluk(doc, s, f"sorgu tip={tip or '*'} ({len(kayitlar)} varlık)")
    son = bas + len(kayitlar)
    r = {"sinif": s, "toplam": toplam, "baslangic": bas, "donen": len(kayitlar),
         "devam": son if son < toplam else None, "varliklar": kayitlar}
    if notlar:
        r["not"] = " ".join(notlar)
    return r


def _tablo_kayitlari(doc, ad, sinir):
    """Döndürür: (toplam, kayıtlar)."""
    if ad == "katmanlar":
        t = doc.Layers
        return t.Count, [{"ad": k.Name, "acik": bool(k.LayerOn), "donuk": bool(k.Freeze), "kilitli": bool(k.Lock),
                          "renk": k.color, "cizgi_tipi": k.Linetype} for k in ac.ogeler(t, 0, sinir)]
    if ad == "yazi_stilleri":
        t = doc.TextStyles
        return t.Count, [{"ad": k.Name, "font": k.fontFile, "yukseklik": round(k.Height, 3)} for k in ac.ogeler(t, 0, sinir)]
    if ad == "olcu_stilleri":
        t = doc.DimStyles
        return t.Count, [k.Name for k in ac.ogeler(t, 0, sinir)]
    adlar = []  # bloklar: yerleşimler ve adsız (*D12, *U3…) bloklar hariç
    for k in ac.ogeler(doc.Blocks, 0, TARAMA_AZAMI):
        a = k.Name
        if not a.startswith("*") and not k.IsLayout:
            adlar.append(a + (" (xref)" if k.IsXRef else ""))
    return len(adlar), adlar[:sinir]


TABLOLAR = ("katmanlar", "yazi_stilleri", "olcu_stilleri", "bloklar")


@arac
def tablo_oku(tablo: str = "hepsi", sinir: int = 200):
    """Çizim tabloları: katmanlar | yazi_stilleri | olcu_stilleri | bloklar | hepsi. Tablo başına en çok 200 kayıt."""
    app, doc = ac.baglan()
    if tablo != "hepsi" and tablo not in TABLOLAR:
        raise ac.CanliHata(f"Bilinmeyen tablo: {tablo!r}. Seçenekler: {', '.join(TABLOLAR)}, hepsi")
    istenen = TABLOLAR if tablo == "hepsi" else (tablo,)
    s, goster = _izin(doc)
    if not goster:
        ham = {"katmanlar": doc.Layers, "yazi_stilleri": doc.TextStyles, "olcu_stilleri": doc.DimStyles, "bloklar": doc.Blocks}
        return {"sinif": s, "adet": {t: ham[t].Count for t in istenen},
                "not": YASAK_NOTU.format(s=s) + " Blok sayısı adsız blokları ve yerleşimleri de içerir."}
    r = {"sinif": s}
    for t in istenen:
        toplam, kayitlar = _tablo_kayitlari(doc, t, _sinir(sinir))
        r[t] = {"adet": toplam, "kayitlar": kayitlar}
    _gunluk(doc, s, f"tablo {tablo}")
    return r


# ---------- denetim ----------

@arac
def kontrol_calistir(gorsel: bool = False):
    """Etkin belgenin SON KAYDEDİLEN dosyasını denetler (yerel kopyada; ~15–20 sn) ve özetini döndürür. Belgede
    kaydedilmemiş değişiklik varsa denetim onları GÖRMEZ — sonuçta açıkça yazar. Sunucu belgeyi kaydetmez.
    gorsel=True kırpım görsellerini de üretir (daha yavaş; görseller yalnız yerel raporda)."""
    app, doc = ac.baglan()
    y = ac.belge_yolu(doc)
    if not y:
        return {"hata": "Belge hiç kaydedilmemiş (adsız); denetlenecek dosya yok. Çizimci kaydettikten sonra yeniden deneyin."}
    degisik = not doc.Saved
    from .. import kontrol
    from ..cikarim import hat
    from ..rapor import isaret
    _SON.clear()
    try:
        with contextlib.redirect_stdout(sys.stderr):  # stdout MCP kanalıdır; araya yazı karışmasın
            r = kontrol.kontrol(y, gorsel=gorsel)
            veri = hat.yukle(hat.onbellek_klasoru(r["sinif"], r["kaynak"]["sha1"]))
    except (yol.YolHatasi, ac.CanliHata):
        raise
    except Exception as e:
        ek = f": {e}" if gizlilik.gosterilebilir(_sinif(doc), "veri") else ""
        return {"hata": f"Denetim çalışmadı ({type(e).__name__}){ek}"}
    konumlu = [(b["id"], b["bb"]) for b in r["bulgular"] if b.get("bb")]
    _SON.update(yol=y, yuk=isaret.yazi_boyu(veri), isaretler=konumlu, konumsuz=len(r["bulgular"]) - len(konumlu))
    bas = ("UYARI: Belgede KAYDEDİLMEMİŞ değişiklik var; denetim son kaydedilen hâli gördü, sonraki değişiklikleri görmedi."
           if degisik else "Belgede kaydedilmemiş değişiklik yok; denetlenen dosya ekrandaki çizimle aynı.")
    return bas + "\n" + kontrol.modele_ozet(r) + f"\nİşaretlenebilir bulgu: {len(konumlu)} (bulgu_isaretle)"


@arac
def bulgu_isaretle():
    """Son `kontrol_calistir` bulgularını canlı çizime çizer: _AI-HATA katmanında kırmızı bulut + bulgu kimliği (H-001…).
    Önceki işaretleri (yalnız sunucunun çizdiklerini) yeniler. Tek geri alma grubu."""
    app, doc = ac.baglan()
    y = ac.belge_yolu(doc)
    if not _SON or bicim.sade(_SON["yol"]) != bicim.sade(y):
        return {"hata": "Bu belge için denetim sonucu yok; önce kontrol_calistir."}
    from ..rapor import isaret
    yuk, isaretler = _SON["yuk"], _SON["isaretler"][:ISARET_AZAMI]
    with ac.Yazma(app, doc, ac.KATMAN_HATA) as yz:
        eski = 0
        for v, _, _ in ac.ai_varliklari(doc, ac.KATMAN_HATA):
            v.Erase()
            eski += 1
        for kimlik, bb in isaretler:
            ac.bulut_ciz(yz, isaret.bulut(bb, yuk * 1.2, yuk * 2.5), yuk * 0.12, kimlik)
            ac.yazi_ciz(yz, (bb[0] - yuk * 1.2, bb[3] + yuk * 2.2), kimlik, yuk, kimlik, hiza=7)
    r = {"isaretlenen": len(isaretler), "katman": ac.KATMAN_HATA, "konumsuz_bulgu": _SON["konumsuz"],
         "yenilenen_eski_isaret": eski, "grup": yz.grup}
    if len(_SON["isaretler"]) > ISARET_AZAMI:
        r["not"] = f"{len(_SON['isaretler'])} konumlu bulgunun ilk {ISARET_AZAMI} tanesi işaretlendi."
    return r


@arac
def yakinlastir(handle: str = "", kutu: list[float] | None = None):
    """Model görünümünü bir varlığa (handle) ya da kutuya [x1,y1,x2,y2] getirir; handle verilirse varlık vurgulanır."""
    app, doc = ac.baglan()
    if not ac.model_sekmesi(doc):
        return {"hata": "Model sekmesi etkin değil; çizimci Model sekmesine geçince yeniden deneyin."}
    v = None
    if handle:
        v = _varlik(doc, handle)
        bb = ac.kutu(v)
        if not bb:
            return {"hata": f"Varlığın sınır kutusu hesaplanamadı: {handle}"}
    elif kutu:
        bb = _kutu(kutu)
    else:
        return {"hata": "handle ya da kutu verin."}
    ac.yakinlastir(doc, bb)
    if v is not None:
        v.Highlight(True)
    r = {"tamam": True}
    if _izin(doc)[1]:
        r["kutu"] = bb
    return r


# ---------- yazma araçları ----------

def _mtext(metin):
    """Düz metni MTEXT içeriğine çevirir (biçim kodları etkisiz, satır sonu \\P)."""
    return re.sub(r"([\\{}])", r"\\\1", metin).replace("\r\n", "\n").replace("\n", "\\P")


def _oge(o, i, varsayilan_yukseklik):
    """Bir öneri öğesini doğrular; çizimden ÖNCE hepsi doğrulanır (yarım çizim olmaz)."""
    if not isinstance(o, dict):
        raise ac.CanliHata(f"Öğe {i}: sözlük olmalı.")
    t = o.get("tip")
    p = lambda ad: _sayilar(o.get(ad), f"öğe {i}.{ad}", (2, 3))[:2]

    def metin():
        m = str(o.get("metin") or "").strip()
        if not m or len(m) > METIN_AZAMI:
            raise ac.CanliHata(f"Öğe {i}: 'metin' 1–{METIN_AZAMI} karakter olmalı.")
        return m

    def yukseklik():
        h = _sayilar([o.get("yukseklik", varsayilan_yukseklik)], f"öğe {i}.yukseklik", (1,))[0]
        if h <= 0:
            raise ac.CanliHata(f"Öğe {i}: 'yukseklik' pozitif olmalı.")
        return h
    if t == "cizgi":
        return {"tip": t, "p1": p("p1"), "p2": p("p2")}
    if t == "polyline":
        n = o.get("noktalar") or []
        if not isinstance(n, list) or not 2 <= len(n) <= 500:
            raise ac.CanliHata(f"Öğe {i}: 'noktalar' 2–500 nokta olmalı.")
        return {"tip": t, "noktalar": [_sayilar(q, f"öğe {i}.noktalar", (2, 3))[:2] for q in n], "kapali": bool(o.get("kapali"))}
    if t == "yazi":
        return {"tip": t, "p": p("p"), "metin": metin(), "yukseklik": yukseklik()}
    if t == "not":
        return {"tip": t, "p": p("p"), "metin": metin(), "yukseklik": yukseklik(), "ok": p("ok") if o.get("ok") else None}
    if t == "olcu":
        p1, p2 = p("p1"), p("p2")
        aci = o.get("aci")
        if aci is None:  # yatay açıklık baskınsa yatay, değilse düşey ölçü
            aci = 0.0 if abs(p2[0] - p1[0]) >= abs(p2[1] - p1[1]) else 90.0
        return {"tip": t, "p1": p1, "p2": p2, "konum": p("konum"), "aci": _sayilar([aci], f"öğe {i}.aci", (1,))[0]}
    raise ac.CanliHata(f"Öğe {i}: bilinmeyen tip {t!r}. Seçenekler: cizgi, polyline, yazi, not, olcu")


def _oge_ciz(yz, o):
    m, t = yz.model, o["tip"]
    if t == "cizgi":
        return yz.ekle(m.AddLine(ac.nokta(*o["p1"], 0), ac.nokta(*o["p2"], 0)), "oneri")
    if t == "polyline":
        pl = yz.ekle(m.AddLightWeightPolyline(ac.nokta(*[c for q in o["noktalar"] for c in q])), "oneri")
        if o["kapali"]:
            pl.Closed = True
        return pl
    if t == "yazi":
        return ac.yazi_ciz(yz, o["p"], o["metin"].replace("\n", " "), o["yukseklik"], "oneri", cok_satir=False)
    if t == "not":
        if not o["ok"]:
            return ac.yazi_ciz(yz, o["p"], _mtext(o["metin"]), o["yukseklik"], "oneri")
        ml = yz.ekle(m.AddMLeader(ac.nokta(*o["ok"], 0, *o["p"], 0), 0)[0], "oneri")
        ml.TextString = _mtext(o["metin"])
        ml.TextHeight = o["yukseklik"]
        return ml
    return yz.ekle(m.AddDimRotated(ac.nokta(*o["p1"], 0), ac.nokta(*o["p2"], 0), ac.nokta(*o["konum"], 0),
                                   math.radians(o["aci"])), "oneri")


@arac
def oneri_ciz(ogeler: list[dict]):
    """Öneriyi YALNIZ _AI-ONERI katmanına çizer (model alanı). Tek çağrı = tek geri alma grubu. Öğeler (koordinatlar [x,y]):
    {"tip":"cizgi","p1":..,"p2":..} · {"tip":"polyline","noktalar":[[x,y],..],"kapali":false} ·
    {"tip":"yazi","p":..,"metin":"..","yukseklik":h} · {"tip":"not","p":..,"metin":"..","yukseklik":h,"ok":[x,y]}
    (ok verilirse ok ucu oraya bakan lider notu, verilmezse çok satırlı yazı) ·
    {"tip":"olcu","p1":..,"p2":..,"konum":[x,y],"aci":0} (doğrusal ölçü; aci derece, verilmezse yatay/düşey seçilir).
    yukseklik verilmezse çizimin TEXTSIZE değeri kullanılır."""
    app, doc = ac.baglan()
    if not isinstance(ogeler, list) or not 1 <= len(ogeler) <= OGE_AZAMI:
        raise ac.CanliHata(f"'ogeler' 1–{OGE_AZAMI} öğelik liste olmalı.")
    vy = float(doc.GetVariable("TEXTSIZE"))
    hazir = [_oge(o, i, vy) for i, o in enumerate(ogeler, 1)]
    with ac.Yazma(app, doc, ac.KATMAN_ONERI) as yz:
        handle = [_oge_ciz(yz, o).Handle for o in hazir]
    return {"cizilen": len(handle), "katman": ac.KATMAN_ONERI, "handle": handle, "grup": yz.grup}


def blok_klasoru():
    return Path(BLOK_KLASORU or ayar.oku().get("blok_klasoru") or ayar.PROJE_KOKU / "standartlar" / "bloklar")


def _blok_dosyasi(ad):
    """Yalnız kütüphanede `<ad>.dwg` olarak duran blok; ad klasör listesinden eşlenir (yol parçası kabul edilmez)."""
    ad = str(ad).strip()
    if not re.fullmatch(r"[\w\- ]{1,80}", ad):
        raise ac.CanliHata(f"Geçersiz blok adı: {ad!r}")
    k = blok_klasoru()
    dosyalar = sorted(k.glob("*.dwg")) if k.is_dir() else []
    for d in dosyalar:
        if bicim.sade(d.stem) == bicim.sade(ad):
            return d
    var = ", ".join(d.stem for d in dosyalar[:40]) or "kütüphane boş"
    raise ac.CanliHata(f"'{ad}' standart blok kütüphanesinde yok; yalnız kütüphanedeki bloklar eklenir ({var}).")


@arac
def blok_ekle(ad: str, p: list[float], olcek: float = 1.0, aci: float = 0.0):
    """Standart kütüphanedeki (standartlar/bloklar/<ad>.dwg) bir bloğu p=[x,y] noktasına, _AI-ONERI katmanına ekler.
    Kütüphanede olmayan ad reddedilir. aci derece."""
    app, doc = ac.baglan()
    d = _blok_dosyasi(ad)
    x, y = _sayilar(p, "p", (2, 3))[:2]
    olcek, aci = _sayilar([olcek], "olcek", (1,))[0], _sayilar([aci], "aci", (1,))[0]
    if olcek <= 0:
        raise ac.CanliHata("'olcek' pozitif olmalı.")
    with ac.Yazma(app, doc, ac.KATMAN_ONERI) as yz:
        try:  # çizimde aynı adlı tanım varsa dosyadan eklemek o tanımı EZER; var olan tanım kullanılır
            doc.Blocks.Item(d.stem)
            kaynak, notu = d.stem, "Çizimde aynı adlı blok tanımı vardı; o kullanıldı, kütüphanedekiyle değiştirilmedi."
        except pywintypes.com_error:
            kaynak, notu = str(d), None
        br = yz.ekle(yz.model.InsertBlock(ac.nokta(x, y, 0), kaynak, olcek, olcek, olcek, math.radians(aci)),
                     "blok:" + d.stem)
        h = br.Handle
    r = {"eklenen": d.stem, "katman": ac.KATMAN_ONERI, "handle": h, "grup": yz.grup}
    if notu:
        r["not"] = notu
    return r


@arac
def goruntu_al(kutu: list[float], uzun_kenar: int = 1400):
    """Model alanındaki bir kutunun [x1,y1,x2,y2] PNG görüntüsü (bakmak için; ölçü okumak için değil). Yalnız sınıfı
    'acik' olan belgede ve Model sekmesi etkinken. Plot ayarları geçici değişir ve aynen geri yüklenir."""
    app, doc = ac.baglan()
    bb = _kutu(kutu)
    if bb[2] - bb[0] <= 0 or bb[3] - bb[1] <= 0:
        raise ac.CanliHata("Kutu sıfır alanlı.")
    s, goster = _izin(doc, "gorsel")
    if not goster:
        return {"sinif": s, "not": f"Görüntü verilmedi: sınıf '{s}' (görsel yalnız 'acik' sınıfta)."}
    import pymupdf as fitz
    damga = time.strftime("%Y%m%d-%H%M%S")
    pdf = yol.yazma_hedefi(ayar.calisma_koku() / "_canli" / f"goruntu-{damga}.pdf")  # ASCII yol
    png = yol.yazma_hedefi(ayar.PROJE_KOKU / "_calisma" / "canli" / f"goruntu-{damga}.png")
    for k in (pdf.parent, png.parent):
        k.mkdir(parents=True, exist_ok=True)
    pdf.unlink(missing_ok=True)
    try:
        ac.pencere_plot(app, doc, bb, pdf)
        bitis = time.monotonic() + 15
        while not (pdf.exists() and pdf.stat().st_size) and time.monotonic() < bitis:
            time.sleep(0.2)
        if not pdf.exists() or not pdf.stat().st_size:
            return {"hata": "Plot dosyası oluşmadı."}
        with fitz.open(pdf) as belge:
            sayfa = belge[0]
            g, y = sayfa.rect.width, sayfa.rect.height
            o = min(g / (bb[2] - bb[0]), y / (bb[3] - bb[1]))  # sığdırılmış + ortalı plotta kutunun sayfadaki yeri
            kg, ky = (bb[2] - bb[0]) * o / 2, (bb[3] - bb[1]) * o / 2
            kirp = fitz.Rect(g / 2 - kg, y / 2 - ky, g / 2 + kg, y / 2 + ky)
            z = max(200, min(int(uzun_kenar), 2400)) / max(kirp.width, kirp.height)
            sayfa.get_pixmap(matrix=fitz.Matrix(z, z), clip=kirp, alpha=False).save(png)
    finally:
        pdf.unlink(missing_ok=True)
    for eski in sorted(png.parent.glob("goruntu-*.png"))[:-20]:  # son 20 görüntü tutulur
        eski.unlink(missing_ok=True)
    _gunluk(doc, s, "görüntü")
    return {"sinif": s, "kutu": bb, "dosya": str(png)}, Image(path=str(png))


@arac
def ai_temizle(katman: str = ""):
    """YALNIZ sunucunun çizdiği (ORNEK_AI xdata'lı) varlıkları siler. katman: "" (hepsi) | "hata" | "oneri".
    Çizimcinin varlıklarına, katmanlara ve blok tanımlarına dokunmaz. Tek geri alma grubu (AutoCAD'de Ctrl+Z geri getirir)."""
    app, doc = ac.baglan()
    secenek = {"": None, "hata": ac.KATMAN_HATA, "oneri": ac.KATMAN_ONERI}
    if katman not in secenek:
        raise ac.CanliHata("katman: \"\" | \"hata\" | \"oneri\"")
    silinen = silinemeyen = 0
    with ac.Yazma(app, doc):
        for v, _, _ in ac.ai_varliklari(doc, secenek[katman]):
            try:
                v.Erase()
                silinen += 1
            except pywintypes.com_error:
                silinemeyen += 1
    r = {"silinen": silinen}
    if silinemeyen:
        r.update(silinemeyen=silinemeyen, **{"not": "Silinemeyenler kilitli katmanda olabilir."})
    return r


@arac
def geri_al():
    """Son AI yazma grubunu (oneri_ciz / blok_ekle / bulgu_isaretle çağrısının çizdiklerini) kaldırır; yinelenirse bir
    önceki grubu. AutoCAD'in geri alma yığınına dokunmaz (çizimcinin sonraki işlerini geri almamak için): grup
    kimliği xdata'dan okunur, yalnız o varlıklar silinir. `ai_temizle` bununla geri alınmaz; AutoCAD'de Ctrl+Z."""
    app, doc = ac.baglan()
    with ac.Yazma(app, doc):
        hepsi = ac.ai_varliklari(doc)
        if not hepsi:
            return {"silinen": 0, "not": "Çizimde AI yazması yok."}
        son = max(g for _, _, g in hepsi)
        silinen = 0
        for v, _, g in hepsi:
            if g == son:
                v.Erase()
                silinen += 1
    return {"silinen": silinen, "grup": son, "kalan_ai_varlik": len(hepsi) - silinen}


def main():
    mcp.run()


if __name__ == "__main__":
    main()
