#!/usr/bin/env bash
# Instalação do PerAI no macOS ou Linux:  ./instalar.sh
set -e
cd "$(dirname "$0")"
passo() { printf "\n==> %s\n" "$1"; }

[ -f .env ] || cp .env.example .env
PROV=$(grep -E '^LLM_PROVEDOR=' .env | cut -d= -f2 | tr -d '[:space:]')
PROV=${PROV:-ollama}
echo "Versão: $PROV (troque LLM_PROVEDOR no .env, se precisar)"

passo "1/5 Conferindo o Python (3.11 a 3.13) e o Node.js"
PY=""
for c in python3.12 python3.11 python3.13 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if (3,11) <= sys.version_info[:2] <= (3,13) else 1)'; then PY="$c"; break; fi
done
[ -z "$PY" ] && { echo "Python 3.11 a 3.13 não encontrado. Instale em python.org."; exit 1; }
command -v node >/dev/null || { echo "Node.js não encontrado. Instale a versão LTS em nodejs.org."; exit 1; }

passo "2/5 Criando o .venv e instalando as bibliotecas da versão $PROV"
[ -x .venv/bin/python ] || "$PY" -m venv .venv
.venv/bin/python -m pip install --upgrade pip -q
.venv/bin/python -m pip install -r "requirements-$PROV.txt"

passo "3/5 Modelo de linguagem"
if [ "$PROV" = "ollama" ]; then
  MOD=$(grep -E '^OLLAMA_MODELO=' .env | cut -d= -f2); MOD=${MOD:-qwen2.5:7b}
  if command -v ollama >/dev/null; then ollama pull "$MOD" || echo "Abra o Ollama e rode: ollama pull $MOD"
  else echo "Ollama não encontrado: instale em ollama.com e rode 'ollama pull $MOD'."; fi
else
  grep -q '^ANTHROPIC_API_KEY=.\+' .env || echo "Coloque sua ANTHROPIC_API_KEY no .env (sem ela, o sistema usa textos padrão)."
fi

passo "4/5 Gerando a interface web"
(cd web && npm install --no-audit --no-fund && npm run build)

passo "5/5 Rodando os testes"
.venv/bin/python -m pytest -q tests || true

printf "\nPronto! Para abrir: ./iniciar.sh\n"
