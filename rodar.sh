#!/usr/bin/env bash
#
# Sobe o AXIS para teste. Existe para não ter que lembrar a sequência: ativar
# o venv, conferir a chave, rodar os testes, achar o IP e ligar o túnel.
#
#     ./rodar.sh              testes + servidor em http (rede local)
#     ./rodar.sh --rapido     pula os testes
#     ./rodar.sh --ngrok      publica por HTTPS via ngrok  <- para o celular
#     ./rodar.sh --https      HTTPS local com certificado próprio
#
# POR QUE HTTPS IMPORTA: o inclinômetro (DeviceOrientationEvent) e a câmera só
# funcionam em contexto seguro. Em http:// o resto do app roda, mas o sensor
# fica mudo e alguns navegadores recusam a câmera.
#
set -euo pipefail
cd "$(dirname "$0")"

azul=$'\033[36m'; verde=$'\033[32m'; ambar=$'\033[33m'; zero=$'\033[0m'; neg=$'\033[1m'
MODO="${1:-}"
PORTA=8000
PIDS=()

encerrar() {
  echo; echo "encerrando..."
  for pid in "${PIDS[@]:-}"; do kill "$pid" 2>/dev/null || true; done
  exit 0
}
trap encerrar INT TERM

echo
echo "${neg}AXIS${zero} — subindo para teste"
echo "────────────────────────────────────────────────────────"

# 1. ambiente ---------------------------------------------------------------
if [ ! -x venv_py/bin/python ]; then
  echo "${ambar}!${zero} venv_py não encontrado. Criando..."
  python3 -m venv venv_py
  venv_py/bin/pip install -q -r requirements.txt
fi
PY=venv_py/bin/python
echo "${verde}✓${zero} venv         $($PY --version)"

if ! $PY -c "import fastapi, uvicorn, PIL, numpy" 2>/dev/null; then
  echo "${ambar}!${zero} faltam dependências. Instalando..."
  venv_py/bin/pip install -q -r requirements.txt
fi
$PY -c "import cv2" 2>/dev/null \
  && echo "${verde}✓${zero} anonimização OpenCV presente" \
  || echo "${ambar}!${zero} anonimização AUSENTE — as fotos NÃO serão borradas"

# 2. chave ------------------------------------------------------------------
if [ -f .env ] && grep -qE '^\s*GEMINI_API_KEY=.+' .env; then
  echo "${verde}✓${zero} Gemini       chave no .env"
elif [ -n "${GEMINI_API_KEY:-}" ]; then
  echo "${verde}✓${zero} Gemini       chave do ambiente"
else
  echo "${ambar}!${zero} Gemini       sem chave — a análise de imagem não roda."
  echo "               O contraste de LRV continua funcionando: é cálculo local."
fi

# 3. porta de entrada -------------------------------------------------------
# As duas checagens abaixo existem porque cada uma já derrubou um teste real:
# sem conta ninguém entra no app (o portão funciona, e barra todo mundo), e sem
# segredo fixo todo reinício desloga quem estava logado — no Render free o
# processo reinicia sozinho, com o auditor em campo.
BANCO="${AXIS_DADOS:-dados}/axis.db"
CONTAS=$($PY - "$BANCO" <<'PYEOF' 2>/dev/null || echo 0
import sqlite3, sys
try:
    print(sqlite3.connect(sys.argv[1]).execute(
        "select count(*) from usuarios").fetchone()[0])
except Exception:
    print(0)
PYEOF
)
if [ "${CONTAS:-0}" -gt 0 ]; then
  echo "${verde}✓${zero} login        ${CONTAS} conta(s) cadastrada(s)"
else
  echo "${ambar}!${zero} login        NENHUMA conta — ninguém consegue entrar."
  echo "               Crie uma:  python3 ferramentas/usuario.py criar SEU_NOME"
fi

if [ -f .env ] && grep -qE '^\s*AXIS_SEGREDO=.+' .env; then
  echo "${verde}✓${zero} sessão       segredo fixo no .env"
elif [ -n "${AXIS_SEGREDO:-}" ]; then
  echo "${verde}✓${zero} sessão       segredo do ambiente"
else
  echo "${ambar}!${zero} sessão       sem AXIS_SEGREDO — todo reinício desloga todos."
  echo "               Gere:  python3 -c \"import secrets; print(secrets.token_hex(32))\""
fi

# 4. testes -----------------------------------------------------------------
if [ "$MODO" != "--rapido" ]; then
  echo; echo "Rodando a suíte..."; $PY -m pytest -q; echo
fi

IP=$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null \
     || hostname -I 2>/dev/null | awk '{print $1}' || echo "")

# 5. sobe o servidor --------------------------------------------------------
case "$MODO" in
  --https)
    CERT=/tmp/axis-cert.pem; CHAVE=/tmp/axis-key.pem
    if [ ! -f "$CERT" ] || [ ! -f "$CHAVE" ]; then
      echo "gerando certificado local para ${IP:-localhost}..."
      openssl req -x509 -newkey rsa:2048 -nodes -days 30 -keyout "$CHAVE" \
        -out "$CERT" -subj "/CN=axis" \
        -addext "subjectAltName=IP:${IP:-127.0.0.1},DNS:localhost" 2>/dev/null
    fi
    echo "────────────────────────────────────────────────────────"
    echo "  no computador   ${azul}https://localhost:$PORTA${zero}"
    [ -n "$IP" ] && echo "  no celular      ${azul}https://$IP:$PORTA${zero}   (mesmo Wi-Fi)"
    echo
    echo "  ${ambar}O navegador vai avisar do certificado — aceite e siga.${zero}"
    echo "  Se o Safari recusar de vez, use:  ./rodar.sh --ngrok"
    echo "────────────────────────────────────────────────────────"; echo
    exec $PY -m uvicorn app.main:app --reload --host 0.0.0.0 --port $PORTA \
         --ssl-keyfile "$CHAVE" --ssl-certfile "$CERT"
    ;;

  --ngrok)
    if ! command -v ngrok >/dev/null 2>&1; then
      echo "${ambar}!${zero} ngrok não está instalado."
      echo "     brew install ngrok"
      echo "     ngrok config add-authtoken SEU_TOKEN   (grátis em ngrok.com)"
      exit 1
    fi
    if ! ngrok config check >/dev/null 2>&1; then
      echo "${ambar}!${zero} ngrok sem authtoken configurado."
      echo "     ngrok config add-authtoken SEU_TOKEN   (grátis em ngrok.com)"
      exit 1
    fi

    $PY -m uvicorn app.main:app --host 127.0.0.1 --port $PORTA > /tmp/axis-uvicorn.log 2>&1 &
    PIDS+=($!)
    echo "servidor subindo..."
    for _ in $(seq 1 30); do
      curl -s "http://127.0.0.1:$PORTA/api/saude" >/dev/null 2>&1 && break; sleep 1
    done

    ngrok http $PORTA --log stdout > /tmp/axis-ngrok.log 2>&1 &
    PIDS+=($!)
    echo "abrindo o túnel..."
    URL=""
    for _ in $(seq 1 30); do
      URL=$(curl -s http://127.0.0.1:4040/api/tunnels 2>/dev/null \
            | $PY -c "import sys,json;
t=json.load(sys.stdin).get('tunnels',[]);
print(next((x['public_url'] for x in t if x['public_url'].startswith('https')), ''))" 2>/dev/null || echo "")
      [ -n "$URL" ] && break; sleep 1
    done

    echo "════════════════════════════════════════════════════════"
    if [ -n "$URL" ]; then
      echo "  ${neg}Abra no celular:${zero}"
      echo "  ${azul}${neg}$URL${zero}"
      echo
      echo "  HTTPS de verdade — o inclinômetro e a câmera funcionam."
      echo "  Funciona em qualquer rede, não precisa do mesmo Wi-Fi."
    else
      echo "  ${ambar}O túnel não respondeu. Veja /tmp/axis-ngrok.log${zero}"
    fi
    echo "════════════════════════════════════════════════════════"
    echo "  painel do ngrok: http://127.0.0.1:4040"
    echo "  log do servidor: tail -f /tmp/axis-uvicorn.log"
    echo "  Ctrl+C encerra os dois."
    echo
    wait
    ;;

  *)
    echo "────────────────────────────────────────────────────────"
    echo "  no computador   ${azul}http://localhost:$PORTA${zero}"
    [ -n "$IP" ] && echo "  no celular      ${azul}http://$IP:$PORTA${zero}   (mesmo Wi-Fi)"
    echo
    echo "  ${ambar}Em http:// o inclinômetro não funciona.${zero}"
    echo "  Para testar o sensor no celular:  ./rodar.sh --ngrok"
    echo "────────────────────────────────────────────────────────"; echo
    exec $PY -m uvicorn app.main:app --reload --host 0.0.0.0 --port $PORTA
    ;;
esac
