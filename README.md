# Çizim İstasyonu

AutoCAD çizimlerini (DWG) **yerel kopya** üzerinde okuyan, çizim standartlarına göre denetleyen ve bulguları işaretleyen araç seti.
Kaynak dosyalara ve ağ paylaşımına hiçbir zaman yazmaz.

## Ne yapar

- **Çıkarım:** DWG → DXF (AutoCAD `accoreconsole`) → normalize JSON (katman, yazı, ölçü, blok, geometri); önbellekli.
- **Denetim:** genel kurallar (elle yazılmış / patlatılmış ölçü, `0` / `Defpoints` katmanı, kapanmamış polyline, üst üste varlık,
  uzak geometri, eksik font, xref …) ve onaylı şirket kuralları; rapor (HTML / XLSX) ve işaret çizimi üretir.
- **Madencilik:** geçmiş çizimlerden projeler arası tekrar eden kalıpları (katman adları, not şablonları, sabit ölçüler) toplar ve
  çizimcinin karar vereceği bir **Onay Listesi** (XLSX) üretir; onaylanan satırlar kurala dönüşür.
- **Envanter ve karşılaştırma:** proje klasörlerindeki DWG dökümü, revizyon soyları, gelen (müşteri) ↔ kendi çizim karşılaştırması.
- **Kütüphane:** onaylı tanımlardan şablon çizim (`.dwt`), detay bloğu ve pafta üretimi.
- **Canlı oturum:** açık AutoCAD oturumunda (COM) yalnız öneri / işaret katmanlarına çizen bir MCP sunucusu.
- **Güvenlik:** sunucu yalnız okunur, yazma yalnız izinli yerel köklere; gizlilik sınıfına göre modele gösterilen içerik sınırlanır.

## Teknolojiler

- Python 3.10+, ezdxf, PyYAML, openpyxl, PyMuPDF
- pywin32 (AutoCAD COM), MCP Python SDK
- AutoCAD Core Console (çıkarım ve çıktı için)

## Kurulum

```powershell
powershell -ExecutionPolicy Bypass -File .\kur.ps1
```

ya da elle:

```bash
python -m pip install -r requirements.txt
python -X utf8 -m cizim kontrol <cizim.dwg>
```

Yapılandırma `ayar.yaml` içindedir (çalışma klasörü, AutoCAD yolu, `<SUNUCU_IP>` ve izinli paylaşımlar);
`CIZIM_AYAR` ortam değişkeni başka bir ayar dosyası gösterebilir. Gizlilik kuralları `veri/gizlilik.yaml` dosyasındadır.

Testler (AutoCAD gerektirmeyenler): `python -X utf8 -m unittest testler.test_cekirdek testler.test_canli`

## Veri

Depo **örnek verilerle çalışır**: testler ezdxf ile üretilen küçük yapay çizimler kullanır; ayar ve gizlilik dosyalarındaki
sunucu, paylaşım ve yol değerleri yer tutucudur. Gerçek çizim, proje ya da kişi verisi içermez.
