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

<!-- O bloco YAML acima é a configuração do Hugging Face Spaces. Ele precisa
     ser as primeiras linhas deste arquivo, sem linha em branco antes. Mexer em
     `sdk` ou `app_port` quebra o deploy: `app_port` tem que bater com a porta
     do CMD do Dockerfile. -->

# AXIS — guia de início

Sistema de triagem de acessibilidade baseado na ABNT NBR 9050.
Este repositório já vem com o motor de regras funcionando e testado.

---

## Passo 1 — Instalar (15 minutos, uma vez só)

Você precisa de **Python 3.11 ou superior** e **Git**.

```bash
# 1. Entre na pasta do projeto
cd axis

# 2. Crie um ambiente virtual (isola as dependências do projeto)
python -m venv .venv

# 3. Ative o ambiente
source .venv/bin/activate        # macOS / Linux
.venv\Scripts\activate           # Windows

# 4. Instale as dependências
pip install -r requirements.txt

# 5. Confirme que está tudo certo
pytest
```

Deve aparecer `54 passed`. Se aparecer, o motor de regras está funcionando e
você já tem um produto — só falta a interface.

---

## Passo 2 — Ver um laudo agora

```bash
python exemplo.py
```

Isso gera `dados/laudos/exemplo_*.html`. Abra no navegador. É o laudo que o
sistema emite. Imprima como PDF pelo navegador se quiser ver o resultado final.

---

## Passo 3 — Rodar o app

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Abra `http://localhost:8000` no computador para ver a interface.

**Para testar o inclinômetro você precisa do celular.** Descubra seu IP local:

```bash
ipconfig getifaddr en0      # macOS
hostname -I                 # Linux
ipconfig                    # Windows (procure "Endereço IPv4")
```

No celular, no mesmo Wi-Fi, abra `http://SEU_IP:8000`.

> **Se o sensor não ativar:** navegadores exigem HTTPS para acessar sensores de
> movimento. Solução gratuita: instale [ngrok](https://ngrok.com), rode
> `ngrok http 8000` e use a URL `https://` que ele gera. Ou publique no
> Hugging Face Spaces (passo 5), que já serve HTTPS.

---

## Passo 4 — Ligar a análise de imagem (opcional, grátis)

1. Pegue uma chave gratuita em https://aistudio.google.com/apikey
   (não precisa de cartão de crédito)
2. Configure:

```bash
export GEMINI_API_KEY="sua_chave_aqui"      # macOS / Linux
set GEMINI_API_KEY=sua_chave_aqui           # Windows
```

3. Reinicie o servidor.

Limite gratuito: 1.000 requisições por dia com o `gemini-2.5-flash-lite`.
Sem a chave, o sistema continua funcionando — só não preenche automaticamente
os campos de presença de elementos.

---

## Passo 5 — Publicar

**Hugging Face Spaces** (recomendado — HTTPS incluso, que é o que destrava o
sensor de inclinação no celular):

1. Crie conta em https://huggingface.co
2. New Space → SDK: **Docker** → Público ou Privado
3. Suba os arquivos deste repositório:

```bash
git remote add space https://huggingface.co/spaces/SEU_USUARIO/axis
git push space main
```

4. Em *Settings → Variables and secrets*, adicione o **secret** `GEMINI_API_KEY`

O `Dockerfile` e o cabeçalho YAML no topo deste README já estão prontos. Cada
push reconstrói o Space sozinho — acompanhe pela aba *Logs*.

> Spaces com SDK Docker rodam em compute e hoje exigem plano pago (PRO na conta
> pessoal). Confira em https://huggingface.co/pricing antes de contar com ele
> como hospedagem gratuita. Alternativa: [Render](https://render.com), 750
> horas/mês grátis, mesmo `Dockerfile`.

### Guardar os laudos entre reinícios

O disco do contêiner é **efêmero**: sem volume, os laudos e o `axis.db` somem a
cada rebuild. Para persistir, monte um volume no Space e adicione a *variable*
`AXIS_DADOS` apontando para o caminho da montagem (ex.: `/data`).

Sem a variável, o sistema grava em `dados/` dentro do contêiner e continua
funcionando — só não sobrevive ao próximo push. Se o caminho configurado não
for gravável, o AXIS avisa no *Logs* e cai para o disco efêmero em vez de
derrubar o serviço no meio de uma auditoria.

### Saber qual versão está no ar

```bash
curl https://SEU_USUARIO-axis.hf.space/api/versao
```

```json
{"versao": "0.1.0", "commit": "9f3c1ab...", "commit_curto": "9f3c1ab",
 "fonte": "hugging_face", "space": "SEU_USUARIO/axis",
 "dados": "/data", "axis_dados": "/data"}
```

`fonte` diz de onde veio o hash: `build` (build-arg `AXIS_COMMIT`), `git`
(rodando local) ou `hugging_face` (o Hub informa o commit em execução). Se vier
`desconhecido`, o commit não pôde ser determinado — e o sistema prefere admitir
isso a chutar um número. Compare `dados` com `axis_dados`: se forem diferentes,
o volume não era gravável.

Rodando local, `commit` só aparece depois de `git init` e do primeiro commit.

---

## Passo 6 — O que fazer nas próximas 4 semanas

### Semana 1 — Validar a norma
O arquivo `app/nbr9050.py` tem os parâmetros normativos, mas eles **ainda não
foram conferidos contra o texto oficial da ABNT**. Essa é a tarefa mais
importante da semana.

- [ ] Conseguir acesso à NBR 9050:2020 (convênio ABNT do IFC, ou Target GEDWeb)
- [ ] Conferir cada constante e corrigir o campo `item` com a referência certa
- [ ] Pedir ao Marcos Vitalis para revisar a tabela inteira
- [ ] Mudar `VERIFICADO_CONTRA_NORMA_OFICIAL = True`
- [ ] Rodar `pytest` — os testes travam os valores contra alteração acidental

### Semana 2 — Testar em campo
- [ ] Levar o celular a 5 rampas reais e comparar com nível/inclinômetro
- [ ] Anotar a diferença em cada uma numa planilha
- [ ] Ajustar a lógica de leitura do sensor se houver viés sistemático

### Semana 3 — Ligar a visão
- [ ] Configurar a chave do Gemini
- [ ] Testar com 20 fotos que você já tem da APAE e do IFC
- [ ] Anotar quantas vezes acertou por elemento (rampa, piso tátil, corrimão)
- [ ] Esse número é a linha de base do seu modelo futuro

### Semana 4 — Prova de campo
- [ ] Publicar no Hugging Face Spaces
- [ ] **Auditar 10 estabelecimentos reais em Balneário Camboriú**
- [ ] Medir tudo com trena junto, para comparar
- [ ] Montar a planilha: o que o AXIS disse × o que a trena disse

O entregável do mês não é o código. São **os 10 laudos reais e a taxa de
acerto medida**. É isso que convence banca e edital de incubação.

---

## Estrutura

```
axis/
├── CLAUDE.md              ← leia antes de pedir código ao Claude Code
├── README.md              ← este arquivo
├── requirements.txt
├── Dockerfile             ← pronto para Hugging Face Spaces
├── .dockerignore          ← mantém fotos e venv fora da imagem publicada
├── exemplo.py             ← gera laudos de demonstração
├── app/
│   ├── nbr9050.py         ← PARÂMETROS DA NORMA (único lugar permitido)
│   ├── rules.py           ← motor de regras determinístico
│   ├── lrv.py             ← contraste cromático, sem IA
│   ├── vision.py          ← camada de visão (descartável por projeto)
│   ├── report.py          ← gerador de laudo HTML/PDF/JSON
│   ├── versao.py          ← qual commit está no ar (/api/versao)
│   └── main.py            ← API FastAPI
├── static/
│   └── index.html         ← app de celular (câmera + inclinômetro)
├── tests/
│   ├── test_rules.py      ← 31 testes do motor de regras
│   └── test_versao.py     ← 23 testes da identificação de versão
└── dados/                 ← criado automaticamente (gitignored)
```

---

## Como pedir coisas ao Claude Code

Funciona bem:
> "Adicione ao `app/nbr9050.py` o parâmetro de altura do balcão de atendimento,
> seguindo o padrão dos parâmetros existentes, e escreva o teste correspondente."

Funciona mal:
> "Melhore o sistema."

Uma tarefa por conversa. Sempre peça o teste junto. Rode `pytest` depois.

---

## Avisos

- Este sistema é **pré-diagnóstico de triagem**, não laudo com validade legal.
  Laudo de acessibilidade exige ART ou RRT de profissional habilitado.
- **Não instale Ultralytics YOLO.** Licença AGPL-3.0 é incompatível com uso
  comercial fechado. Use RF-DETR (Apache 2.0) quando for treinar modelo próprio.
- As fotos de auditoria podem conter rostos e placas. Antes de qualquer uso
  público, implemente a anonimização prevista no RNF05 (LGPD).
