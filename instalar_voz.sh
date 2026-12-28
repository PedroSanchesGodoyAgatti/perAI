#!/usr/bin/env bash
# Liga o microfone do relato: reconhecimento de voz LOCAL (Vosk), nada de áudio sai do computador.  ./instalar_voz.sh
set -e
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || { echo "Rode ./instalar.sh primeiro."; exit 1; }
MODELO="vosk-model-small-pt-0.3"
echo "==> 1/3 Instalando o Vosk"
.venv/bin/python -m pip install -q vosk
echo "==> 2/3 Baixando o modelo em português (cerca de 30 MB)"
mkdir -p modelos
if [ ! -d "modelos/$MODELO" ]; then
  curl -L --fail -o "modelos/$MODELO.zip" "https://alphacephei.com/vosk/models/$MODELO.zip"
  (cd modelos && unzip -q "$MODELO.zip" && rm "$MODELO.zip")
fi
echo "==> 3/3 Ligando no .env"
[ -f .env ] || cp .env.example .env
if grep -q '^VOSK_MODELO=' .env; then
  sed -i.bak "s|^VOSK_MODELO=.*|VOSK_MODELO=modelos/$MODELO|" .env && rm -f .env.bak
else
  echo "VOSK_MODELO=modelos/$MODELO" >> .env
fi
echo "Pronto. Reinicie com ./iniciar.sh: o botão \"Falar\" aparece na tela do relato."
