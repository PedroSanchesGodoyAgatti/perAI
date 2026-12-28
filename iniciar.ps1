# Abre o PerAI em http://localhost:8000/painel. Para o tablet da clinica, rode com:  $env:HOST="0.0.0.0"; .\iniciar.ps1
Set-Location $PSScriptRoot
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Ambiente nao encontrado. Rode instalar.bat primeiro." -ForegroundColor Red; Read-Host "Enter para sair"; exit 1
}
# Reconstrói a tela quando o código dela mudou (impressão digital de web\src comparada com a do último build).
$digital = & .venv\Scripts\python.exe -c "import hashlib,pathlib;h=hashlib.sha256()`nfor f in sorted(p for d in ('web/src','web/index.html','web/package.json') for p in ([pathlib.Path(d)] if pathlib.Path(d).is_file() else pathlib.Path(d).rglob('*')) if p.is_file()): h.update(str(f.as_posix()).encode()); h.update(f.read_bytes())`nprint(h.hexdigest())"
$anterior = if (Test-Path "web\dist\.digital") { (Get-Content "web\dist\.digital" -Raw).Trim() } else { "" }
if (-not (Test-Path "web\dist\index.html") -or $anterior -ne $digital) {
  Write-Host "Atualizando a tela (o código mudou desde o último build)..."
  Push-Location web
  if (-not (Test-Path "node_modules")) { npm install --no-audit --no-fund }
  npm run build
  Pop-Location
  Set-Content -Path "web\dist\.digital" -Value $digital
}
$hostIp = if ($env:HOST) { $env:HOST } else { "127.0.0.1" }
Start-Job { for ($i = 0; $i -lt 90; $i++) { try { Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:8000/api/saude" -TimeoutSec 1 | Out-Null; Start-Process "http://127.0.0.1:8000/painel"; break } catch { Start-Sleep 1 } } } | Out-Null
& ".venv\Scripts\python.exe" -m uvicorn api.main:app --host $hostIp --port 8000
