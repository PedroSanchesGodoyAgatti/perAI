#!/usr/bin/env bash
# Abre o PerAI em http://127.0.0.1:8000/painel (painel da profissional). Para o tablet da clínica: HOST=0.0.0.0 ./iniciar.sh
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || { echo "Rode ./instalar.sh primeiro."; exit 1; }
# Reconstrói a tela quando o código dela mudou (por exemplo, depois de copiar uma versão nova): compara uma impressão
# digital de web/src com a guardada no último build. Assim a tela nunca fica numa versão antiga sem ninguém perceber.
DIGITAL=$(.venv/bin/python -c "import hashlib,pathlib;h=hashlib.sha256()
for f in sorted(p for d in ('web/src','web/index.html','web/package.json') for p in ([pathlib.Path(d)] if pathlib.Path(d).is_file() else pathlib.Path(d).rglob('*')) if p.is_file()): h.update(str(f).encode()); h.update(f.read_bytes())
print(h.hexdigest())")
if [ ! -f web/dist/index.html ] || [ "$(cat web/dist/.digital 2>/dev/null)" != "$DIGITAL" ]; then
  echo "Atualizando a tela (o código mudou desde o último build)…"
  (cd web && { [ -d node_modules ] || npm install --no-audit --no-fund; } && npm run build) || { echo "O build da tela falhou: veja o erro acima."; exit 1; }
  echo "$DIGITAL" > web/dist/.digital
fi
HOST=${HOST:-127.0.0.1}
if command -v lsof >/dev/null && [ -n "$(lsof -ti tcp:8000 -sTCP:LISTEN 2>/dev/null)" ]; then
  echo "A porta 8000 já está em uso (provavelmente o PerAI aberto em outra janela do Terminal)."
  echo "Feche aquela janela com Ctrl+C, ou encerre por aqui com:  lsof -ti tcp:8000 -sTCP:LISTEN | xargs kill"
  exit 1
fi
ENDERECO="http://127.0.0.1:8000/painel"
echo "Abrindo $ENDERECO assim que o servidor estiver pronto (se o navegador não abrir, copie o endereço)."
(
  for _ in $(seq 1 90); do
    if curl -fs -o /dev/null http://127.0.0.1:8000/api/saude; then
      (command -v open >/dev/null && open "$ENDERECO") || (command -v xdg-open >/dev/null && xdg-open "$ENDERECO")
      exit 0
    fi
    sleep 1
  done
) >/dev/null 2>&1 &
exec .venv/bin/python -m uvicorn api.main:app --host "$HOST" --port 8000
