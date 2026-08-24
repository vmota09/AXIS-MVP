#!/usr/bin/env bash
#
# Sobe o AXIS para teste local. Existe para não ter que lembrar a sequência:
# ativar o venv, conferir a chave, rodar os testes e achar o IP do celular.
#
#     ./rodar.sh              testes + servidor
#     ./rodar.sh --rapido     pula os testes
#
set -euo pipefail
cd "$(dirname "$0")"

azul=$'\033[36m'; verde=$'\033[32m'; ambar=$'\033[33m'; zero=$'\033[0m'
neg=$'\033[1m'

echo
echo "${neg}AXIS${zero} — subindo para teste local"
echo "────────────────────────────────────────────────────────"

# 1. ambiente virtual -------------------------------------------------------
if [ ! -x venv_py/bin/python ]; then
  echo "${ambar}!${zero} venv_py não encontrado. Criando..."
  python3 -m venv venv_py
  venv_py/bin/pip install -q -r requirements.txt
fi
PY=venv_py/bin/python
echo "${verde}✓${zero} venv         $($PY --version)"

# 2. dependências -----------------------------------------------------------
if ! $PY -c "import fastapi, uvicorn, PIL, numpy" 2>/dev/null; then
  echo "${ambar}!${zero} faltam dependências. Instalando..."
  venv_py/bin/pip install -q -r requirements.txt
fi
$PY -c "import cv2" 2>/dev/null \
  && echo "${verde}✓${zero} anonimização OpenCV presente — fotos saem borradas" \
  || echo "${ambar}!${zero} anonimização OpenCV AUSENTE — as fotos NÃO serão borradas"

# 3. chave do Gemini --------------------------------------------------------
# Lida do .env aqui só para o aviso; quem carrega de verdade é app/config.py.
if [ -f .env ] && grep -qE '^\s*GEMINI_API_KEY=.+' .env; then
  echo "${verde}✓${zero} Gemini       chave encontrada no .env"
elif [ -n "${GEMINI_API_KEY:-}" ]; then
  echo "${verde}✓${zero} Gemini       chave vinda do ambiente"
else
  echo "${ambar}!${zero} Gemini       sem chave — a análise de imagem não roda."
  echo "               cp .env.exemplo .env  e cole a chave de"
  echo "               https://aistudio.google.com/apikey"
fi

# 4. testes -----------------------------------------------------------------
if [ "${1:-}" != "--rapido" ]; then
  echo
  echo "Rodando a suíte..."
  $PY -m pytest -q
  echo
fi

# 5. endereços --------------------------------------------------------------
# O celular precisa do IP da máquina na rede local, não de localhost.
IP=$(ipconfig getifaddr en0 2>/dev/null \
     || ipconfig getifaddr en1 2>/dev/null \
     || hostname -I 2>/dev/null | awk '{print $1}' \
     || echo "")

echo "────────────────────────────────────────────────────────"
echo "  no computador   ${azul}http://localhost:8000${zero}"
[ -n "$IP" ] && echo "  no celular      ${azul}http://$IP:8000${zero}   (mesmo Wi-Fi)"
echo
echo "  conferir a visão ligada:"
echo "    curl -s localhost:8000/api/versao | python3 -m json.tool"
echo
echo "  ${ambar}o inclinômetro exige HTTPS${zero} em alguns navegadores de celular."
echo "  Para testar o sensor, use ngrok:  ngrok http 8000"
echo "────────────────────────────────────────────────────────"
echo "  Ctrl+C para parar."
echo

exec $PY -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
