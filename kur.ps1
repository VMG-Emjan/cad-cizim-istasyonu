# Cizim Istasyonu kurulumu (yonetici yetkisi gerekmez). Proje klasorunde calistir:
#   powershell -ExecutionPolicy Bypass -File .\kur.ps1
# Baska bilgisayarda henuz denenmedi (F10). AutoCAD surumu farkliysa ayar.yaml'daki acad_konsol ve acad_progid elle duzeltilir.
$ErrorActionPreference = 'Stop'
$kok = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $kok

$python = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $python) { throw 'Python bulunamadi (3.10+ gerekir).' }
"Python: $python"

# Cevrimdisi kurulum: dagitim\tekerler klasoru varsa oradan, yoksa internetten
$tekerler = Join-Path $kok 'dagitim\tekerler'
if (Test-Path -LiteralPath $tekerler) {
    & $python -m pip install --user --no-index --find-links $tekerler -r requirements.txt
} else {
    & $python -m pip install --user -r requirements.txt
}
if ($LASTEXITCODE -ne 0) { throw 'Paket kurulumu basarisiz.' }

# Calisma koku (ASCII yol; .scr dosyalari bu yolu icerir)
$satir = Get-Content -LiteralPath (Join-Path $kok 'ayar.yaml') -Encoding UTF8 | Where-Object { $_ -match '^calisma_koku:' }
$calisma = ($satir -replace "^calisma_koku:\s*'([^']+)'.*", '$1')
New-Item -ItemType Directory -Force -Path $calisma | Out-Null
"Calisma koku: $calisma"

$konsolSatir = Get-Content -LiteralPath (Join-Path $kok 'ayar.yaml') -Encoding UTF8 | Where-Object { $_ -match '^acad_konsol:' }
$konsol = ($konsolSatir -replace "^acad_konsol:\s*'([^']+)'.*", '$1')
if (Test-Path -LiteralPath $konsol) { "AutoCAD konsolu: $konsol" }
else { Write-Warning "AutoCAD konsolu bulunamadi: $konsol - ayar.yaml'i bu bilgisayara gore duzeltin." }

# Koruma kancasi bu bilgisayarin yollariyla yazilir
$ayarlar = [ordered]@{
    permissions = [ordered]@{ deny = @('Read(./onbellek/yasak/**)', 'Read(./cikti/yasak/**)') }
    hooks = [ordered]@{ PreToolUse = @([ordered]@{
        matcher = 'Write|Edit|MultiEdit|NotebookEdit|Bash|PowerShell|Read|Grep|Glob'
        hooks = @([ordered]@{ type = 'command'; command = $python
            args = @((Join-Path $kok '.claude\hooks\kaynak_koruma.py')); timeout = 15
            statusMessage = 'Cizim Istasyonu koruma denetimi' })
    }) }
}
$json = $ayarlar | ConvertTo-Json -Depth 8
[IO.File]::WriteAllText((Join-Path $kok '.claude\settings.json'), $json, (New-Object Text.UTF8Encoding $false))

# Canli oturum (MCP) sunucusu bu bilgisayarin yollariyla
$mcp = [ordered]@{ mcpServers = [ordered]@{ 'cizim-canli' = [ordered]@{ type = 'stdio'; command = $python
    args = @('-X', 'utf8', '-m', 'cizim.canli.sunucu'); env = [ordered]@{ PYTHONUTF8 = '1'; PYTHONPATH = $kok } } } }
[IO.File]::WriteAllText((Join-Path $kok '.mcp.json'), ($mcp | ConvertTo-Json -Depth 6), (New-Object Text.UTF8Encoding $false))

$env:PYTHONUTF8 = '1'
if (Test-Path -LiteralPath $konsol) { & $python -X utf8 -m testler.fixture_uret }
& $python -X utf8 -m unittest testler.test_cekirdek testler.test_hook testler.test_canli
if ($LASTEXITCODE -ne 0) { throw 'Testler gecmedi; kurulum tamamlanmadi.' }
'Kurulum tamam.'
