"""Madencilik (F6): çıkarılmış Örnek Yapı çizimlerinden projeler arası tekrar eden kalıpları toplar.

Sayım birimi **proje**dir (bir projede 50 kez geçen değer 1 sayılır); her soydan yalnız güncel revizyon girer.
Gelen çizimi çıkarılmış projelerde müşteriden miras varlıklar dışarıda tutulur (karsilastir.miras_handlelari).
Dosya başına özet önbellekte (maden.json) saklanır; toplama yalnız bu özetleri okur.
"""
import hashlib
import json
import math
import pickle
import re
import statistics
from collections import Counter, defaultdict

from . import ayar, bicim, bolut, envanter, yol
from .cikarim import hat
from .karsilastir import gelen_ozeti, miras_handlelari, rev_farki, sablon
from .kural import motor
from .kural.genel import tum_varliklar

MADEN_SURUMU = 3
ESIK_EN_AZ = 3  # modele gösterilen satır en az bu kadar projede tekrar etmeli
YIL = re.compile(r"^[A-Z]+(\d{2})-")


def _yon(o):
    if o["tip"] not in ("dogrusal", "hizali"):
        return o["tip"]
    d = o["defpoints"]
    if len(d) < 3:
        return "?"
    dx, dy = abs(d[2][0] - d[1][0]), abs(d[2][1] - d[1][1])
    if dx >= 5 * dy:
        return "yatay"
    return "dikey" if dy >= 5 * dx else "egik"


def dosya_ozeti(veri, gelen=None):
    """Tek çizimin madenciliğe giren özeti (yalnız 'ornek' sınıfı varlıklar; miras varlıklar sayılır ama katılmaz)."""
    miras = miras_handlelari(veri, gelen)
    tablo_k = {k["ad"]: k for k in veri["tablolar"]["katmanlar"]}
    tablo_o = {s["ad"]: s for s in veri["tablolar"]["olcu_stilleri"]}
    tablo_y = {s["ad"]: s for s in veri["tablolar"]["yazi_stilleri"]}
    katman, yazi, olcu, notlar = {}, {}, {}, {}
    idx, n_varlik = {}, 0
    katman_adlari = frozenset(bicim.sade(k["ad"]) for k in veri["tablolar"]["katmanlar"])
    for g, v in tum_varliklar(veri):
        n_varlik += 1
        idx[v["h"]] = (g, v)
        if v["h"] in miras:
            continue
        antet = bolut.antet_mi(v, katman_adlari)
        k = katman.setdefault(v["k"], {"n": 0, "tip": Counter(), "renk": tablo_k.get(v["k"], {}).get("renk"),
                                       "lt": tablo_k.get(v["k"], {}).get("cizgi_tipi"),
                                       "gelen_adi": bool(gelen and bicim.sade(v["k"]) in gelen["katman"])})
        k["n"] += 1
        k["tip"][g] += 1
        if g == "metinler" and not antet:
            stil = v["stil"] or "Standard"  # MTEXT stil alanı boşsa AutoCAD Standard kullanır
            y = yazi.setdefault(stil, {"n": 0, "font": tablo_y.get(stil, {}).get("font", ""), "boy": Counter()})
            y["n"] += 1
            y["boy"][round(v["yukseklik"], 2)] += 1
        elif g == "olculer":
            st = tablo_o.get(v["stil"], {})
            o = olcu.setdefault(v["stil"], {"n": 0, "dimlfac": Counter(), "dimscale": st.get("dimscale"),
                                           "dimtxt": st.get("dimtxt"), "dimasz": st.get("dimasz")})
            o["n"] += 1
            o["dimlfac"][v["dimlfac_etkin"]] += 1
        metin = v.get("icerik_duz") or v.get("metin")
        if metin and g in ("metinler", "liderler") and not antet:
            s, d = sablon(metin)
            if s:
                n = notlar.setdefault(s, {"n": 0, "deger": Counter(), "h": v["h"], "ornek": metin[:140]})
                n["n"] += 1
                if d:
                    n["deger"][tuple(d)] += 1

    detaylar = detay_ozetleri(veri, idx, miras)
    kural = motor.denetle(veri, sirket_kurallari=False)["ozet"]["kural"]
    return {"surum": MADEN_SURUMU, "proje": veri["kaynak"].get("proje_kodu"), "yol": veri["kaynak"].get("yol"),
            "insunits": veri["baslik"]["insunits"], "n_varlik": n_varlik, "n_miras": len(miras),
            "suzuldu": bool(gelen), "kural": kural,
            "katman": {a: {**k, "tip": dict(k["tip"])} for a, k in katman.items()},
            "yazi": {a: {**y, "boy": [[b, n] for b, n in y["boy"].items()]} for a, y in yazi.items()},
            "olcu": {a: {**o, "dimlfac": [[b, n] for b, n in o["dimlfac"].items()]} for a, o in olcu.items()},
            "notlar": {s: {"n": n["n"], "h": n["h"], "ornek": n["ornek"], "deger": [[list(d), c] for d, c in n["deger"].items()]}
                       for s, n in notlar.items()},
            "detaylar": detaylar}


def detay_ozetleri(veri, idx=None, miras=frozenset()):
    """Her detayın tipi, ölçüleri ([yön, değer, en yakın not şablonu, handle]) ve not şablonları.

    Şirket kuralı 'detay_olcu' da bunu kullanır; bu yüzden kural motorunu çağırmaz.
    """
    if idx is None:
        idx = {v["h"]: (g, v) for g, v in tum_varliklar(veri)}
    detaylar = []
    for d in bolut.detaylar(veri):
        yazilar = [idx[h][1] for h in d["uyeler"].get("metinler", []) if h in idx and h not in miras]
        yazilar += [{"konum": idx[h][1]["ok_ucu"] or [0, 0], "icerik_duz": idx[h][1]["metin"], "yukseklik": 0}
                    for h in d["uyeler"].get("liderler", []) if h in idx and h not in miras and idx[h][1].get("metin")]
        notlu = [(y["konum"], sablon(y["icerik_duz"])[0]) for y in yazilar]
        notlu = [(p, s) for p, s in notlu if s and (not d["baslik"] or s != sablon(d["baslik"])[0])]
        olculer = []
        for h in d["uyeler"].get("olculer", []):
            if h not in idx or h in miras:
                continue
            o = idx[h][1]
            if o["olcum_olcekli"] is None:
                continue
            yakin = None
            if notlu and o["defpoints"]:
                p = o["defpoints"][-1]
                yakin = min(notlu, key=lambda x: math.hypot(x[0][0] - p[0], x[0][1] - p[1]))[1]
            olculer.append([_yon(o), round(o["olcum_olcekli"], 1), yakin, h])
        detaylar.append({"tip": d["tip"], "baslik": d["baslik"], "baslik_sablon": sablon(d["baslik"])[0] if d["baslik"] else None,
                         "olcek": d["olcek"], "guven": d["guven"], "bb": d["bb"], "olculer": olculer,
                         "notlar": sorted({s for _, s in notlu})})
    return detaylar


def _cikarimlar(rol):
    """Envanterde çıkarımı tamamlanmış kaynaklar: [(yol, proje, soy, rev, mtime, arsiv, önbellek klasörü)]."""
    db = envanter.baglan()
    satirlar = db.execute(
        "SELECT d.yol, d.proje, d.soy, d.rev, d.mtime, d.arsiv, c.sinif, c.sha1 FROM cikarim c JOIN dosya d ON d.yol = c.yol "
        "WHERE c.durum = 'tamam' AND c.rol IN (%s)" % ",".join("?" * len(rol)), rol).fetchall()
    db.close()
    return [(y, p, s, r, m, a, hat.onbellek_klasoru(sinif, sha1)) for y, p, s, r, m, a, sinif, sha1 in satirlar]


def _gelen_dosyalari():
    gelen_dosya = defaultdict(list)
    for y, p, *_, klasor in _cikarimlar(["gelen"]):
        gelen_dosya[p].append(klasor)
    return gelen_dosya


def _gelen(p, klasorler):
    """Projenin gelen özeti (imza kümesi büyük olduğu için diske alınır; dosya kümesi değişince yenilenir)."""
    if not klasorler:
        return None
    anahtar = hashlib.sha1("|".join(sorted(k.name for k in klasorler)).encode()).hexdigest()[:12]
    hedef = yol.yazma_hedefi(ayar.PROJE_KOKU / "onbellek" / "yasak" / "_gelen" / f"{p}-{anahtar}.pkl")
    if hedef.exists():
        with open(hedef, "rb") as f:
            return pickle.load(f)
    g = gelen_ozeti(hat.yukle(k) for k in klasorler)
    hedef.parent.mkdir(parents=True, exist_ok=True)
    with open(hedef, "wb") as f:
        pickle.dump(g, f)
    return g


def ozetleri_uret(yenile=False, ilerleme=200):
    """Her güncel Örnek Yapı çizimi için maden.json üretir (varsa atlar). Döndürür: özet listesi."""
    gelen_dosya = _gelen_dosyalari()
    gelen_onbellek = {}
    ozetler = []
    guncel = _cikarimlar(["guncel"])
    for i, (y, p, soy, rev, mtime, arsiv, klasor) in enumerate(guncel, 1):
        hedef = klasor / "maden.json"
        if hedef.exists() and not yenile:
            o = json.loads(hedef.read_text(encoding="utf-8"))
            if o.get("surum") == MADEN_SURUMU:
                ozetler.append(o)
                continue
        try:
            veri = hat.yukle(klasor)
            if p not in gelen_onbellek:
                gelen_onbellek[p] = _gelen(p, gelen_dosya.get(p))
            o = dosya_ozeti(veri, gelen_onbellek[p])
            o["proje"] = o["proje"] or p
        except Exception as e:
            print(f"  özet üretilemedi ({e.__class__.__name__}) — dosya {i}", flush=True)
            continue
        yol.yazma_hedefi(hedef).write_text(json.dumps(o, ensure_ascii=False), encoding="utf-8")
        ozetler.append(o)
        if i % ilerleme == 0:
            print(f"  özet {i}/{len(guncel)}", flush=True)
    return ozetler


def _yil(proje):
    m = YIL.match(proje or "")
    return 2000 + int(m.group(1)) if m else None


def _mod(sayac):
    return sayac.most_common(1)[0][0] if sayac else None


def topla(ozetler):
    """Projeler arası toplam. Her anahtar için: geçtiği proje kümesi + en sık değerler + örnek."""
    projeler = {o["proje"] for o in ozetler}
    T = {"n_proje": len(projeler), "n_dosya": len(ozetler), "yillar": dict(Counter(_yil(p) for p in projeler)),
         "n_suzulen_proje": len({o["proje"] for o in ozetler if o["suzuldu"]})}

    kat = defaultdict(lambda: {"p": set(), "dosya": 0, "n": 0, "ad": Counter(), "renk": Counter(), "lt": Counter(),
                               "tip": Counter(), "gelen_adi": set()})
    yaz = defaultdict(lambda: {"p": set(), "n": 0, "ad": Counter(), "font": Counter(), "boy": Counter()})
    boy = defaultdict(set)
    olc = defaultdict(lambda: {"p": set(), "n": 0, "ad": Counter(), "dimlfac": Counter(), "dimscale": Counter(),
                               "dimtxt": Counter(), "dimasz": Counter()})
    lfac = defaultdict(set)
    nt = defaultdict(lambda: {"p": set(), "n": 0, "deger": defaultdict(set), "ornek": [], "metin": None})
    bas = defaultdict(lambda: {"p": set(), "n": 0, "tip": None, "ornek": None})
    tip_p = defaultdict(set)
    tip_n = Counter()
    sabit = defaultdict(lambda: {"p": set(), "yakin": Counter(), "ornek": []})
    tip_not = defaultdict(lambda: {"p": set()})
    kural = defaultdict(lambda: {"p": set(), "dosya": 0, "adetler": []})
    birim = defaultdict(set)
    sifir_oran = []

    for o in ozetler:
        p = o["proje"]
        birim[o["insunits"]].add(p)
        for ad, k in o["katman"].items():
            a = kat[bicim.sade(ad)]
            a["p"].add(p)
            a["dosya"] += 1
            a["n"] += k["n"]
            a["ad"][ad] += 1
            a["renk"][k["renk"]] += 1
            a["lt"][k["lt"]] += 1
            a["tip"].update(k["tip"])
            if k["gelen_adi"]:
                a["gelen_adi"].add(p)
        ornek_n = sum(k["n"] for k in o["katman"].values())
        if ornek_n:
            sifir_oran.append(o["katman"].get("0", {}).get("n", 0) / ornek_n)
        for ad, y in o["yazi"].items():
            a = yaz[bicim.sade(ad)]
            a["p"].add(p)
            a["n"] += y["n"]
            a["ad"][ad] += 1
            a["font"][bicim.sade(y["font"] or "")] += 1
            for b, n in y["boy"]:
                a["boy"][b] += n
                boy[b].add(p)
        for ad, s in o["olcu"].items():
            a = olc[bicim.sade(ad)]
            a["p"].add(p)
            a["n"] += s["n"]
            a["ad"][ad] += 1
            for f, n in s["dimlfac"]:
                a["dimlfac"][f] += n
                lfac[f].add(p)
            for alan in ("dimscale", "dimtxt", "dimasz"):
                a[alan][s[alan]] += 1
        for s, n in o["notlar"].items():
            a = nt[s]
            a["p"].add(p)
            a["n"] += n["n"]
            a["metin"] = a["metin"] or n["ornek"]
            for d, _ in n["deger"]:
                a["deger"][tuple(d)].add(p)
            if len(a["ornek"]) < 3 and p not in [x[0] for x in a["ornek"]]:
                a["ornek"].append((p, o["yol"], n["h"]))
        for d in o["detaylar"]:
            if d["baslik_sablon"]:
                b = bas[d["baslik_sablon"]]
                b["p"].add(p)
                b["n"] += 1
                b["tip"] = d["tip"]
                b["ornek"] = b["ornek"] or d["baslik"]
            if not d["tip"]:
                continue
            tip_p[d["tip"]].add(p)
            tip_n[d["tip"]] += 1
            for yon, deger, yakin, h in d["olculer"]:
                a = sabit[(d["tip"], yon, deger)]
                a["p"].add(p)
                if yakin:
                    a["yakin"][yakin] += 1
                if len(a["ornek"]) < 3 and p not in [x[0] for x in a["ornek"]]:
                    a["ornek"].append((p, o["yol"], h))
            for s in d["notlar"]:
                tip_not[(d["tip"], s)]["p"].add(p)
        for k, n in o["kural"].items():
            kural[k]["p"].add(p)
            kural[k]["dosya"] += 1
            kural[k]["adetler"].append(n)

    son = {p for p in projeler if (_yil(p) or 0) >= max(y for y in T["yillar"] if y) - 1}

    def satir(a):
        return {"n_proje": len(a["p"]), "son2yil": len(a["p"] & son), "projeler": sorted(a["p"])}

    T["n_son2yil"] = len(son)
    T["katman"] = sorted(({"ad": _mod(a["ad"]), **satir(a), "dosya": a["dosya"], "varlik": a["n"], "renk": _mod(a["renk"]),
                           "cizgi_tipi": _mod(a["lt"]), "tip": dict(a["tip"]), "gelen_adi": len(a["gelen_adi"])}
                          for a in kat.values()), key=lambda x: -x["n_proje"])
    T["yazi_stili"] = sorted(({"ad": _mod(a["ad"]), **satir(a), "yazi": a["n"], "font": _mod(a["font"]),
                               "boylar": a["boy"].most_common(5)} for a in yaz.values()), key=lambda x: -x["n_proje"])
    T["yazi_boyu"] = sorted(({"boy": b, "n_proje": len(p), "son2yil": len(p & son), "projeler": sorted(p)} for b, p in boy.items()),
                            key=lambda x: -x["n_proje"])
    T["olcu_stili"] = sorted(({"ad": _mod(a["ad"]), **satir(a), "olcu": a["n"], "dimlfac": a["dimlfac"].most_common(4),
                               "dimscale": _mod(a["dimscale"]), "dimtxt": _mod(a["dimtxt"]), "dimasz": _mod(a["dimasz"])}
                              for a in olc.values()), key=lambda x: -x["n_proje"])
    T["dimlfac"] = sorted(({"dimlfac": f, "n_proje": len(p), "son2yil": len(p & son), "projeler": sorted(p)} for f, p in lfac.items()),
                          key=lambda x: -x["n_proje"])
    T["not"] = sorted(({"sablon": s, "ornek_metin": a["metin"], **satir(a), "adet": a["n"],
                        "degerler": sorted(([list(d), len(pp)] for d, pp in a["deger"].items()), key=lambda x: -x[1])[:6],
                        "ornek": a["ornek"]} for s, a in nt.items() if len(a["p"]) >= 2), key=lambda x: -x["n_proje"])
    T["baslik"] = sorted(({"sablon": s, "ornek": a["ornek"], "tip": a["tip"], **satir(a), "adet": a["n"]}
                          for s, a in bas.items()), key=lambda x: -x["n_proje"])
    T["detay_tipi"] = sorted(({"tip": t, "n_proje": len(p), "son2yil": len(p & son), "detay": tip_n[t], "projeler": sorted(p)}
                              for t, p in tip_p.items()), key=lambda x: -x["n_proje"])
    T["sabit_olcu"] = sorted(({"tip": t, "yon": y, "deger": d, **satir(a), "tip_proje": len(tip_p[t]),
                               "oran": round(len(a["p"]) / len(tip_p[t]), 2), "yakin_not": a["yakin"].most_common(2),
                               "ornek": a["ornek"]} for (t, y, d), a in sabit.items() if len(a["p"]) >= 2),
                             key=lambda x: (-x["oran"], -x["n_proje"]))
    T["tip_not"] = sorted(({"tip": t, "sablon": s, "n_proje": len(a["p"]), "tip_proje": len(tip_p[t]),
                            "oran": round(len(a["p"]) / len(tip_p[t]), 2), "projeler": sorted(a["p"])}
                           for (t, s), a in tip_not.items() if len(a["p"]) >= 2), key=lambda x: (-x["oran"], -x["n_proje"]))
    T["kural"] = sorted(({"kural": k, "n_proje": len(a["p"]), "dosya": a["dosya"], "ortanca": statistics.median(a["adetler"]),
                          "toplam": sum(a["adetler"])} for k, a in kural.items()), key=lambda x: -x["n_proje"])
    T["birim"] = sorted(([b, len(p)] for b, p in birim.items()), key=lambda x: -x[1])
    sayilar = [len(o["detaylar"]) for o in ozetler]
    tum = [d for o in ozetler for d in o["detaylar"]]
    T["bolut"] = {"dosya": len(ozetler), "detaysiz_dosya": sayilar.count(0), "tek_detay": sayilar.count(1),
                  "ortanca_detay": statistics.median(sayilar) if sayilar else 0, "en_cok": max(sayilar, default=0),
                  "detay": len(tum), "baslikli": sum(1 for d in tum if d["baslik"]), "tipli": sum(1 for d in tum if d["tip"]),
                  "olculu": sum(1 for d in tum if d["olculer"])}
    T["sifir_katman_ortanca_oran"] = round(statistics.median(sifir_oran), 3) if sifir_oran else None
    return T


def revizyon_madeni():
    """Eksen B: her soyda ardışık revizyon çiftlerinin farkı; projeler arası toplanır."""
    soylar = defaultdict(list)
    for y, p, soy, rev, mtime, arsiv, klasor in _cikarimlar(["guncel", "rev"]):
        soylar[(p, soy)].append((rev, mtime, y, klasor))
    cift = karsilastirilan = 0
    kural = defaultdict(lambda: {"azaldi_p": set(), "azaldi_cift": 0, "azalan": 0, "artti_cift": 0})
    notd = defaultdict(lambda: {"p": set(), "gecis": Counter()})
    olcu_p, override = set(), defaultdict(lambda: {"p": set(), "n": 0})
    tasima = defaultdict(lambda: {"p": set(), "n": 0})
    hacim = Counter()
    for (p, soy), uyeler in soylar.items():
        if len(uyeler) < 2:
            continue
        uyeler.sort()
        for (r1, m1, y1, k1), (r2, m2, y2, k2) in zip(uyeler, uyeler[1:]):
            try:
                f = rev_farki(hat.yukle(k1), hat.yukle(k2))
            except Exception:
                continue
            cift += 1
            for k in set(f["kural_eski"]) | set(f["kural_yeni"]):
                e, yn = f["kural_eski"].get(k, 0), f["kural_yeni"].get(k, 0)
                if yn < e:
                    kural[k]["azaldi_p"].add(p)
                    kural[k]["azaldi_cift"] += 1
                    kural[k]["azalan"] += e - yn
                elif yn > e:
                    kural[k]["artti_cift"] += 1
            if not f["karsilastirilabilir"]:
                continue
            karsilastirilan += 1
            for alan in ("eklenen", "silinen", "degisen"):
                for g, n in f[alan].items():
                    hacim[(alan, g)] += n
            for s, d1, d2 in f["not_degisim"]:
                notd[s]["p"].add(p)
                notd[s]["gecis"][(tuple(d1), tuple(d2))] += 1
            if f["olcu_degisim"]:
                olcu_p.add(p)
            for e, yn, n in f["override"]:
                override[(e, yn)]["p"].add(p)
                override[(e, yn)]["n"] += n
            for e, yn, n in f["katman_tasima"]:
                tasima[(e, yn)]["p"].add(p)
                tasima[(e, yn)]["n"] += n
    return {
        "cift": cift, "karsilastirilan": karsilastirilan, "olcu_degisen_proje": len(olcu_p),
        "hacim": [[a, g, n] for (a, g), n in hacim.most_common()],
        "kural": sorted(({"kural": k, "n_proje": len(a["azaldi_p"]), "azalan_cift": a["azaldi_cift"], "azalan": a["azalan"],
                          "artan_cift": a["artti_cift"]} for k, a in kural.items()), key=lambda x: -x["n_proje"]),
        "not": sorted(({"sablon": s, "n_proje": len(a["p"]), "projeler": sorted(a["p"]),
                        "gecisler": [[list(e), list(y), n] for (e, y), n in a["gecis"].most_common(4)]}
                       for s, a in notd.items()), key=lambda x: -x["n_proje"]),
        "override": sorted(({"eski": e, "yeni": y, "n_proje": len(a["p"]), "adet": a["n"]} for (e, y), a in override.items()),
                           key=lambda x: -x["n_proje"]),
        "katman_tasima": sorted(({"eski": e, "yeni": y, "n_proje": len(a["p"]), "adet": a["n"], "projeler": sorted(a["p"])}
                                 for (e, y), a in tasima.items()), key=lambda x: -x["n_proje"]),
    }


def gelen_farki(ozetler):
    """Eksen A, not düzeyi: aynı şablon hem gelende hem Örnek Yapı'da var ama Örnek Yapı farklı değer yazmış (düzeltme adayı)."""
    gelen_dosya = _gelen_dosyalari()
    fark = defaultdict(lambda: {"p": set(), "gecis": Counter()})
    miras_oran = []
    for p, klasorler in gelen_dosya.items():
        try:
            g = _gelen(p, klasorler)
        except Exception:
            continue
        for o in (x for x in ozetler if x["proje"] == p):
            if o["n_varlik"]:
                miras_oran.append(o["n_miras"] / o["n_varlik"])
            for s, n in o["notlar"].items():
                if s not in g["not"]:
                    continue
                ornek = {tuple(d) for d, _ in n["deger"]}
                yeni = ornek - g["not"][s]
                if yeni and g["not"][s]:
                    fark[s]["p"].add(p)
                    for d in yeni:
                        fark[s]["gecis"][(tuple(sorted(g["not"][s])[0]), d)] += 1
    return {"n_proje": len(gelen_dosya), "miras_ortanca": round(statistics.median(miras_oran), 3) if miras_oran else None,
            "miras_dosya": len(miras_oran),
            "not": sorted(({"sablon": s, "n_proje": len(a["p"]), "projeler": sorted(a["p"]),
                            "gecisler": [[list(e), list(y), n] for (e, y), n in a["gecis"].most_common(4)]}
                           for s, a in fark.items()), key=lambda x: -x["n_proje"])}


def hepsi(yenile=False):
    """Tam madencilik: özetler + projeler arası toplam + revizyon farkı + gelen farkı. Toplam yerelde saklanır."""
    ozetler = ozetleri_uret(yenile=yenile)
    T = topla(ozetler)
    R = revizyon_madeni()
    G = gelen_farki(ozetler)
    hedef = yol.yazma_hedefi(ayar.PROJE_KOKU / "onbellek" / "yasak" / "_maden" / "toplam.json")
    hedef.parent.mkdir(parents=True, exist_ok=True)
    hedef.write_text(json.dumps({"T": T, "R": R, "G": G}, ensure_ascii=False), encoding="utf-8")
    return T, R, G


def esikli_yazdir(T, R, G, esik=3, n=40):
    """Modelin görebileceği özet: yalnız en az 'esik' projede tekrar eden satırlar; proje adı ve dosya yolu yok."""
    esik = max(ESIK_EN_AZ, esik)  # eşik kodda korunur: daha düşüğü tek projeye özgü içeriği modele gösterir

    def tablo(baslik, satirlar, bicimle, azami=n):
        satirlar = [s for s in satirlar if s.get("n_proje", esik) >= esik][:azami]
        print(f"\n== {baslik} ({len(satirlar)} satır, eşik {esik} proje)")
        for s in satirlar:
            print("  " + bicimle(s))

    print(f"Proje {T['n_proje']} | dosya {T['n_dosya']} | yıllar {sorted((y, c) for y, c in T['yillar'].items() if y)} | "
          f"son 2 yıl {T['n_son2yil']} proje | gelen süzmesi yapılan {T['n_suzulen_proje']} proje")
    print(f"Birim (INSUNITS -> proje): {T['birim']} | '0' katmanı ortanca oranı: {T['sifir_katman_ortanca_oran']}")
    print(f"Detay ayırma: {T['bolut']}")
    tablo("Kural bulguları (güncel dosyalarda)", T["kural"],
          lambda s: f"{s['kural']}: {s['n_proje']} proje, {s['dosya']} dosya, ortanca {s['ortanca']}, toplam {s['toplam']}")
    tablo("Katmanlar", T["katman"], lambda s: f"{s['ad']!r}: {s['n_proje']} proje (son2y {s['son2yil']}), renk {s['renk']}, "
          f"{s['cizgi_tipi']}, {s['varlik']} varlık, müşteri katmanı adı {s['gelen_adi']} projede", 60)
    tablo("Yazı stilleri", T["yazi_stili"], lambda s: f"{s['ad']!r}: {s['n_proje']} proje, font {s['font']!r}, boylar {s['boylar'][:3]}", 15)
    tablo("Yazı boyları", T["yazi_boyu"], lambda s: f"{s['boy']}: {s['n_proje']} proje (son2y {s['son2yil']})", 15)
    tablo("Ölçü stilleri", T["olcu_stili"], lambda s: f"{s['ad']!r}: {s['n_proje']} proje, dimlfac {s['dimlfac'][:3]}, "
          f"dimscale {s['dimscale']}, dimtxt {s['dimtxt']}, dimasz {s['dimasz']}", 15)
    tablo("DIMLFAC", T["dimlfac"], lambda s: f"{s['dimlfac']}: {s['n_proje']} proje", 12)
    tablo("Sayılı notlar", [s for s in T["not"] if "#" in s["sablon"]],
          lambda s: f"{s['sablon']!r}: {s['n_proje']} proje; değerler {[(d, c) for d, c in s['degerler'][:3]]}", 60)
    tablo("Sayısız notlar", [s for s in T["not"] if "#" not in s["sablon"]], lambda s: f"{s['sablon']!r}: {s['n_proje']} proje", 40)
    tablo("Detay tipleri", T["detay_tipi"], lambda s: f"{s['tip']}: {s['n_proje']} proje, {s['detay']} detay", 40)
    tablo("Başlıklar", T["baslik"], lambda s: f"{s['sablon']!r} -> {s['tip']}: {s['n_proje']} proje", 60)
    tablo("Sabit ölçü adayları", [s for s in T["sabit_olcu"] if s["oran"] >= 0.3],
          lambda s: f"{s['tip']} {s['yon']} {s['deger']}: {s['n_proje']}/{s['tip_proje']} proje; yakın not {s['yakin_not'][:1]}", 60)
    tablo("Tipe bağlı notlar", [s for s in T["tip_not"] if s["oran"] >= 0.3],
          lambda s: f"{s['tip']}: {s['sablon']!r} {s['n_proje']}/{s['tip_proje']}", 40)
    print(f"\n== Revizyon farkı: {R['cift']} çift, {R['karsilastirilan']} handle ile karşılaştırılabildi; "
          f"ölçüsü değişen proje {R['olcu_degisen_proje']}; hacim {R['hacim'][:9]}")
    tablo("Revizyonda azalan kural bulguları", R["kural"], lambda s: f"{s['kural']}: {s['n_proje']} projede azaldı "
          f"({s['azalan_cift']} çift, {s['azalan']} bulgu); arttığı çift {s['artan_cift']}")
    tablo("Override geçişleri", R["override"], lambda s: f"{s['eski']} -> {s['yeni']}: {s['n_proje']} proje, {s['adet']} ölçü")
    tablo("Revizyonda değeri değişen notlar", R["not"], lambda s: f"{s['sablon']!r}: {s['n_proje']} proje; {s['gecisler'][:2]}")
    tablo("Katman taşıma", R["katman_tasima"], lambda s: f"{s['eski']!r} -> {s['yeni']!r}: {s['n_proje']} proje, {s['adet']} varlık")
    print(f"\n== Gelen ↔ Örnek Yapı: {G['n_proje']} projede gelen çizim çıkarıldı; Örnek Yapı dosyalarında miras varlık ortanca oranı "
          f"{G['miras_ortanca']} ({G['miras_dosya']} dosya)")
    tablo("Gelenden farklı yazılan not değerleri", G["not"], lambda s: f"{s['sablon']!r}: {s['n_proje']} proje; {s['gecisler'][:2]}")