# Liga o microfone do relato no Windows: reconhecimento de voz LOCAL (Vosk), nada de audio sai do computador.
# Use o atalho instalar_voz.bat (dois cliques) ou:  powershell -ExecutionPolicy Bypass -File instalar_voz.ps1
Set-Location $PSScriptRoot
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
function Erro($t) { Write-Host "`nERRO: $t" -ForegroundColor Red; Read-Host "Pressione Enter para sair"; exit 1 }
$vpy = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $vpy)) { Erro "Ambiente nao encontrado. Rode instalar.bat primeiro." }
$modelo = "vosk-model-small-pt-0.3"

Write-Host "`n==> 1/3 Instalando o Vosk" -ForegroundColor Cyan
& $vpy -m pip install -q vosk
if ($LASTEXITCODE -ne 0) { Erro "Nao foi possivel instalar o Vosk." }

Write-Host "`n==> 2/3 Baixando o modelo em portugues (cerca de 30 MB)" -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path "modelos" | Out-Null
if (-not (Test-Path "modelos\$modelo")) {
    try {
        Invoke-WebRequest -UseBasicParsing "https://alphacephei.com/vosk/models/$modelo.zip" -OutFile "modelos\$modelo.zip"
        Expand-Archive "modelos\$modelo.zip" -DestinationPath "modelos" -Force
        Remove-Item "modelos\$modelo.zip"
    } catch { Erro "Falha ao baixar o modelo: $($_.Exception.Message)" }
}

Write-Host "`n==> 3/3 Ligando no .env" -ForegroundColor Cyan
if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env" }
$linhas = [System.Collections.Generic.List[string]]([IO.File]::ReadAllLines((Join-Path $PSScriptRoot ".env")))
$nova = "VOSK_MODELO=modelos/$modelo"
$i = $linhas.FindIndex([Predicate[string]]{ param($l) $l -match '^VOSK_MODELO=' })
if ($i -ge 0) { $linhas[$i] = $nova } else { $linhas.Add($nova) }
[IO.File]::WriteAllLines((Join-Path $PSScriptRoot ".env"), $linhas, (New-Object System.Text.UTF8Encoding($false)))

Write-Host "`nPronto. Pare o sistema (Ctrl+C) e inicie de novo com iniciar.bat: o botao 'Falar' aparece na tela do relato." -ForegroundColor Green
Read-Host "Pressione Enter para sair"
