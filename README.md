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

Deve aparecer `92 passed, 2 skipped`. Se aparecer, o motor de regras está funcionando e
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

Modelo padrão: `gemini-3.5-flash-lite` (o `2.5` foi descontinuado para
contas novas).
Sem a chave, o sistema continua funcionando — só não preenche automaticamente
os campos de presença de elementos.

---

## Passo 5 — Publicar no Render (grátis)

O mesmo `Dockerfile` serve para o Render e para o Hugging Face Spaces. A porta
vem da variável `PORT`, que o Render injeta; sem ela, cai em 7860, que é o que
o Spaces espera.

1. Suba o repositório para o GitHub
2. Em https://render.com → **New → Web Service** → conecte o repositório
3. Runtime **Docker**, plano **Free**. Não preencha *Start Command* — o
   `Dockerfile` já faz a coisa certa
4. Em *Environment*, adicione `GEMINI_API_KEY` (opcional, para a análise de
   imagem)

Pronto. HTTPS incluso, que é o que destrava o sensor de inclinação no celular.

> **Limites do plano free:** o serviço dorme após 15 minutos sem acesso e a
> primeira visita depois disso demora ~1 minuto para responder. E o disco é
> efêmero — veja a seção seguinte.

**Alternativa: Hugging Face Spaces.** New Space → SDK **Docker** → `git push`
para o remoto do Space. O cabeçalho YAML no topo deste README já configura
tudo. Atenção: Spaces com SDK Docker rodam em compute e hoje exigem plano pago
(PRO na conta pessoal) — confira em https://huggingface.co/pricing.

---

## Passo 5b — O disco é efêmero. Leia isto.

No Render free (e no Spaces sem volume) **o disco é apagado a cada restart**.
O servidor reinicia sozinho: em cada deploy, quando dorme por inatividade e
quando a plataforma resolve mover o contêiner. Some o `axis.db`, somem os
laudos gerados. Isso não é um defeito do AXIS: é como a hospedagem gratuita
funciona.

O sistema é construído para que isso não custe trabalho de campo:

**1. Baixe o laudo assim que ele for gerado.** A tela de resultado oferece
*Baixar laudo (HTML)* e *Baixar dados (JSON)*. Os dois arquivos são montados
no próprio navegador, com o conteúdo que já veio na resposta — funcionam mesmo
que o servidor caia no segundo seguinte. O HTML é autocontido: abre offline,
sem internet, em qualquer navegador, daqui a anos.

**2. Exporte tudo antes de fechar o dia.** Na aba *Histórico*, o botão
**Exportar tudo (.zip)** baixa:

```
axis_export_2026-08-06.zip
├── LEIA-ME.txt        instruções de preenchimento
├── auditorias.csv     uma linha por auditoria
├── calibracao.csv     uma linha por medida: AXIS × trena  ← entregável do mês
├── auditorias.json    backup fiel do banco, restaurável
└── laudos/            HTML + JSON de cada auditoria
```

Os CSV abrem direto no Excel em português (separador `;`, vírgula decimal,
UTF-8 com BOM). A `calibracao.csv` já vem com as colunas `valor_referencia`,
`diferenca` e `instrumento` em branco, para preencher com a trena em campo —
é a planilha da Semana 2 e da Semana 4 do plano abaixo.

**3. Se o histórico aparecer vazio**, o app avisa na tela que o servidor pode
ter reiniciado. Os arquivos que você já baixou continuam válidos.

### Plugar um Postgres gratuito (Neon + Render)

Para o histórico sobreviver aos restarts, defina a variável de ambiente
`DATABASE_URL`. **Só isso** — nenhuma mudança de código, nenhum rebuild. Sem a
variável, o sistema usa SQLite exatamente como hoje.

**Passo 1 — Criar o banco no Neon** (https://neon.tech, plano free, sem cartão)

1. Crie a conta e depois um projeto. Escolha a região mais perto de você
   (`aws-sa-east-1`, São Paulo, se estiver disponível — menos latência)
2. No painel do projeto, clique no botão **Connect**
3. Abre a janela *Connect to your database*. Deixe os campos como vieram
   (branch `main`, database `neondb`) e **mantenha o *Connection pooling*
   ligado**: o AXIS abre uma conexão por requisição, que é justamente o caso
   em que o pooler ajuda
4. Copie a string. Ela tem esta cara — repare no `-pooler` no nome do host:

```
postgresql://neondb_owner:SENHA@ep-cool-darkness-a1b2c3-pooler.sa-east-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require
```

Copie inteira, **inclusive o `?sslmode=require...`**. O Neon exige TLS e
recusa a conexão sem isso.

**Passo 2 — Configurar no Render**

1. No painel do Render, abra o serviço do AXIS
2. Menu lateral → **Environment** → **Add Environment Variable**
3. *Key*: `DATABASE_URL` · *Value*: a string que você copiou
4. **Save changes**. O Render reinicia o serviço sozinho

**Passo 3 — Conferir se pegou**

```bash
curl https://SEU_APP.onrender.com/api/versao
```

Se aparecer `"banco": "postgres"`, está valendo. Se aparecer `"sqlite"`, a
conexão falhou: o AXIS registra o motivo no log (aba *Logs* do Render, procure
por `AVISO`) e segue funcionando em SQLite em vez de recusar auditorias —
perder o histórico é ruim, perder a auditoria que está sendo feita é pior.

A tabela é criada sozinha na primeira inicialização, nos dois bancos. Não há
migration para rodar.

> O plano free do Neon suspende o banco após um tempo sem uso. A primeira
> consulta depois disso demora um pouco mais para responder, e é normal.

Outras opções que servem igual, porque a única exigência é ser Postgres:
[Supabase](https://supabase.com) ou o Postgres do próprio Render.

### Guardar os arquivos entre reinícios

Onde houver volume persistente (Spaces com storage, disco pago do Render),
aponte `AXIS_DADOS` para o caminho da montagem (ex.: `/data`). Sem a variável,
o sistema grava em `dados/` dentro do contêiner e continua funcionando — só não
sobrevive ao próximo restart. Se o caminho configurado não for gravável, o AXIS
avisa no log e cai para o disco efêmero em vez de derrubar o serviço no meio de
uma auditoria.

### Saber qual versão está no ar

```bash
curl https://SEU_APP.onrender.com/api/versao
```

```json
{"versao": "0.1.0", "commit": "9f3c1ab...", "commit_curto": "9f3c1ab",
 "fonte": "build", "space": null, "banco": "sqlite",
 "dados": "/home/axis/app/dados", "axis_dados": null}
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
- [ ] Configurar a chave do Gemini: `cp .env.exemplo .env` e colar a chave de
      https://aistudio.google.com/apikey (o `.env` nunca vai para o git)
- [ ] Conferir que ligou: `/api/versao` deve mostrar `visao.configurada: true`
- [ ] Gerar o gabarito e medir com a ferramenta de bancada:
      `python3 ferramentas/aferir_visao.py gabarito fotos/ -o gabarito.csv`
      preencher à mão, depois
      `python3 ferramentas/aferir_visao.py rodar fotos/ --gabarito gabarito.csv`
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
│   ├── banco.py           ← SQLite, ou Postgres se DATABASE_URL existir
│   ├── exportar.py        ← pacote .zip de backup + planilha de calibração
│   ├── versao.py          ← qual commit está no ar (/api/versao)
│   └── main.py            ← API FastAPI
├── static/
│   └── index.html         ← app de celular (câmera + inclinômetro + histórico)
├── tests/
│   ├── conftest.py        ← garante que a suíte rode toda em SQLite
│   ├── test_rules.py      ← 31 testes do motor de regras
│   ├── test_banco.py      ← 15 testes de persistência
│   ├── test_aplicacao_sobe.py ← 7 testes de inicialização (SQLite e Postgres)
│   ├── test_exportar.py   ← 14 testes da exportação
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
