[← Back to README](../README.md)

# Safety model

## Safety rules and how they are enforced

| Rule | Where it is enforced | Test |
|---|---|---|
| The server is read-only: nothing is written to a network path | `cizim/yol.py` `yazma_hedefi` rejects UNC paths (`\server\…`, `\?\UNC\…`, `//server/…`) | `GuvenlikTesti.test_ag_yoluna_yazilmaz` |
| Writes go only to permitted local roots | `cizim/yol.py` `yazma_hedefi`; e.g. `cizim/` and `C:\Windows\Temp` are refused, `cikti/` is allowed | `GuvenlikTesti.test_izinli_kok_disina_yazilmaz` |
| Forbidden or unknown shares are never read | `cizim/yol.py` `kaynak_denetle`: only `izinli_paylasimlar` from `ayar.yaml` on the configured server | `GuvenlikTesti.test_yasak_paylasim_okunmaz` |
| The source is read once and copied to the working root; nothing is written to it | `cizim/yol.py` (local working copy) | `TohumTesti.test_kaynak_degismez` (needs AutoCAD) |
| AutoCAD Core Console runs only inside the working root, with ASCII scripts | `cizim/acad/calistir.py` | `GuvenlikTesti.test_konsol_yalniz_calisma_kokunde`, `test_betik_ascii_olmali` |
| Content shown to the model is limited by confidentiality class | `cizim/gizlilik.py` + `veri/gizlilik.yaml`: `yasak` → counts only, `veri` → text / dimension content, `acik` → content + images; default is `yasak` | `GuvenlikTesti.test_gizlilik_varsayilani_yasak` |
| Every time content is shown to the model it is logged | `gizlilik.gunluge_yaz` → `veri/gonderim_gunlugu.jsonl` | `HizliTest.test_acik_belge_icerik_dondurur_ve_gunluge_yazar` |
| Mining output shown to the model needs at least 3 projects | `cizim/maden.py` `ESIK_EN_AZ = 3`; a lower `--esik` is raised back to 3 | `OnayTesti.test_madencilik_esigi_dusurulemez` |
| Live session draws only on `_AI-HATA` / `_AI-ONERI`, tagged with `ORNEK_AI` xdata | `cizim/canli/sunucu.py` | `CanliTest.test_03_oneri_ciz_yalniz_ai_katmaninda_ve_etiketli` (needs AutoCAD) |
| Live session never saves, opens or closes the document and sends no commands or LISP | `cizim/canli/sunucu.py` (no such tool exists) | `HizliTest.test_arac_listesi_kaydet_ac_komut_icermez`, `test_kaynakta_yasak_com_cagrisi_yok`, `CanliTest.test_99_hicbir_arac_belgeyi_kaydetmedi` |
| Live session removes only what it drew itself | `ai_temizle` / `geri_al` act on `ORNEK_AI` entities only | `CanliTest.test_08_ai_temizle_yalniz_ai_varliklarini_siler` (needs AutoCAD) |
| An unsaved (untitled) document cannot be classified and counts as `yasak` | `cizim/canli/sunucu.py` | `HizliTest.test_adsiz_belge_yasak_sayilir` |

`cizim/yol.py` is the primary guard. `kur.ps1` also installs a Claude Code `PreToolUse` hook
(`.claude/hooks/kaynak_koruma.py`) as a second line; the hook cannot see inside script files.

## Data

The repository **runs on sample data**: the tests use small synthetic drawings generated with ezdxf; the server, share and path
values in the settings and confidentiality files are placeholders. It contains no real drawing, project or personal data.

[← Back to README](../README.md)
