---
title: AXIS
emoji: ♿
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
short_description: Triagem de acessibilidade em edificações pela ABNT NBR 9050
---

# AXIS

Triagem de acessibilidade em edificações pela ABNT NBR 9050:2020. Recebe fotos e
medições de campo e emite um pré-diagnóstico em HTML, PDF e JSON. Não é laudo
com valor legal: laudo exige ART/RRT de profissional habilitado.

Regras de arquitetura e histórico de decisões: [CLAUDE.md](CLAUDE.md).

## Rodar local

```bash
pip install -r requirements.txt
cp .env.exemplo .env          # preencha GEMINI_API_KEY e AXIS_SEGREDO
pytest
uvicorn app.main:app --reload --port 8000
```

O inclinômetro e a câmera exigem HTTPS. Para testar no celular:

```bash
ngrok http 8000
```

Sem SMTP configurado, o e-mail roda em modo dev: o link de confirmação de
cadastro aparece na própria tela.

## Publicar (Render)

Render → **New → Blueprint** → este repositório. O [render.yaml](render.yaml)
cria o serviço no plano Starter com disco persistente em `/data` (no plano
gratuito o disco é apagado a cada reinício). Preencha as variáveis pedidas na
tela; a lista comentada está em [.env.exemplo](.env.exemplo).

Depois do deploy, `GET /api/versao` deve mostrar `"dados": "/data"`. Se mostrar
outro caminho, o disco não montou e os dados não persistem.

Alternativa sem disco: defina `DATABASE_URL` com um Postgres (Neon, Supabase).
Contas, auditorias e laudos passam a viver no banco.

## Estrutura

```
app/
  nbr9050.py      parâmetros da norma (único lugar com números normativos)
  rules.py        motor de regras determinístico
  vision.py       camada de visão (Gemini), só presença e categoria
  contraste.py    LRV medido na foto, por colorimetria
  anonimizar.py   borrão de rosto e placa antes de gravar
  report.py       laudo HTML/PDF/JSON
  banco.py        SQLite, ou Postgres com DATABASE_URL
  contas.py       senha, sessão e tokens de e-mail
  limite.py       limite de tentativas nas rotas abertas
  main.py         API FastAPI
static/           app de celular (HTML + JS, sem build)
ferramentas/      CLI de usuários, arranque do deploy, aferição de visão e calibração
fotos-teste/      fotos reais com gabarito, para aferir a camada de visão
tests/
```

## Avisos

- Não use Ultralytics YOLO (AGPL-3.0). Para detector próprio, RF-DETR (Apache 2.0).
- A anonimização reduz o risco, não garante conformidade com a LGPD. Oriente o
  auditor a não fotografar pessoas.
