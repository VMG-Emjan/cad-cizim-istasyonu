"""PreToolUse hook: korunan ağ paylaşımlarını salt-okunur tutar.

Write/Edit/NotebookEdit: hedef yol korunan paylaşımdaysa reddeder.
Bash/PowerShell: komut korunan paylaşımı anıyorsa ve aynı komut parçasında yazma, silme,
taşıma, yeniden adlandırma ya da paylaşıma kopyalama varsa reddeder. Paylaşıma `cd` yapmayı da
reddeder (sonraki komutlardaki göreli yollar paylaşıma düşmesin diye).
Okuma, listeleme ve paylaşımdan yerele kopyalama serbesttir.
Beklenmeyen bir hata olursa ve girdi paylaşımı anıyorsa reddeder (güvenli taraf).

Çizim İstasyonu kopyası (kaynak: ~/.claude/hooks/kaynak_koruma.py). Farkları:
- Sunucunun tamamı korunur, her oturumda geçerlidir.
- Okuma yasakları: hassas paylaşımlar (yasak_1 / yasak_2) ve 'yasak' sınıfındaki önbellek ile çıktılar
  (Read/Grep/Glob ve kabuk komutları). Asıl koruma cizim/yol.py ve cizim/gizlilik.py'dedir; bu ikinci hattır.
"""
import json, re, string, sys

KORUNAN = [r"\\<SUNUCU_IP>"]
# Boş liste = her oturumda geçerli.
OTURUMLAR = []
OKUMA_YASAK = re.compile(
    r"\\+<sunucu_ip>\\+(yasak_1|yasak_2)(?![\w])|"
    r"(?<![\w])(onbellek|cikti)\\+yasak(?![\w])"
)


def normal(s):
    s = s.replace("/", "\\").lower()
    s = re.sub(r"^\\\\\?\\unc\\", r"\\\\", s)
    s = s.replace("\\\\?\\unc\\", "\\\\")
    return s


def eslesen_suruculer():
    """Korunan paylaşıma bağlanmış sürücü harfleri (ör. Z:)."""
    harfler = []
    try:
        import ctypes
        mpr = ctypes.WinDLL("mpr")
        for h in string.ascii_uppercase:
            buf = ctypes.create_unicode_buffer(1024)
            n = ctypes.c_ulong(1024)
            if mpr.WNetGetConnectionW(f"{h}:", buf, ctypes.byref(n)) == 0:
                hedef = normal(buf.value).rstrip("\\")
                for k in KORUNAN:
                    kk = normal(k)
                    if hedef == kk or kk.startswith(hedef + "\\") or hedef.startswith(kk + "\\"):
                        harfler.append(h.lower())
    except Exception:
        pass
    return harfler


def desenler():
    d = []
    for k in KORUNAN:
        parca = [re.escape(p) for p in normal(k).strip("\\").split("\\")]
        d.append(r"\\{1,}" + r"\\+".join(parca))
    for h in eslesen_suruculer():
        d.append(rf"(?<![a-z]){h}:")
    return re.compile("|".join(d))


YIKICI = [
    # PowerShell
    "remove-item", "ri", "rm", "del", "erase", "rd", "rmdir",
    "move-item", "mi", "mv", "move",
    "rename-item", "rni", "ren", "rename",
    "set-content", "sc", "add-content", "ac", "clear-content", "clc", "out-file",
    "new-item", "ni", "mkdir", "md", "tee-object", "tee",
    "export-csv", "export-clixml", "set-itemproperty", "sp", "clear-itemproperty",
    "set-acl", "set-item", "si", "clear-item", "cli", "new-itemproperty",
    "expand-archive", "compress-archive",
    # cmd / Windows araçları
    "icacls", "cacls", "attrib", "takeown", "compact", "cipher", "format", "mklink",
    # Unix
    "touch", "chmod", "chown", "truncate", "shred", "unlink", "ln", "dd", "install",
]
KOPYA = ["copy-item", "cpi", "copy", "cp", "xcopy", "robocopy", "rsync", "7z", "rar", "winrar", "tar", "unzip"]
CD = ["cd", "chdir", "set-location", "sl", "push-location", "pushd"]
IC_KABUK = ["cmd", "powershell", "pwsh", "bash", "sh", "iex", "invoke-expression", "start-process", "saps",
            "start", "invoke-command", "icm", "wsl", "xargs", "eval", "source"]
NET_YAZMA = re.compile(
    r"::\s*(delete|move|copy|replace|writeall\w*|appendall\w*|create\w*|setattributes|setlastwritetime\w*|"
    r"setcreationtime\w*|setlastaccesstime\w*|encrypt|decrypt|open(write)?)\s*\(|"
    r"\.(delete|moveto|copyto|create|createsubdirectory|openwrite|appendtext|createtext|encrypt|decrypt)\s*\(|"
    r"\.(attributes|lastwritetime\w*|creationtime\w*|lastaccesstime\w*|isreadonly)\s*=(?!=)"
)


def tirnak_sil(s):
    return re.sub(r"\"[^\"]*\"|'[^']*'", " \x00 ", s)


def parcala(komut):
    """Komutu | ; && || ve satır sonlarından böler (tırnak içine dokunmadan)."""
    out, cur, q = [], "", None
    i = 0
    while i < len(komut):
        c = komut[i]
        if q:
            cur += c
            if c == q:
                q = None
        elif c in "\"'":
            q = c
            cur += c
        elif c in "|;\n\r&":
            out.append(cur)
            cur = ""
            if komut[i:i + 2] in ("||", "&&"):
                i += 1
        else:
            cur += c
        i += 1
    out.append(cur)
    return [p for p in out if p.strip()]


def kelime(fiiller, metin):
    return re.search(r"(?<![\w.\-\\/$:])(" + "|".join(re.escape(f) for f in fiiller) + r")(?![\w.\-])", metin)


def argumanlar(parca):
    return [a.strip("\"'") for a in re.findall(r"\"[^\"]*\"|'[^']*'|\S+", parca)]


def kopya_hedefi_korunan(parca, pat):
    arg = argumanlar(parca)
    if not arg:
        return False
    fiil = arg[0].lower()
    # -Destination / -dest açıkça verildiyse
    for i, a in enumerate(arg):
        if a.lower().startswith("-dest") and i + 1 < len(arg):
            return bool(pat.search(normal(arg[i + 1]))) or "$" in arg[i + 1]
    konum = [a for a in arg[1:] if not a.startswith(("-", "/")) or re.match(r"^/{2}|^/[a-z]/", a.lower())]
    konum = [a for a in konum if not re.match(r"^/[a-z]{1,4}$", a.lower())]
    if fiil == "robocopy":
        hedef = konum[1] if len(konum) > 1 else ""
        return bool(pat.search(normal(hedef))) or bool(re.search(r"/(mir|move|mov|purge)\b", parca.lower()))
    if fiil in ("7z", "rar", "winrar", "tar", "unzip"):
        return True  # arşiv araçları paylaşım anılan bir komutta hiç çalışmasın
    hedef = konum[-1] if len(konum) > 1 else ""
    # hedef değişkense ($x) nereye yazdığı bilinemez; paylaşımı anan komutta reddet
    return bool(pat.search(normal(hedef))) or "$" in hedef


PY_YAZMA = re.compile(
    r"open\([^)]*['\"][rb]*[wax+]|\.unlink|os\.remove|os\.rename|os\.replace|os\.rmdir|os\.makedirs|os\.mkdir|"
    r"shutil\.|\.rmdir|\.mkdir|write_text|write_bytes|\.rename\(|\.replace\(|\.touch\(|\.save\(|to_csv|to_excel"
)


def reddet(neden):
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": "KAYNAK KORUMA: " + neden + " Korunan paylaşım salt-okunur: " + ", ".join(KORUNAN),
        }
    }, ensure_ascii=True))  # \u kaçışlı: Windows konsol kod sayfasından bağımsız
    sys.exit(0)


def okuma_reddet(neden):
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": "GİZLİLİK: " + neden,
        }
    }, ensure_ascii=True))
    sys.exit(0)


def denetle(veri):
    arac = veri.get("tool_name", "")
    girdi = veri.get("tool_input", {}) or {}
    pat = desenler()

    if arac in ("Read", "Grep", "Glob"):
        hedef = normal(" ".join(str(girdi.get(a) or "") for a in ("file_path", "path", "pattern", "glob")))
        if OKUMA_YASAK.search(hedef):
            okuma_reddet("hassas paylaşımlar ve 'yasak' sınıfındaki çizim verisi okunamaz.")
        return
    if arac in ("Bash", "PowerShell") and OKUMA_YASAK.search(normal(girdi.get("command", "") or "")):
        okuma_reddet("Komut hassas bir paylaşımı ya da 'yasak' sınıfındaki çizim verisini anıyor.")

    if arac in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        yol = girdi.get("file_path") or girdi.get("notebook_path") or ""
        if pat.search(normal(yol)):
            reddet(f"{arac} aracı korunan paylaşıma yazamaz.")
        return

    if arac not in ("Bash", "PowerShell"):
        return
    komut = girdi.get("command", "") or ""
    n_tum = normal(komut)
    if not pat.search(n_tum):
        return

    # Paylaşım komutun herhangi bir yerinde geçiyorsa BÜTÜN komut taranır: yol bir değişkene
    # atanıp başka bir parçada kullanılabilir ($r="\\..."; Remove-Item $r).
    t_tum = tirnak_sil(n_tum)
    if kelime(["powershell", "pwsh"], t_tum) and re.search(r"\s-e(nc(odedcommand)?)?\s", t_tum):
        reddet("Paylaşımı anan komutta kodlanmış (encoded) PowerShell komutu çalıştırılamaz.")
    ic_kabuk = kelime(IC_KABUK, t_tum)
    tara = n_tum if ic_kabuk else t_tum  # iç içe kabukta tırnak içindeki komutlar da taranır
    m = kelime(YIKICI, tara)
    if m:
        reddet(f"Paylaşımı anan komutta yazma/silme/taşıma komutu var: '{m.group(1)}'.")
    if re.search(r"(?<![\w.\-])sed\s+(-\w+\s+)*-\w*i", tara):
        reddet("Paylaşımı anan komutta 'sed -i' (yerinde değiştirme) var.")
    m = re.search(r"(?<![\w\-])(-delete|-fprint\w*|-fls|--delete\w*|--remove-source-files|-exec(dir)?|-ok(dir)?)(?![\w\-])", tara)
    if m:
        reddet(f"Paylaşımı anan komutta silme/yazma/komut çalıştırma bayrağı var: '{m.group(1)}'.")
    if re.search(r">{1,2}\s*[\"']?\s*(" + pat.pattern + r")", n_tum) or re.search(r">{1,2}\s*[\"']?\$(?!null\b)", n_tum):
        reddet("Paylaşıma ya da değişkendeki bir yola yönlendirme (>) ile yazılamaz.")
    if re.search(r"-(outfile|destinationpath|filepath|literaldestination)\s+[\"']?\s*(\$|" + pat.pattern + r")", n_tum):
        reddet("Çıktı hedefi paylaşım ya da değişken olamaz.")
    m = NET_YAZMA.search(n_tum)
    if m:
        reddet(f"Paylaşımı anan komutta .NET yazma çağrısı var: '{m.group(0)}'.")
    if re.search(r"(?<![\w.\-])(python3?|py)(\.exe)?\b", n_tum) and re.search(r"\s-c\s", n_tum) and PY_YAZMA.search(n_tum):
        reddet("Paylaşımı anan satır içi Python kodunda yazma/silme çağrısı var; bir betik dosyası kullanın.")

    for parca in parcala(komut):
        n = normal(parca)
        t = tirnak_sil(n)
        if kelime(CD, t) and (pat.search(n) or "$" in n):
            reddet("Çalışma dizini paylaşıma (ya da değişkendeki bir yola) değiştirilemez; sonraki göreli yollar paylaşıma düşer.")
        if kelime(KOPYA, t) and kopya_hedefi_korunan(parca, pat):
            reddet("Paylaşıma kopyalama / arşiv işlemi yapılamaz (paylaşımdan yerele kopyalama serbest).")


def main():
    ham = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    # Kullanıcı kararı (2026-09-18): kural şimdilik sadece bu oturumda geçerli.
    if OTURUMLAR and not any(o in ham for o in OTURUMLAR):
        sys.exit(0)
    try:
        denetle(json.loads(ham))
    except SystemExit:
        raise
    except Exception as e:
        if "<sunucu_ip>" in ham.lower() or "yasak" in ham:
            reddet(f"Koruma betiği hata verdi ({e.__class__.__name__}); güvenli tarafta kalındı.")
    sys.exit(0)


if __name__ == "__main__":
    main()
