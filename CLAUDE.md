# AXIS — instruções para o Claude Code

Leia este arquivo antes de escrever qualquer código neste repositório.

## O que é

Sistema de triagem automatizada de acessibilidade em edificações, baseado na
ABNT NBR 9050:2020. Recebe fotos e medições de campo, confronta com a norma e
emite laudo estruturado em PDF e JSON.

Equipe de 2 pessoas, sem experiência prévia em machine learning. Prefira
sempre a solução mais simples que funcione.

## Regras invioláveis

1. **Todo limite normativo vive em `app/nbr9050.py`.** Nenhum outro arquivo
   pode conter número da norma. Nunca calcule, infira ou gere um limite —
   apenas consulte a constante. Isso atende ao requisito RNF02 do projeto.

2. **O motor de regras (`app/rules.py`) é determinístico.** Sem rede, sem
   modelo, sem aleatoriedade. Mesma entrada, mesma saída, sempre.

3. **Nunca invente medição.** Campo ausente vira `nao_avaliado`. Um laudo com
   valor inventado é pior que um laudo incompleto.

4. **O VLM nunca produz número.** A camada de visão (`app/vision.py`) só
   responde presença e categoria — booleanos e enums. Toda medida numérica vem
   do sensor do celular, da trena ou de cálculo determinístico (LRV).

5. **Falso "conforme" é o erro mais grave possível.** Atestar segurança onde
   não há. Na dúvida, o sistema reprova ou marca como não avaliado.

6. **Escreva o teste antes da regra.** Rode `pytest` antes de todo commit.

## Restrição de licença — importante

**Não use Ultralytics YOLO.** É AGPL-3.0: uso comercial obriga a abrir o
código-fonte do produto inteiro ou comprar licença enterprise. O projeto
pretende ser incubado e comercializado.

Quando chegar a hora de treinar detector próprio, use **RF-DETR** (Roboflow),
que é Apache 2.0 e livre para uso comercial. Qualquer alternativa precisa ser
Apache 2.0, MIT ou BSD.

## Arquitetura

```
Fotos + medições do celular
   ↓
app/vision.py    Camada de visão — VLM hoje, RF-DETR depois. DESCARTÁVEL.
   ↓
app/rules.py     Motor de regras — determinístico. É AQUI que mora o produto.
   ↓
app/report.py    Laudo em HTML → PDF + JSON
```

A camada de visão é intencionalmente substituível. Ao trocar por um modelo
treinado, apenas a função `detectar()` muda; o resto do sistema não é tocado.

## Stack

- Python 3.11+ / FastAPI / SQLite (arquivo, sem servidor). Se `DATABASE_URL`
  existir, `app/banco.py` usa Postgres no lugar — é a única concessão, feita
  porque o disco do Render free é efêmero. Não espalhe SQL pela aplicação:
  todo acesso ao banco passa por `app/banco.py`.
- Frontend: HTML + JS puro em `static/index.html`. **Não introduza React,
  Vue, build step ou bundler.** O app precisa rodar abrindo uma URL no celular.
- PDF: WeasyPrint (opcional — o sistema funciona sem ele)
- Visão: Gemini Flash-Lite via `urllib`. Sem SDK, sem dependência extra.

## Estilo

- Código e comentários em português.
- Comentário explica *por quê*, não *o quê*.
- Funções pequenas, nomes descritivos, sem abstração prematura.
- Um repositório, um serviço. Não crie microsserviços.
- Não adicione dependência sem necessidade real. Cada `pip install` é dívida.

## O que NÃO fazer agora

- Autenticação e cadastro de usuário (fica para depois de validar o produto)
- Supabase, Docker Compose, filas, cache
- ORM (SQLAlchemy e afins). O suporte a Postgres é SQL cru em `app/banco.py`,
  e é para continuar assim enquanto houver uma tabela só
- Treinar modelo próprio (só no mês 3, depois do dataset rotulado)
- App nativo, React Native, Expo
- Deploy com Kubernetes ou qualquer orquestrador

## Rodar

```bash
pip install -r requirements.txt
pytest                                    # 92 testes devem passar
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

No celular, abra `http://SEU_IP_LOCAL:8000` no mesmo Wi-Fi.

Atenção: o sensor de orientação (`DeviceOrientationEvent`) exige HTTPS em
alguns navegadores. Para testar no celular via rede local, use `ngrok` ou
publique no Hugging Face Spaces, que já serve HTTPS.

## Contexto do projeto

Projeto de extensão universitária do IFC — Campus Camboriú, em processo de
submissão a programas de incubação. Consultor técnico: Marcos Vitalis,
arquiteto e urbanista, responsável por validar os parâmetros normativos.

O sistema é **pré-diagnóstico de triagem**, não laudo com valor legal. Laudo
de acessibilidade exige ART ou RRT de profissional habilitado no CREA ou CAU.
Todo relatório emitido deve conter essa ressalva.
