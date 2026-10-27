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

7. **A foto é o produto — minimize o preenchimento manual.** A proposta de
   valor do AXIS é bater foto e receber laudo. Cada parâmetro que sai da
   imagem vale mais que um campo de formulário, e cada campo manual a menos é
   ganho comercial direto. Ao projetar qualquer critério novo, a primeira
   pergunta é "isto pode sair da foto?" e só depois "que campo eu crio?".
   Isso **não** flexibiliza a regra nº4: ver "Doutrina da imagem" abaixo.


## Doutrina da imagem — como a regra nº7 convive com a nº4

A regra nº7 quer o máximo de norma saindo da foto. A regra nº4 proíbe o VLM
de produzir número. As duas convivem porque **a fronteira que importa não é
"foto x digitado", é "medido x chutado"**.

Uma foto pode gerar número legítimo. O que não pode é um modelo de linguagem
olhar a imagem e opinar que a rampa "parece ter uns 9%". A pergunta de
aceitação para qualquer medida nova é uma só: *dois auditores diferentes, com
a mesma foto, chegariam ao mesmo número por um caminho auditável?*

**Três origens de número são legítimas:**

1. **Sensor do aparelho.** Inclinômetro para ângulo. Já implementado, é a
   medida mais confiável que temos.
2. **Colorimetria determinística sobre os pixels.** O LRV é o caso modelo:
   amostra a cor, converte sRGB para luminância relativa por fórmula fixa
   (ITU-R BT.709), devolve número. Sem modelo, sem GPU, reprodutível.
   `app/lrv.py`.
3. **Fotogrametria com referência de escala no quadro.** Um marcador de
   dimensão conhecida na cena permite calcular a homografia e converter pixel
   em centímetro no plano do marcador. É geometria fechada, não estimativa.
   O OpenCV já é dependência do projeto e traz ArUco embutido (`cv2.aruco`) —
   nenhum pacote novo, nenhuma licença nova.

**O que continua proibido, sem exceção:**

- VLM devolvendo medida. O `responseSchema` de `app/vision.py` restringe a
  booleano e enum, e é assim que fica.
- Profundidade monocular por rede neural usada como medida. Pode existir como
  estimativa rotulada na tela, nunca como entrada de critério de conformidade.
- Qualquer medida derivada de foto **sem declarar origem e incerteza** no
  laudo. Se o número veio de fotogrametria, o laudo diz isso e diz a margem.

## Referência de escala — decisão de produto (ago/2026)

**Imprimir NÃO é opção.** Decisão explícita da equipe, tomada depois de ver o
protótipo do alvo A4. Qualquer caminho que dependa de o auditor imprimir uma
folha, colar em papelão e levar a campo está descartado como via principal —
não porque não funcione tecnicamente (funciona: erro abaixo de 0,5% em
simulação), mas porque quebra a promessa do produto, que é bater foto e
receber laudo.

**A via principal é medir com objeto comum que o auditor já tem no bolso.**
O formato cartão (ISO 7810 — cartão de crédito, CNH, RG) é o candidato
natural: 85,6 × 54 mm, padronizado no mundo inteiro, e todo mundo carrega um.
Medido em simulação, oito ângulos, medindo uma porta de 900 mm:

| Referência | Erro médio | Pior caso |
| --- | --- | --- |
| cartão AXIS impresso (120 mm) | 10,3 mm | 41,5 mm |
| cartão de crédito / CNH (85,6 mm) | 5,9 mm | 10,2 mm |
| moeda de R$ 1 (27 mm) | 122,4 mm | 228,0 mm |

**Correção de uma afirmação anterior:** chegou a ser dito que o erro escala
com o tamanho do marcador e que isso decidiria o tamanho do alvo. O princípio
é real, mas os dados acima não sustentam preferir 120 mm a 85,6 mm — a
diferença está dentro do ruído da simulação. O que os dados mostram é que
**objeto pequeno demais quebra**: a moeda erra 12 cm numa porta.

**Dificuldade honesta desta via, a resolver quando ela entrar:** cartão liso
não tem padrão ArUco. Detectar um retângulo sem marcação é bem mais frágil —
exige detecção de bordas, confunde com qualquer outro retângulo da cena e
localiza cantos com menos precisão. É o problema central a resolver, e é ele
que decide se a via do objeto comum é viável. Não subestimar.

**Status:** adiado para depois do MVP, por decisão da equipe. O MVP fica com
o que não depende de escala — detecção de elementos e captura guiada.

**Consequência prática do marcador de escala:** ele vira parte do produto, não
um detalhe técnico. Um cartão impresso que o auditor apoia na cena destrava,
de uma vez, a maior parte das medidas lineares da norma — largura de faixa
livre, largura de rampa, vão de porta, largura de piso tátil, diâmetro e
afastamento de corrimão. Sem ele, esses parâmetros só existem como campo
digitado. Limite honesto a respeitar: um marcador mede bem **no plano em que
está apoiado**; altura fora desse plano exige segundo marcador ou permanece
manual.

**Meta a perseguir e a medir:** hoje, com o formulário 100% preenchido à mão,
o sistema avalia 9 dos 22 parâmetros. O objetivo da regra nº7 é inverter a
proporção — o número de campos manuais obrigatórios é métrica de produto e
deve cair a cada versão. Registre a contagem quando ela mudar.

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

Tabela completa de todas as ferramentas em uso ou planejadas (com para que
serve cada uma e o que é explicitamente evitado, e por quê):
`AXIS - Stack Tecnologico.xlsx` (raiz do repositório). Mesmo conteúdo
espelhado no Notion, página "Stack Tecnológico".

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

## Sincronização com Notion — regra obrigatória

Tudo o que for construído/alterado neste projeto (decisões técnicas, regras,
documentos, validações de mercado, roadmap, etc.) deve também ser salvo ou
atualizado no Notion, no espaço **AXIS**:
https://app.notion.com/p/3b665541153681a49d87f2c39d07dc7d

Estrutura de páginas já criada — usar sempre estes destinos, sem criar
estrutura nova solta fora dela:
- **Documentação Técnica (CLAUDE.md)** — espelho deste arquivo.
- **Validação de Viabilidade** — página-índice, com uma subpágina por tipo
  de confirmação:
  - 1. Validação de Mercado (Público Geral) — 43 respostas, com cruzamento
    de confiança x conhecimento normativo.
  - 2. Validação Institucional (Núcleo de Acessibilidade IFC) — 3
    respostas, todas do IFC Camboriú (ressalva de amostra concentrada).
  - 3. Pesquisa de Campo (APAE de Balneário Camboriú) — visita e
    entrevista; transcrição integral do áudio `APAE.m4a` ainda pendente
    (arquivo de 26MB excede o limite de 10MB do conector do Drive).
  - 4. Validação de Protótipo (UI/UX).
- **Origem Acadêmica (Checkpoint 5)** — histórico do TCC que originou o
  produto.
- **Roadmap & Plano de Negócio** — modelo de negócio (B2G/B2B/API),
  panorama competitivo, expansões futuras (segurança do trabalho, conforto
  ambiental) e programas de incubação, a partir da reunião com o consultor
  técnico Marcos Vitalis (arquiteto/urbanista).

Ao final de qualquer entrega relevante, replicar o conteúdo/decisão na
página correspondente acima.

## Problema — pesquisa crítica (memória de negócio, prioridade alta)

Não reescrever o problema central sem decisão explícita — é a espinha
dorsal do pitch e do posicionamento. Ver página **Problemática** no Notion
para a versão completa (evidências + buracos + tampamentos).

**Problema:** o alto custo e a lentidão das análises de acessibilidade e
segurança fazem locais e obras públicas serem entregues sem que ninguém
confira se realmente cumprem a norma.

**Evidências que sustentam o problema:** IBGE Censo 2022 (84% em rua com
calçada, só 18,8% livre de obstáculos) · TCU já auditou acessibilidade em
prédios públicos federais e aponta prazos legais vencidos há +8 anos ·
QEdu: só 26% das escolas públicas brasileiras têm instalações acessíveis ·
pesquisa própria (62,8% nunca ouviu falar da NBR 9050; 90,7% já encontrou
locais falsamente anunciados como acessíveis) · validação institucional e
pesquisa de campo (APAE) confirmam o padrão qualitativamente.

**Perguntas que uma banca especializada poderia fazer** (preparo de banca —
Nascer, Centelha ou qualquer avaliador técnico; ver a página **Problemática**
no Notion para o texto completo de cada resposta):

- *"Vocês abrem com estatística de calçada, mas dizem que auditam
  edificação — medem calçada ou prédio?"* → Hoje o AXIS audita
  fachada/edificação; a estatística mais direta é a do QEdu (26% das
  escolas públicas têm instalações acessíveis), não a de calçada.
- *"Existe lei que obriga cada edificação a ser auditada por um
  arquiteto?"* → Não há esse mandato granular; o ponto é a inviabilidade
  econômica de verificar em escala com o processo atual.
- *"Quanto custa não ter acessibilidade? Vocês têm um número de multa?"* →
  Valores documentados variam demais (R$4,5 mil a R$2,9 milhões) para citar
  um número único; o gancho financeiro verificável é a condicionalidade do
  PAC.
- *"Tribunal de Contas e Corpo de Bombeiros são a mesma fiscalização?"* →
  Não — são regimes diferentes, e essa fragmentação é parte do problema.
  TCU já eximiu fiscais em "condições precárias de fiscalização".
- *"O caso da APAE é só um caso. Como sabem que não é exceção?"* → 62,8%
  da pesquisa própria (n=43) nunca ouviu falar da NBR 9050 e 90,7% já
  encontrou locais falsamente anunciados como acessíveis — a APAE ilustra
  um padrão, não é prova isolada.
- *"Qual a margem de erro do sensor do celular vs. instrumento
  profissional?"* → Ainda não medida; é o que o módulo de calibração
  (curto prazo) vai validar.
- *"O que acontece se a IA errar e aprovar algo não acessível?"* → O
  sistema nunca afirma "conforme" com peso de laudo assinado; na dúvida,
  reprova ou marca "não avaliado" (regra nº5).
- *"Por que não usar ChatGPT/Gemini direto na foto?"* → Modelo generalista
  alucina medida e mistura normas; o AXIS separa visão (só
  presença/categoria) de motor de regras determinístico (regra nº4).
- *"Quem paga — a escola sem verba, o comércio ou o governo?"* → Cliente
  inicial recomendado é o profissional habilitado/escritório de
  consultoria (já tem orçamento e ganha produtividade), não o governo nem
  a instituição sem verba — ver seção de plano de negócio abaixo.
- *"O que impede um concorrente maior de copiar isso?"* → Não há
  concorrente direto no Brasil hoje; o fosso de longo prazo é o dataset
  proprietário rotulado (médio prazo).
- *"Vocês são 2 pessoas sem experiência em ML — como vão entregar?"* →
  Visão hoje é um VLM pronto via API (sem treinar nada); detector próprio
  só entra depois de dataset suficiente (médio prazo). O motor de regras
  não depende de ML.
- *"Se o profissional vai precisar estar na obra de qualquer jeito, o que
  fica mais barato? Ele só vai avaliar a mesma coisa que já avalia?"* → A
  visita continua; o que muda é o que acontece antes/durante/depois dela.
  Pro profissional, comprime as ~4h de pesquisa de norma + cálculo + laudo
  em minutos — mais laudo no mesmo tempo de campo, não menos visita. Pro
  governo, o barateamento é evitar a segunda visita (reprovação → correção
  → nova vistoria) — consistente com o achado do TCU sobre "condições
  precárias de fiscalização". E sim, ele avalia a mesma coisa — o motor é
  aritmética determinística, não substitui julgamento profissional;
  prometer que a visita some seria o exagero que a regra nº5 já proíbe.

## Reunião com Marcos Vitalis — fluxo de aprovação e novos caminhos (ago/2026)

Reunião presencial com o consultor técnico, com um fluxograma desenhado à
mão pela equipe a partir do que ele descreveu — "como funciona a aprovação
de um local para uso" no processo real de arquitetura. Registrado aqui como
achado de reunião, não como decisão de roadmap fechada.

**O fluxo (resumo):** projeto no computador (ArchiCad/AutoCad) → PDF
vetorizado → envio para a prefeitura com RT → processo de aprovação →
reprovação (motivos mais comuns: recuo de terreno, hidrossanitário,
incompatibilidade entre projetos) ou aprovação → execução da obra →
vistoria da prefeitura (pode ser embargada) / visita técnica do
arquiteto/engenheiro → vistoria de Habite-se e vistoria do Corpo de
Bombeiros, em paralelo → só se a obra respeita totalmente o projeto
aprovado é que sai "aprovado (utilizado)" → vistorias de emergência
periódicas depois disso.

**Por que isso importa:** o AXIS hoje pressupõe um gatilho de uso solto —
alguém decide auditar por iniciativa própria. O fluxo do Marcos mostra dois
pontos que TODA edificação passa, sem exceção: a vistoria de Habite-se e a
vistoria do Corpo de Bombeiros. Isso é um gancho comercial mais forte do
que o que o Pitch usa hoje (condicionalidade do PAC, que é indireta) — uma
ferramenta que reduz risco de embargo/reprovação nesses dois pontos tem
demanda universal, não discricionária. Não altera o Pitch principal sem
decisão explícita (ver regra no topo da seção Problema), mas é evidência de
apoio forte — ver nota adicionada na seção Pitch abaixo.

**Candidatos de cliente novos (não validados, não pesquisados ainda):**
- Prefeitura / fiscal municipal — reforça o B2G de médio prazo já previsto,
  agora com encaixe concreto: ferramenta de pré-checagem para quem faz a
  vistoria de Habite-se.
- Corpo de Bombeiros — comprador institucional novo e distinto da
  prefeitura, com norma própria (instruções técnicas do CBMSC em SC, não é
  NBR 9050). Reforça a vertical de segurança de edificação já prevista para
  o médio prazo.
- Incorporadora/construtora — quem sofre o prejuízo financeiro direto de
  obra embargada ou Habite-se atrasado. Candidato levantado nesta análise,
  não pelo Marcos — nenhuma validação feita ainda.
- Escritórios de arquitetura/engenharia (ICP já existente) ganham um
  segundo momento de uso: pré-submissão à prefeitura, além do laudo de
  acessibilidade pós-obra já previsto.

**Nova ideia levantada com o Marcos — input de código de obras / plano
diretor por cidade:** a ideia original era o sistema "pesquisar sozinho" o
documento conforme a cidade selecionada. Avaliação: a dor é real (o próprio
fluxo aponta recuo de terreno/hidrossanitário/incompatibilidade como
motivos mais comuns de reprovação — nem é acessibilidade, é conformidade
urbanística geral), mas a "busca automática" tem dois problemas sérios: (1)
escala — são ~5.570 municípios, documentos não padronizados, muitos nem
digitalizados; (2) risco de arquitetura — se a extração dos números vier de
um modelo de linguagem lendo o PDF, isso quebra as regras nº1 e nº4 deste
documento (nenhum limite normativo pode ser calculado ou inferido por
modelo). Um LLM errando a leitura de um recuo de terreno é tão grave quanto
errar a leitura de uma rampa.

**Encaminhamento recomendado:** tratar como uma quarta vertical, não como
feature dentro da acessibilidade — ver "Vertical 4" no roadmap abaixo, com
escopo reduzido (parâmetros manuais por cidade, começando por Santa
Catarina, só os itens que mais derrubam aprovação).

## Pitch (versão enxuta, ago/2026 — ~2,5 min falado)

> Toda obra pública no Brasil é entregue com um documento dizendo que
> aquele prédio é acessível e seguro. Mas o Censo do IBGE de 2022 mostra
> outra coisa: 84% da população mora em rua com calçada, e só 18,8% dela é
> livre de obstáculos. Entre as escolas públicas, apenas 26% têm
> instalações acessíveis. No papel, está acessível. Na prática, não está.
>
> Conferir não é rápido nem barato pra ninguém nessa cadeia. Um escritório
> faz várias análises por dia, pesquisando dispositivo por dispositivo da
> norma a cada uma. O mesmo gargalo trava o outro lado do balcão: prefeitura
> e Corpo de Bombeiros têm fiscal de menos pra edificação de mais, e
> contratar gente pra isso é caro. Validamos com um arquiteto atuante no
> mercado que toda edificação no Brasil, sem exceção, passa pela vistoria de
> Habite-se e pela vistoria do Corpo de Bombeiros antes de ser usada — um
> portão obrigatório hoje decidido no olho, caro pro profissional e caro pro
> governo.
>
> Isso não é achismo: 62,8% do público que entrevistamos nunca ouviu falar
> da NBR 9050, e 90,7% já encontraram locais anunciados como acessíveis que
> não eram. Na APAE de Balneário Camboriú, o planejamento é feito no
> "olhômetro", porque a análise oficial demora.
>
> O AXIS resolve com três fotos e o sensor do celular — a inclinação da
> rampa é medida direto, não estimada. Em segundos o sistema confronta com a
> NBR 9050 e devolve o índice e o plano de ação, sem pesquisa manual de
> norma. A visita continua — o que muda é o custo dela: horas de pesquisa e
> cálculo viram minutos. Confrontar uma medida com a norma não é trivial, e
> a leitura pode errar — por isso o sistema nunca arrisca um "conforme" na
> dúvida. É pré-diagnóstico pronto para o arquiteto ou engenheiro — nosso
> cliente ideal — revisar e assinar; e baratea a fiscalização pública
> evitando a segunda vistoria que toda reprovação exige, não a primeira.
>
> **Mercado:** começamos por Santa Catarina — 5,5% do PIB nacional da
> construção, o metro quadrado mais caro do Brasil — e, só aqui, 295
> prefeituras e milhares de escolas públicas. Não dá para consertar o que
> ninguém conseguiu medir.

**O que mudou nesta versão (pedido explícito: falar mais dos
arquitetos/engenheiros que fazem várias análises por dia e de quem precisa
pesquisar cada norma, e apresentar o AXIS como barateamento do governo/
Habite-se e das agências — no mesmo tamanho de texto):**

- **Parágrafo 2 reescrito em torno de dois lados do mesmo gargalo:** o
  profissional que faz várias análises por dia e pesquisa dispositivo por
  dispositivo da norma a cada uma (sem atalho hoje), e o "outro lado do
  balcão" — prefeitura e Corpo de Bombeiros com fiscal de menos pra
  edificação de mais, onde contratar mais gente é caro. Os dois lados
  convergem no mesmo portão obrigatório (Habite-se + Corpo de Bombeiros).
- **Solução reposicionada como barateamento dos dois lados, não só
  produtividade do profissional:** nova frase — "é também uma forma de
  baratear a fiscalização pública, dando à prefeitura e ao Corpo de
  Bombeiros uma pré-checagem antes da vistoria." Soma o ângulo B2G ao
  ângulo B2B no mesmo pitch, sem alongar o texto.
- **Mantido da versão anterior:** o risco assumido no próprio pitch
  ("confrontar uma medida com a norma não é trivial, e a leitura pode
  errar") e o cliente ideal nomeado ("arquiteto ou engenheiro... nosso
  cliente ideal").
- **Objeção antecipada, resumida no próprio texto:** pergunta de banca —
  "se o profissional vai precisar estar na obra de qualquer jeito, o que
  fica mais barato?" — respondida de forma implícita em "A visita continua
  — o que muda é o custo dela: horas de pesquisa e cálculo viram minutos"
  e no fechamento sobre evitar a segunda vistoria, não a primeira. Resposta
  completa na seção "Problema" acima.
- **Tempo:** ~359 palavras, ~2,6 minutos numa cadência de apresentação
  (130–140 palavras/minuto) — mesmo tamanho das versões anteriores (~349
  palavras).

**Checagem de dados públicos (ago/2026, via busca) — válida para esta e
para as versões anteriores:**

| Dado | Status | Nota |
| --- | --- | --- |
| 84% moram em rua com calçada / 18,8% livres de obstáculos | ✅ confere | IBGE Censo 2022 |
| Apenas 26% das escolas públicas têm instalações acessíveis | ✅ confere | QEdu |
| SC = 5,5% do PIB nacional da construção | ✅ confere | CBIC, base 2022 |
| SC = 295 municípios/prefeituras | ✅ confere | |
| Toda edificação passa por Habite-se e vistoria do Corpo de Bombeiros | ⚠️ relato profissional | Consultor Marcos Vitalis — não é estatística pública, é validação de processo |
| Prefeituras/Corpo de Bombeiros têm fiscal de menos pra edificação de mais | ⚠️ inferência lógica, não medida | Consistente com o achado do TCU (fiscais eximidos por "condições precárias de fiscalização"), mas não é número comprovado — cuidado se a banca pedir dado. |
| 244 mil arquitetos no CAU | ✅ confere (não citado nesta versão enxuta) | CAU-BR, dado recente |
| PAC condiciona repasse a escolas/creches a princípios de acessibilidade | ✅ confere (não citado nesta versão enxuta) | Governo Federal |
| TCU: prazos de acessibilidade em prédios públicos federais vencidos há +8 anos | ✅ confere (não citado nesta versão enxuta) | Auditoria TCU |
| Multa do Corpo de Bombeiros de R$ 265 mil | ❌ removido do pitch | Sem fonte pública confirmada |

**Nota de apoio (ago/2026):** o achado de Habite-se/Corpo de Bombeiros
descrito aqui já foi incorporado ao parágrafo principal do pitch acima —
decisão explícita tomada e executada. Ver seção "Reunião com Marcos
Vitalis" acima para a análise completa de onde essa ideia veio.

## Plano de negócio — público-alvo e cliente ideal

Ver página **Plano de Negócio** no Notion para a versão completa
(sequenciamento de mercado, modelo de receita, planos futuros como
empresa).

**Quem é mais afetado pelo problema:** diretamente, pessoas com
deficiência e mobilidade reduzida (risco físico e perda de autonomia). Em
segundo grau, profissionais/fiscais que respondem por edificações que não
conseguem vistoriar todas, e municípios que perdem repasse federal (PAC)
por não comprovar conformidade.

**Tamanho estimado de mercado (TAM/SAM/SOM, ver Plano de Negócio no Notion
para a tabela completa com premissas).** Preço-base: hora técnica de
consultoria de acessibilidade hoje custa R$150–R$400 (pesquisa de
mercado); ~4h por laudo simples ≈ R$1.100/laudo manual.

| Camada | Universo | Valor estimado |
| --- | --- | --- |
| TAM edificações (Brasil) | 179.300 escolas (INEP 2024) × 1 laudo/ano | ~R$197 milhões/ano |
| TAM canal profissional (Brasil) | 612.930 profissionais (CAU+CREA), 5% adoção a R$150/mês | ~R$55 milhões/ano |
| SAM escolas públicas (SC) | 5.273 escolas públicas em SC (QEdu) | ~R$5,8 milhões/ano |
| SAM canal profissional (SC) | ~21,5 mil profissionais estimados (extrapolação populacional) | ~R$1,9 milhão/ano |
| SOM meta ano 1 | 50 profissionais convertidos em SC, assinatura R$150/mês | ~R$90 mil/ano |

Nenhum preço acima foi validado com cliente real — são premissas
explícitas para estimar ordem de grandeza, não pricing definido.

**Concorrentes** (não há concorrente direto de auditoria técnica por
imagem no Brasil, mas existem adjacentes — ver tabela comparativa completa
no Plano de Negócio no Notion, com método de coleta/tecnologia/preço de
cada um): Guia de Rodas (BR, avaliação subjetiva/crowdsourced), Wheelmap
(Alemanha, mapeamento comunitário por cor), Project Sidewalk (EUA,
acadêmico, calçada via street view — não edificação), AccessNow (Canadá,
turismo acessível colaborativo), Google Maps (só indica entrada acessível
sim/não). O concorrente real hoje é a consultoria manual de
arquitetos/engenheiros com trena (R$150–R$400/hora) — cara e lenta; o
AXIS acelera esse profissional, não o substitui.

**Público-alvo** (mais largo que o cliente pagante): beneficiário final —
pessoas com deficiência e mobilidade reduzida (não paga, é a régua de
sucesso). Usuários operacionais — profissionais habilitados (CAU/CREA,
incluindo escritórios de consultoria), fiscais/auditores (municipais,
Corpo de Bombeiros, TCU/TCE), gestores públicos (obras, educação,
planejamento urbano) e gestores de estabelecimentos privados que precisam
de alvará.

**Cliente ideal (ICP) recomendado:** o profissional habilitado ou
escritório de arquitetura/engenharia que já presta (ou quer prestar)
serviço de laudo de acessibilidade — não o governo, não o comércio de
cauda longa, na fase inicial. Motivos: é para quem o produto já foi
desenhado juridicamente (pré-diagnóstico que ele revisa e assina); já
existe feature pensada pra ele no roadmap ("modo escritório", médio
prazo); ciclo de venda mais curto que licitação pública; já tem orçamento
pra esse trabalho (o AXIS aumenta a margem dele); vira canal de
distribuição indireto para governo e comércio. **Ressalva:** ainda não há
pesquisa de mercado feita especificamente com esse público — é a próxima
rodada de validação recomendada antes de apostar toda a tese comercial
nisso.

**Sequenciamento:** fase 1 (early revenue) = profissionais/escritórios;
fase 2 (médio prazo) = B2G via condicionalidade do PAC, usando casos de
uso gerados na fase 1; fase 3 (longo prazo) = B2B de cauda longa (redes,
franquias) + selo público, quando já houver histórico de acurácia.

## Roadmap de funcionalidades por horizonte

Plano de produto aprovado (ago/2026). Ver página "Plano de Negócio" no
Notion para a versão completa com comentários de revisão.

Tabela funcionalidade-a-funcionalidade com status real (Pronto/Parcial/
Planejado), cruzada com a auditoria de código de ago/2026:
`AXIS - Roadmap de Funcionalidades por Versao.xlsx` (raiz do repositório).
Mesmo conteúdo espelhado na página "Plano de Negócio" no Notion.

### Curto prazo — 0 a 3 meses (MVP validável)

Motor de regras NBR 9050 · captura guiada de 3 fotos · inclinômetro por
sensor · cálculo de LRV · laudo PDF+JSON · plano de ação priorizado ·
camada de visão (VLM) · módulo de calibração (AXIS × trena) · fotos dentro
do laudo · deploy HTTPS · anonimização LGPD · auditoria multi-ponto ·
campos de responsável técnico (CAU/CREA, ART/RRT) · histórico de
auditorias · fila offline.

**Risco identificado:** é uma lista longa para 2 pessoas sem experiência
prévia em ML, em 3 meses. Se o prazo apertar, os primeiros candidatos a
adiar para o médio prazo são "auditoria multi-ponto" (começar só pela
fachada), "fila offline" e parte do "histórico" (busca/filtro avançado).
**Fluxo de assinatura do responsável técnico: RESOLVIDO em ago/2026.** O
AXIS declara, não assina — ver "Responsabilidade técnica" abaixo.

### Médio prazo — 3 a 9 meses (produto vendável)

Dataset proprietário rotulado · detector próprio (RF-DETR) · vertical de
segurança **de edificação** (guarda-corpo, corrimão, saída de emergência,
piso antiderrapante — mesmo comprador da acessibilidade, outro rulebook) ·
relatório por perfil · recomendação com faixa de custo · reauditoria
comparativa · modo escritório · painel multi-estabelecimento · API pública ·
priorização geográfica (IBGE por município).

**Gatilho para treinar o detector próprio (RF-DETR):** não é uma data fixa,
são três condições que tendem a se alinhar no médio prazo. (1) Dataset —
transfer learning para detecção de objeto pede algo como centenas de
exemplos rotulados por classe; com ~7 classes visuais (rampa, degrau de
entrada, corrimão, piso tátil de alerta, piso tátil direcional, SIA, tipo
de maçaneta, obstáculo de calçada) isso significa milhares de fotos reais
rotuladas no total. (2) Produto — só depois do curto prazo validado e
gerando volume real de auditorias. (3) Economia — só compensa quando o
volume de chamadas ao Gemini justificar o custo de treinar e manter modelo
próprio. Enquanto isso, usar o próprio Gemini como pré-rotulador (auditor
confirma/corrige a detecção do VLM) transforma cada auditoria real em
exemplo rotulado sem exigir expertise de ML da equipe — acelera a chegada
ao volume necessário sem trabalho de rotulagem manual do zero.

**Nota de arquitetura para a vertical de segurança de edificação:** a
regra nº1 deste documento ("todo limite normativo vive em
`app/nbr9050.py`") pressupõe uma norma só. Quando essa vertical entrar,
a regra precisa generalizar (ex.: um arquivo por norma, todos isolados da
lógica de cálculo do mesmo jeito que hoje) — decisão explícita a tomar no
início do médio prazo, não uma continuação automática da regra atual.

**Nota de coerência:** o dataset proprietário depende do volume real de
uso gerado no curto prazo — se a adoção inicial for lenta, este item
atrasa em cadeia. A "recomendação com faixa de custo" responde diretamente
ao achado da validação institucional (seção Validação de Viabilidade): uma
instituição já disse que o que falta não é diagnóstico, é saber quanto
custa e onde achar verba.

### Longo prazo — 9 a 24 meses (escala)

Varredura em massa por imagem de rua (Mapillary/OSM) · medição métrica sem
referência (profundidade monocular, remove a trena) · integração com
alvará municipal · selo AXIS verificado · segurança do trabalho **em
canteiro ativo** (NR-18/NR-35 — outro contexto de captura, outro cliente) ·
**vertical 4 — conformidade urbanística municipal** (código de obras/plano
diretor) · marketplace de adequação · expansão normativa internacional
(ADA, EN 17210).

**Vertical 4 — conformidade urbanística municipal (achado da reunião com
Marcos Vitalis, ago/2026):** confere um projeto contra o código de obras
ou plano diretor da cidade (recuo de terreno, taxa de ocupação, gabarito,
hidrossanitário — motivos mais comuns de reprovação na prefeitura, segundo
o consultor). Estruturalmente diferente das verticais 1–3: entrada é
projeto/PDF vetorizado, não foto de edificação pronta; alvo é documento
municipal (~5.570 versões diferentes), não norma nacional uniforme — por
isso fica no longo prazo, não no médio, mesmo a dor sendo real e imediata.
Nunca implementar como "busca automática com IA lendo o documento e
extraindo número" — quebra as regras nº1 e nº4 deste documento. Começar
pequeno: parâmetros manuais por cidade (mesmo modelo de `app/nbr9050.py`),
só os 3–4 itens mais citados como motivo de reprovação, começando pelas
cidades de Santa Catarina já no pipeline (Balneário Camboriú, Camboriú,
Itajaí). Relaciona-se com "integração com alvará municipal" já listado
acima — avaliar se são o mesmo item ou vertentes complementares quando
chegar a hora.

**Nota de coerência:** a separação entre "segurança de edificação"
(médio prazo) e "segurança do trabalho em canteiro" (longo prazo) está
correta — são normas, capturas e compradores diferentes, mesmo vindo da
mesma sugestão do consultor Marcos Vitalis. **Ponto de atenção:** o "selo
AXIS verificado" é uma certificação pública — só faz sentido lançar depois
de um histórico real de acurácia e de um fluxo maduro de assinatura por
profissional habilitado, dado que a regra nº5 deste documento (falso
"conforme" é o erro mais grave) se aplica com força redobrada a qualquer
coisa que vire selo público. A expansão normativa internacional confirma
o valor da regra nº1 (limites vivem só em `app/nbr9050.py`): é o que torna
essa troca de tabela barata.

## Identidade visual — decisão final (ago/2026)

Marca escolhida no Claude Design (opção "6a"), a partir do brief redigido
pela equipe (`Brief de Identidade Visual - AXIS.md`). Referência visual
salva em `AXIS - Identidade Visual (referencia).png`.

**Símbolo:** uma fita contínua (monoline) que funde as letras A e X em uma
única forma — sem contorno/traço separado, aplicada como recorte sólido
do fundo. Variações validadas:
- Lockup principal: símbolo branco + wordmark "AXIS" sobre grafite escuro.
- Selo isolado: símbolo preto sobre círculo ciano-claro/menta (pensando no
  "selo AXIS verificado" de longo prazo).
- P&B / ícone pequeno: símbolo preto sobre fundo branco.

**Paleta:**
- Grafite quase-preto — fundo técnico primário.
- Ciano elétrico — acento de precisão, usado em dados/leituras técnicas
  (ex.: "RAMPA 04 · 8,3° · NBR 9050 § 6.4.2").
- Branco/off-white — texto e símbolo sobre fundo escuro.
- Preto — símbolo/texto sobre fundo claro.
- Âmbar — cor semântica de status "parcialmente conforme" (mantém o
  sistema verde/âmbar/vermelho já usado no produto; ver badge "62%" no
  laudo de exemplo).

**Tipografia:**
- IBM Plex Sans — wordmark, títulos, texto corrido.
- IBM Plex Mono — dados técnicos/medidos (ângulos, número de laudo,
  índice de conformidade, domínio) — reforça leitura de "dado medido",
  não opinião, como sugerido no brief original.

**Aplicações já validadas no Claude Design:** ícone de app (fundo escuro,
símbolo branco + wordmark), cabeçalho de laudo em PDF (fundo branco,
símbolo preto, badge de índice de conformidade em âmbar, número do laudo
em mono), post de rede social (fundo escuro, número de destaque grande,
cor semântica do status, rodapé em mono).

**Domínio/handle escolhido:** axis.tech

Esta decisão está espelhada na página **Identidade Visual** no Notion.
Qualquer nova aplicação de marca (site, apresentação, cartão) deve seguir
este sistema — símbolo, paleta e tipografia acima — sem redesenhar o
traço do símbolo.

## Identidade visual — implementada no app (ago/2026)

Os ícones de produção da opção 6a já estão em uso no `static/`:

- `static/icons/` — favicon (16/32, versões "bold" para legibilidade em
  tamanho pequeno), `apple-touch-icon.png` (180), `icon-192.png` /
  `icon-512.png` / `icon-512-maskable.png` (manifest PWA), e os símbolos
  soltos em branco/preto sobre fundo transparente para reuso futuro (ex.:
  cabeçalho de laudo em PDF).
- `static/manifest.webmanifest` — nome, cores e os três ícones do
  manifest (`any` + `maskable`).
- `static/index.html` — `<link>` de favicon/apple-touch-icon/manifest no
  `<head>`; `theme-color` trocado para `#101214` (grafite); variável CSS
  nova `--grafite` (a `--azul` original foi mantida intacta para os
  elementos interativos — botões, foco — que **não** foram re-skinados
  nesta mudança, só o cabeçalho); símbolo branco adicionado ao lado do
  título "AXIS" no cabeçalho.
- `marca/` — ativos brutos entregues pelo Claude Design, com README
  explicando que os `.svg` entregues estão quebrados (tag `<image>` sem
  fonte) — usar os PNG como fonte até pedir um SVG vetorial de verdade.

**Escopo desta mudança:** só cabeçalho, ícone de navegador/PWA e favicon.
Botões, cards e cor de acento interativo continuam com o azul antigo — re-
-skinar o resto da UI para a paleta grafite/ciano/âmbar é decisão em
aberto, não incluída aqui.

## Rodar

```bash
pip install -r requirements.txt
pytest                                    # 382 testes devem passar (out/2026)
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

No celular, abra `http://SEU_IP_LOCAL:8000` no mesmo Wi-Fi.

Atenção: o sensor de orientação (`DeviceOrientationEvent`) exige HTTPS em
alguns navegadores. Para testar no celular via rede local, use `ngrok` ou
publique no Hugging Face Spaces, que já serve HTTPS.

## Auditoria de código — estado real (ago/2026)

Auditoria completa do repositório (leitura de todo `app/`, execução de
`pytest`, `python3 exemplo.py`, e teste ponta-a-ponta via `TestClient` do
FastAPI simulando `POST /api/auditar` real). Registrado aqui para não
repetir o levantamento — é o ponto de partida de qualquer sessão futura com
Claude Code.

**Funciona de verdade, sem stub nem mock em lugar nenhum de `app/`:**
motor de regras (`rules.py`), banco SQLite/Postgres (`banco.py`), geração de
laudo HTML/JSON/PDF (`report.py`), export em zip (`exportar.py`), cálculo de
LRV (`lrv.py`), camada de visão via Gemini (`vision.py` — schema JSON
restrito a booleano/categoria, nunca número, com fallback seguro se faltar
`GEMINI_API_KEY`), anonimização de rosto/placa (`anonimizar.py`), e os 8
endpoints de `main.py`. 307 testes passam (contagem em set/2026, após o
responsabilidade técnica entrar), alguns pulam por falta de `DATABASE_URL`
(esperado).
Fluxo completo testado via
`TestClient`: `/api/saude`, `/api/versao`, `/api/auditar` (índice calculado
corretamente, ex.: 23,1% NÃO CONFORME para um caso com rampa fora do
limite), `/api/auditorias`, `/laudo/{id}`, `/laudo/{id}/pdf`,
`/api/exportar/tudo` — todos responderam certo.

**Gaps reais encontrados (nenhum é falha de código — são funcionalidades do
roadmap "curto prazo" ainda não construídas):**

1. `app/nbr9050.py` tem `VERIFICADO_CONTRA_NORMA_OFICIAL = False` — os 22
   parâmetros normativos nunca foram conferidos contra o texto oficial da
   ABNT NBR 9050:2020. É o gap mais crítico: sem isso, o índice de
   conformidade calculado não tem lastro normativo confirmado.
2. ~~Anonimização LGPD (RNF05 — rosto/placa nas fotos) não existe~~ —
   **implementada em ago/2026, ver seção "Anonimização" abaixo.** Gap
   remanescente: a cobertura do detector não foi medida contra fotos reais
   de campo, e a placa Mercosul não tem cascata própria.
3. ~~Não há campo de responsável técnico estruturado (CAU/CREA, ART/RRT)~~ —
   **implementado em ago/2026, ver "Responsabilidade técnica" abaixo.** O
   fluxo de assinatura também foi decidido: o AXIS não assina, declara.
4. Auditoria multi-ponto (mais de um ambiente por local) não existe — o
   sistema audita um conjunto de medições por vez.
5. Fila offline não existe — sem rede, o app não salva localmente para
   sincronizar depois.
6. ~~**Gap de marca**: o laudo de `app/report.py` ainda usa a paleta azul
   antiga~~ — **resolvido em ago/2026**, ver "Identidade visual no laudo"
   abaixo. Segue em aberto o re-skin do resto de `static/index.html`
   (botões, cards e cor de acento interativo continuam com `--azul`).

Nenhum desses gaps é regressão — são exatamente os itens já listados como
"curto prazo" no roadmap deste documento e no `README.md` (seção "Passo 6 —
o que fazer nas próximas 4 semanas"). O sistema não está quebrado: está
incompleto nos pontos que o próprio plano já previa.

## Identidade visual no laudo — aplicada ago/2026

`app/report.py`. Só CSS/HTML do template: a estrutura de dados e a lógica de
`gerar_html` não mudaram. Hexes amostrados do arquivo de referência validado,
não escolhidos de novo: grafite `#101214`, ciano `#22d3ee`, âmbar `#fbbf24`.

- **Cabeçalho:** fundo branco, símbolo A+X preto + wordmark "AXIS", número do
  laudo em mono à direita, filete grafite com segmento ciano — a aplicação
  "cabeçalho de laudo em PDF" validada no Claude Design.
- **Índice de conformidade:** cartão grafite com o número grande em cor
  semântica, modelado na aplicação de destaque validada. Verde/âmbar/vermelho
  viraram `#4ade80`/`#fbbf24`/`#f87171` — as versões escuras antigas somem no
  fundo grafite.
- **Onde o ciano NÃO entra:** contraste ~1,9:1 sobre branco, ilegível como
  texto num produto de acessibilidade. Ele só aparece sobre grafite e como
  filete decorativo; o papel de "isto é dado medido" no fundo branco é da IBM
  Plex Mono, como o brief já previa. **Não transformar ciano em cor de texto
  sobre branco em nenhuma aplicação nova.**
- **Tipografia:** IBM Plex Sans/Mono por *font stack* com fallback, não
  embutidas — embutir as fontes somaria centenas de KB a cada laudo, que
  volta inteiro na resposta da API. Quem não tem a Plex instalada vê a fonte
  de sistema, com o mesmo layout.
- **Símbolo:** embutido como `data:` URI (~9,5 KB, PNG de 96px de altura
  gerado em tempo de execução a partir de `static/icons/axis-symbol-black.png`
  e cacheado). Tem que ser embutido: o HTML abre no celular do auditor sem
  servidor e sem rede, e um `src="/static/..."` viraria ícone quebrado.
  Arquivo ausente ⇒ laudo sai sem logo, nunca falha.

**Três defeitos de renderização corrigidos junto** (todos anteriores ao
re-skin, achados ao conferir o laudo no navegador):
1. Faltava `background` no `body` — em navegador no modo escuro o laudo abria
   com texto escuro sobre fundo escuro. Agora `color-scheme: light` + fundo
   branco explícito.
2. Faltava `<meta viewport>` — no celular o documento montava a 980px e era
   exibido encolhido.
3. A coluna "Exigido" com `white-space:nowrap` empurrava a tabela para fora
   da tela em telas estreitas (a classe `.lim` agora deixa o limite quebrar).

## Módulo de calibração — fechado ago/2026

`ferramentas/aferir_calibracao.py`. Fora de `app/`: nada aqui roda em produção.

Metade do módulo já existia — `app/exportar.py` gera `calibracao.csv` com uma
linha por medida numérica e quatro colunas vazias para o auditor preencher em
campo. **Faltava o caminho de volta:** a planilha voltava preenchida e não
havia nada que fizesse a conta. A pergunta de banca "qual a margem do AXIS
contra instrumento profissional" ficava sem resposta, e ela é pré-requisito
para uso comercial — agora em dobro, porque o LRV e o inclinômetro têm margem
não medida.

- **O número que importa não é o erro médio, é a inversão de veredito.** Erro
  médio bonito esconde o caso que mata o produto. O relatório separa inversão
  **perigosa** (AXIS conforme, instrumento reprova — o falso "conforme" da
  regra nº5, medido em vez de temido) de **cautelosa** (AXIS reprova,
  instrumento aprova — custa revisita, não risco).
- **O veredito consulta `nbr9050.py`**, nunca a coluna "limite" do CSV, que é
  texto livre. Regra nº1.
- **Linha sem `valor_referencia` sai da conta** — regra nº3 aplicada à própria
  medição: contar linha não medida como acerto daria acurácia bonita e falsa.
- **Lê `;` e `,`.** O export grava com `;` e BOM para o Excel em português não
  tratar "8,33" como texto; a planilha volta de campo depois de passar por
  Excel, Sheets ou LibreOffice. Ler só um separador faria a ferramenta falhar
  no arquivo que o próprio sistema produziu — foi o primeiro bug encontrado.
- Também separa **viés** (erro médio longe de zero: sistemático, corrigível)
  de **ruído** (erro médio zero com desvio alto: não é).

Ciclo verificado de ponta a ponta contra o zip real de `/api/exportar/tudo`.

## Fila offline e interface no celular — ago/2026

**Fila offline (`static/index.html`).** Sobrava o maior jeito de perder
trabalho: o auditor preenche tudo, toca em "Gerar laudo", está sem sinal, e
perde a auditoria. Agora a auditoria vai para o aparelho e espera.

- **IndexedDB, não localStorage.** Foto é Blob; três fotos em base64 estouram
  a cota de ~5 MB do localStorage já na primeira auditoria.
- **As fotos vão guardadas junto, mesmo com rascunho no servidor.** O rascunho
  pode não existir mais quando a rede voltar (disco efêmero no Render free);
  reenviar a foto é mais barato que perder a auditoria.
- **Reenvia sozinha no evento `online`**, e tem botão manual. A fila para no
  primeiro erro em vez de queimar as pendentes numa rede que voltou ruim.
- Verificado no navegador derrubando o `fetch`: auditoria guardada com a foto,
  aviso na tela, e reenvio automático ao restaurar a rede.

**Interface no celular.** Revisão a 375 px, com correções:

- **Alvos de toque em 44 px** (abas, campos, `summary` estavam em 31–42 px).
  Num produto de acessibilidade, errar isso na própria interface seria
  constrangedor.
- **Bloco de regras de foto compactado.** Ele empurrava os botões de captura
  para fora da primeira tela — o auditor abria o app sem ver o que veio fazer.
  O detalhe continua no "Como tirar cada uma".
- **"Analisar fotos" deixou de ser botão secundário**: é o passo 1 do fluxo.
- Sem overflow horizontal; o passo 1 inteiro cabe em 812 px de altura.

## Fluxo de duas etapas — a foto responde antes de a pergunta existir (ago/2026)

`app/rascunho.py` + `POST /api/analisar`. É a regra nº7 saindo do papel.

**O problema que isto corrige:** o formulário pedia `macaneta_tipo` e
`sia_presente` — exatamente os dois campos que o VLM já responde. Pior: como o
motor usa `setdefault`, o valor digitado *vencia* o da imagem. O auditor
trabalhava para suprimir a análise que ele mesmo tinha pedido.

**O fluxo agora:**

1. `POST /api/analisar` recebe só as fotos, anonimiza, salva, roda visão e
   contraste, grava um rascunho em disco e devolve três listas: o que a foto
   **preencheu** (vira critério), o que ela apenas **indicou** (não vira) e os
   **avisos de captura** (foto estourada, confiança baixa).
2. A tela esconde os campos que a foto respondeu e mostra o que achou.
3. `POST /api/auditar` recebe o `rascunho` e só o que sobrou.

- **O Gemini é chamado uma vez por auditoria, não duas.** Há teste que falha
  se `/api/auditar` com rascunho tocar na camada de visão.
- **A imagem propõe, a pessoa decide:** `setdefault` continua, mas agora a
  ordem está certa — o que o auditor corrigir na tela vence o da foto.
- **Rascunho em disco, não em memória.** O processo reinicia sozinho no Render
  free; em memória, o auditor perderia em campo as fotos que já subiu.
- **Rascunho não é auditoria:** não entra no banco, não vira laudo, não conta
  no histórico. É material bruto até alguém pedir o documento.
- **O id vem da rede** e é validado (`isalnum`) antes de virar caminho de
  arquivo — sem isso, `"../../etc/passwd"` seria um caminho válido.
- **O caminho antigo continua**: `/api/auditar` sem rascunho processa as fotos
  ali mesmo. Sem rede a análise não acontece e o auditor ainda gera o laudo.

**Ordem da tela mudou:** "1. Fotos do local" passou a ser o primeiro cartão, e
"Medidas com trena" virou "4. O que a foto não respondeu". A ordem antiga
pedia dezenove campos antes de olhar a primeira imagem.

**Contagem da regra nº7:** dos 22 parâmetros, a foto alimenta 3 (VIS01, POR03,
VIS02) e o sensor alimenta 3 (inclinações). Num laudo de fachada típico isso
resolve 4 dos critérios avaliáveis sem digitação nenhuma — medido no fluxo
real de ponta a ponta, HTTP e Gemini de verdade.

## Fotos dentro do laudo — implementado ago/2026

`app/evidencia.py`. Item do curto prazo que **dependia da anonimização** e só
agora ficou seguro: as fotos vêm de `dados/uploads/`, que já é a versão com
rosto e placa borrados, e o original nunca tocou o disco.

Por que importa: o laudo é revisado e assinado por profissional habilitado.
Sem foto, ele assina uma tabela de números sem poder conferir o que foi
auditado, e a ressalva de "confirmar em campo" fica sem objeto.

- **Embutidas como `data:` URI**, pelo mesmo motivo do símbolo: o HTML volta
  na resposta da API e abre no celular sem servidor e sem rede.
- **Reduzidas a 700 px de largura, qualidade 72.** Três fotos de 1280 px em
  base64 passam de 1 MB, e esse HTML trafega inteiro a cada auditoria. Assim
  o laudo fica em ~95 KB com as três. Há teste travando o orçamento.
- **As amostras do LRV são desenhadas na foto do piso** — círculo ciano no
  piso tátil, âmbar no adjacente. É o que torna o número auditável: a
  Doutrina da imagem pede que dois auditores com a mesma foto cheguem ao
  mesmo valor, e sem ver os pontos ninguém refaz a conta. Marca gravada no
  pixel, não em CSS, porque o laudo vira PDF e é impresso.
- **A legenda declara a anonimização** e diz que ela não é infalível — quem
  recebe precisa saber que a imagem foi tratada.
- **Foto ilegível é pulada, nunca derruba o laudo.** O auditor já fez o
  trabalho; perder o documento por causa da ilustração seria trocar o produto
  pelo enfeite.
- `exif_transpose` aqui também — foi a **terceira** vez que a foto deitada de
  celular apareceu neste projeto (anonimização, contraste e agora evidência).
  Ao abrir imagem de celular em qualquer lugar novo, endireite antes.

## Detecção de elementos e captura guiada — ago/2026

Trabalho de MVP feito depois da decisão de adiar a referência de escala: o que
dá para melhorar sem depender de medida linear.

**`app/vision.py` — o que mudou e por quê:**

- **Cada foto vai rotulada com o seu papel** (fachada / solo / porta), como
  texto *antes* da imagem. Sem isso o modelo procurava piso tátil na foto da
  porta e maçaneta na foto do chão, e respondia "não tem" para as duas. Foi a
  mudança de maior efeito: no teste com fotos sintéticas, a resposta saiu de
  tudo `false` para piso tátil, SIA e maçaneta corretamente identificados.
- **Sinais novos no esquema:** `corrimao_ambos_lados` (a norma exige os dois
  lados — "tem corrimão" sozinho escondia rampa com um lado só),
  `piso_tatil_estado` (existir não basta se o relevo está gasto) e
  `qualidade_imagem`, que é a autoavaliação da foto e vira recado de
  recaptura.
- **`tem_piso_tatil_direcional` deixou de ser descartado.** Estava no esquema,
  o modelo respondia, e `para_medicoes` jogava fora.
- **Confiança baixa não alimenta critério.** O modelo dizendo "não vi SIA"
  numa foto que ele mesmo classificou como ruim gerava não conformidade que
  talvez não exista. Agora os sinais continuam aparecendo como indicação, mas
  não viram critério, e o laudo diz isso em voz alta.
- **Uma repetição em falha transitória** (5xx e erro de rede). Erro 4xx não
  repete: chave errada não melhora na segunda tentativa, só faz o auditor
  esperar em dobro.

**`static/index.html` — captura guiada.** Regras que valem para as três fotos
(luz igual em toda a cena, sem contraluz, chegar perto, não fotografar
pessoas) mais um bloco "como tirar cada uma" explicando o que o sistema
procura em cada foto. A regra da luz igual não é estética: sombra sobre uma
superfície e não sobre a outra foi o que fez uma medição de teste de contraste
saltar de 27 para 52 pontos e virar falso "conforme".

## Contraste de LRV medido na foto (VIS01) — implementado ago/2026

`app/contraste.py`. Primeiro critério do laudo cujo **número** vem da imagem.

`app/lrv.py` sabia calcular LRV desde o início e não era chamado por ninguém;
pior, **não existia campo de contraste no formulário** — o VIS01 era
inalcançável na prática, sempre "não avaliado". Este módulo é o elo que
faltava: o auditor toca dois pontos na foto do solo (piso tátil e piso
adjacente) e o servidor devolve a diferença de LRV.

- **Não quebra a regra nº4.** Não há modelo: é colorimetria determinística
  (sRGB → luminância ITU-R BT.709), a origem que a "Doutrina da imagem" já
  reconhece. Mesma foto e mesmos pontos ⇒ mesmo número.
- **Quem escolhe o que medir é humano.** O sistema não adivinha onde está o
  piso tátil — adivinhar seria inventar medição (regra nº3).
- **Coordenadas normalizadas (0–1)**, não pixels: o navegador reduz a foto
  antes de enviar, e pixel de tela não corresponde a pixel de arquivo.
- **Precedência: valor digitado vence o da foto.** Se o auditor mediu com
  instrumento, o instrumento manda, e aí o laudo **não** declara origem de
  imagem.
- **O laudo declara origem e ressalva** em bloco próprio ("Medidas calculadas
  a partir da imagem"), como a Doutrina da imagem exige. Sem ele o número
  apareceria na tabela indistinguível de leitura com instrumento.
- **Travas de qualidade da amostra — é aqui que mora a regra nº5.** O jeito
  fácil de este módulo produzir falso "conforme" é foto de calçada ao sol:
  o branco do concreto satura, a diferença infla e o laudo atesta contraste
  inexistente. Por isso `medir()` audita a própria amostra e devolve
  `confiavel`; amostra reprovada **não alimenta o critério** — o VIS01 fica
  "não avaliado" e o laudo diz por quê (senão o auditor acha que esqueceu de
  tocar na tela). Três recusas: pixels queimados/esmagados acima de 20% da
  janela, dispersão interna acima de metade do contraste que a norma exige
  (a exigência é **consultada** em `nbr9050.py`, nunca reescrita — regra nº1),
  e os dois toques caindo em janelas que se sobrepõem.
- **A saturação olha o pixel inteiro, não canal isolado.** Amarelo de piso
  tátil tem R=255 por natureza da cor; reprovar por canal mataria o caso mais
  comum de campo. Só conta como perdido o pixel todo no alto (branco) ou todo
  embaixo (preto).
- **As mesmas travas rodam no celular**, em `static/index.html`, com os mesmos
  critérios — para o auditor descobrir a foto ruim com o piso ainda na frente
  dele, não ao abrir o laudo em casa. O servidor continua sendo quem decide.
- **Incerteza declarada a partir do próprio dado:** a dispersão interna das
  amostras é o piso da incerteza da leitura, e o laudo avisa quando o
  resultado cai dentro dela em relação ao exigido ("resultado no limiar").
  Não é margem calibrada.
- **Limite honesto, medido em simulação (ago/2026):** foto registra
  luminância, e luminância é refletância **vezes** iluminação. Uma bancada de
  fotos sintéticas de piso tátil (calotas com brilho e sombra, textura de
  concreto, gradiente de luz, ruído e JPEG) mostrou:
  - erro residual de **~±5 pontos** contra a verdade do material, com o
    limite da norma em 30 — perto do limite, a medida pode inverter o
    veredito nos dois sentidos. Por isso existe o aviso "resultado no
    limiar", e ele dispara justamente nesses casos;
  - a janela de amostragem precisa ser **maior que o passo das calotas**;
    em 0,04 a mesma faixa variava 10 pontos conforme onde se tocava. Daí
    `JANELA_REL = 0.08`. Ele e o teto de dispersão são **acoplados** — a
    0,10 a dispersão já encosta no teto e amostra boa começa a ser recusada;
  - **sombra dura sobre apenas uma das amostras produzia falso "conforme"**
    (piso real de 27,6 pontos medindo 52,8 e passando). Daí
    `LRV_MINIMO_CONFIAVEL`.
  Tudo isso foi ajustado contra foto **simulada**, não real. A margem contra
  instrumento continua não medida, e a bancada de calibração segue sendo
  pré-requisito para uso comercial.
- **O que a trava de sombra não pega:** sombra suave, que desloca o número sem
  deixar a amostra escura. Resolver de verdade exige **referência fotométrica
  na cena** — um cartão cinza de refletância conhecida sob a mesma luz. É o
  gêmeo fotométrico do marcador de escala da fotogrametria, e cai na mesma
  decisão de produto: o auditor passa a levar um alvo impresso.
- **Testes:** `tests/test_contraste.py` (29), metade deles sobre a recusa de
  amostra ruim, não sobre a fórmula. Os valores esperados vêm da
  fórmula, não de captura de tela: preto contra branco tem que dar exatamente
  100 pontos.

**Contagem de campos manuais (métrica da regra nº7):** o VIS01 saiu de
"impossível de preencher" para "dois toques". Dos 22 parâmetros, a foto agora
alimenta 3 (VIS01 por colorimetria, POR03 e VIS02 pelo VLM) e o sensor
alimenta 3 (inclinações). Ver a análise de escala/homografia registrada na
conversa de ago/2026 para o caminho até ~17.

## Anonimização de rosto e placa (RNF05 / LGPD) — implementada ago/2026

`app/anonimizar.py`. Roda em `POST /api/auditar` **antes** do `write_bytes`:
o original nunca toca o disco. Como `app/vision.py` lê do caminho salvo, é a
versão borrada que sobe para o Gemini — não há um segundo ponto a proteger.

- **Detector:** Haar cascade do OpenCV (rosto frontal + perfil + placa),
  `opencv-python-headless<5`. Apache 2.0 + MIT, compatível com uso comercial
  fechado. Nada é baixado em tempo de execução, nada roda em GPU.
- **Versão travada em `<5` de propósito:** o OpenCV 5 removeu o
  `CascadeClassifier` e as cascatas empacotadas. Atualizar desliga a
  anonimização **sem quebrar nada** — o módulo detecta esse caso e grita no
  log, mas o jeito certo de migrar é trocar o detector, não a versão.
- **Borrão:** mosaico (6 blocos no lado maior) + gaussiano por cima. Mosaico
  porque só desfoque gaussiano é reversível o bastante para o rosto continuar
  reconhecível.
- **Nunca trava o fluxo (decisão explícita):** foto ilegível, detector que
  quebra ou OpenCV ausente ⇒ a foto original é salva e um `AVISO:` vai para o
  stderr. Perder a captura do auditor em campo seria pior. Consequência a
  aceitar conscientemente: existe caminho em que a foto vai ao disco sem
  borrar — por isso o aviso é ruidoso.
- **Limite honesto, não escrever "conforme LGPD" em material comercial:**
  Haar erra (perde perfil forte, máscara, contraluz, rosto pequeno) e a
  cascata de placa foi treinada em placa russa, que não tem a proporção da
  Mercosul. É redução de risco, não conformidade certificada. A tela de
  captura deve seguir orientando o auditor a não fotografar pessoas.
- **Testes:** `tests/test_anonimizar.py` (17). A cascata real é exercida
  contra um rosto sintético desenhado — a suíte não guarda foto de rosto de
  verdade, que é exatamente o dado que o módulo existe para proteger.

## Camada de visão ligada — `.env` e aferição (ago/2026)

**`app/config.py`** — leitor de `.env` de vinte linhas, sem `python-dotenv`.
A regra de estilo deste documento diz que cada `pip install` é dívida, e o que
precisamos do dotenv não tem caso de borda relevante aqui.

- **Precedência: o ambiente sempre vence o arquivo.** Variável já definida no
  ambiente nunca é sobrescrita pelo `.env`. No Render e no Spaces a chave é
  injetada como variável de ambiente, e um `.env` esquecido dentro da imagem
  não pode sequestrar a configuração do serviço publicado.
- `.env` está no `.gitignore` e **não entra no repositório em hipótese
  nenhuma** — é onde mora a chave. O que está versionado é `.env.exemplo`.
- Carregado em `app/main.py` **antes** de `_resolver_dados()`, que já lê
  `AXIS_DADOS`.
- `/api/versao` passou a informar `visao: {configurada, modelo}`. **Não expõe
  a chave, nem prefixo nem sufixo dela** — o endpoint é público e serve para
  conferir deploy no celular, em rede que não controlamos.

**`ferramentas/aferir_visao.py`** — bancada de medição de acurácia do VLM,
entregável da semana 3 do `README.md`. Fica fora de `app/` de propósito: nada
ali roda em produção. Dois comandos: `gabarito` gera a planilha em branco para
preenchimento humano, `rodar` executa o VLM e compara.

- **Anonimiza antes de enviar**, igual ao caminho de produção — uma bancada
  que mandasse o original ao Gemini estaria medindo um sistema diferente do
  que roda.
- **Separa falso positivo de falso negativo.** Taxa de acerto sozinha engana:
  pela regra nº5, dizer que existe rampa onde não existe é atestar
  acessibilidade inexistente. Detector com 90% de acerto e falso positivo alto
  é pior, para este produto, que um de 80% que erra para o lado cauteloso.
- Célula vazia no gabarito sai da conta (regra nº3 aplicada à medição: um
  gabarito chutado pela metade produz uma acurácia bonita e falsa).

## Responsabilidade técnica — implementada ago/2026

`app/responsavel.py`. Separa dois papéis que antes se confundiam num campo de
texto livre: **quem coletou** (`auditor`, pode ser estagiário) e **quem
responde tecnicamente** pelo documento (CAU/CREA + ART/RRT).

**Decisão explícita — o AXIS não assina nada.** O roadmap de curto prazo pedia
decidir *como* o profissional assina; a decisão é a mais simples que funciona:
o sistema registra a declaração de responsabilidade e imprime o campo de
assinatura no laudo. Assinar é ato do profissional, fora do sistema — à caneta
no PDF impresso ou por certificado ICP-Brasil em ferramenta externa.
Assinatura criptográfica mal feita é pior que nenhuma, porque aparenta
validade jurídica que não tem, e equipe de duas pessoas não sustenta cadeia de
certificados, carimbo do tempo e revogação. Integrar com gov.br/ITI é item de
médio prazo, quando houver demanda real — não invenção nossa.

- **Regra de tudo-ou-nada:** só há responsabilidade técnica com nome,
  conselho + registro e número de ART/RRT, os três. Preenchimento parcial é
  tratado como ausente e o laudo **diz o que está faltando**. É a regra nº5
  aplicada ao campo jurídico: sugerir respaldo profissional onde não há é a
  mesma classe de erro que atestar acessibilidade onde não há.
- **O sistema não valida o registro** contra CAU nem CREA. Não há consulta a
  base oficial, e o formato varia por estado e conselho — validação inventada
  daria falsa sensação de conferência. O sistema declara de onde veio o dado:
  foi digitado por quem preencheu.
- CAU emite **RRT**, CREA emite **ART**. O laudo rotula conforme o conselho.
- **Banco:** coluna `responsavel` (texto de listagem) mais a estrutura
  completa dentro de `resultado_json`. `Banco.iniciar()` ganhou migração por
  `ALTER TABLE ADD COLUMN` — sem ela, a versão nova quebraria no primeiro
  INSERT sobre um banco já existente, que é justamente o banco do celular do
  auditor em campo.
- **Laudo:** bloco "Responsabilidade técnica" com os dados e a linha de
  assinatura quando completo; tarja âmbar dizendo que o documento não tem
  responsabilidade assumida e listando as pendências quando não.
- **Formulário:** os campos ficam em "1. Identificação" e **não são limpos**
  ao iniciar nova auditoria — se repetem na mesma saída de campo, e o número
  da ART/RRT é o que mais cansa redigitar no celular.

## Rodada 01 com fotos reais — dois defeitos corrigidos (set/2026)

Primeiro teste do módulo de contraste contra foto de campo (7 fotos de piso
tátil do IFC Camboriú). Registro completo no Notion, página **Diário de
Diagnósticos**. Os dois defeitos abaixo só apareceram com foto real — nenhum
deles é visível em imagem sintética.

### 1. A anonimização estava falsificando a medição

O anonimizador é Haar cascade, e o padrão repetitivo de calotas do piso tátil
dispara a cascata de rosto: **13 regiões falsas em 7 fotos de chão**, sem
nenhuma pessoa, borrando trechos em 5 das 7. O borrão caía sobre o próprio
piso medido, e mosaico **homogeneíza pixel**: numa das fotos a dispersão da
amostra caiu de 23,0 para 7,6, e uma amostra que a trava de qualidade recusaria
corretamente passou a ser aceita — com o valor deslocado de 35,3 para 37,4.
Proteção de privacidade fabricando confiança que a foto não tem: falso
"conforme" por um caminho que ninguém tinha previsto.

**Correção:** `_processar_fotos` agora devolve também os bytes ORIGINAIS, em
memória. O que vai para o disco, para o laudo e para o Gemini continua sendo a
versão borrada; o que alimenta a medição é o original, que nunca é gravado.
`contraste.medir` passou a aceitar bytes além de caminho — por correção, não
por conveniência.

**Regra que fica:** medida derivada de imagem se faz sobre o pixel que a
câmera produziu. Qualquer transformação aplicada antes (borrão, redimensiona-
mento, recompressão) é adulteração da medida, mesmo quando feita por um bom
motivo.

### 2. A trava de sombra recusava piso tátil escuro de verdade

Piso tátil grafite em ambiente interno mede LRV 8,8 e 9,6 — abaixo do piso de
10 — e era recusado como "sombra" nos dois casos mais fáceis do conjunto, onde
o contraste real era de 38 e 48 pontos, ambos conformes com folga. A trava
falhava exatamente onde o produto precisa acertar.

O discriminador já existia e não era usado: **sombra dura tem dispersão alta**
(27,9 e 17,0 nas fotos externas da mesma rodada); **superfície escura uniforme
tem dispersão quase nula** (0,7 e 1,1).

**Correção em três estados**, em vez de dois:
- escura **e irregular** ⇒ bloqueio, o critério fica "não avaliado" (inalterado);
- escura **e uniforme** ⇒ mede, mas a medida fica **pendente de confirmação**;
- normal ⇒ vale como critério.

**Por que pendente e não aceita:** sombra uniforme sobre piso claro também é
escura e uniforme. Pixel nenhum separa os dois casos — isso exigiria referência
fotométrica na cena (cartão cinza de refletância conhecida), o mesmo problema
da escala, na versão fotométrica. Como o sistema não pode decidir, ele não
decide: pergunta uma linha ao auditor ("as duas superfícies estavam sob a mesma
luz?") e só então a medida entra no índice. `lrv_mesma_luz` ausente é tratado
como "não confirmado", nunca como "sim" — regra nº3 aplicada a um fato que
ninguém informou.

Uma pergunta destravou dois dos seis casos sem abrir nenhuma suposição.
Ver `_lrv_vale_como_criterio` em `app/main.py`.

### Resultado da rodada, antes e depois

| | antes | depois |
|---|---|---|
| medições que viraram critério | 2 de 6 | 2 de 6 + 2 pendentes de 1 toque |
| aprovações pelo motivo errado | 1 | 0 |
| recusas incorretas | 2 | 0 |

### 3. O laudo declarava conformidade tendo olhado quase nada

Um laudo de piso tátil saiu **"100% — CONFORME"** com 1 critério avaliado de
17. O índice nunca esteve errado (sempre foi "dos critérios avaliados"), mas a
palavra ao lado dele é lida como "este local está acessível". Falso "conforme"
produzido por omissão em vez de por erro.

**Correção:** `_consolidar` passou a calcular **cobertura** — peso avaliado
sobre peso de tudo que o motor sabe verificar — e a classificação ganhou um
quarto estado: **"CONFORME NO QUE FOI AVALIADO"**, usado quando nada reprovou
mas a cobertura ficou abaixo de `COBERTURA_MINIMA_PARA_CONFORME` (40%).
No laudo, cobertura baixa também **nunca sai verde**: quem olha de longe lê a
cor antes do número.

Reprovação crítica continua vencendo tudo — cobertura baixa não suaviza
"NÃO CONFORME".

### 4. A janela de amostragem foi validada contra foto real

`JANELA_REL = 0.08` estava marcado como "ajustado contra foto SIMULADA,
confirmar contra foto real". Confirmado: varrendo de 4% a 25% nas seis fotos
com piso tátil, 8% é o ponto de equilíbrio. Acima de 12% a janela começa a
invadir a peça vizinha (numa foto interna a dispersão saltou de 3,3 para 35,9).

**Achado que fecha uma dúvida de projeto:** nos dois pisos externos a
dispersão **não cai abaixo do teto em nenhum tamanho de janela** (18 a 31
pontos de 4% a 25%). A recusa daquelas amostras não é janela mal dimensionada
— é limite do método. Piso tátil sem contraste de cor, sob sol e sombra dura,
não é mensurável por colorimetria de foto sem referência fotométrica na cena.
Não gastar mais tempo tentando ajustar parâmetro para esse caso.

**O que continua em aberto:** o falso positivo do anonimizador em si (13 em 7
fotos) não foi corrigido — apenas deixou de contaminar a medição. Mexer nos
parâmetros da cascata arrisca enfraquecer a detecção de rosto real, que é a
função dela. Avaliar quando houver dataset de fotos com e sem pessoas.

### Conjunto de aferição versionado

`fotos-teste/` guarda as sete fotos, o `gabarito.csv` preenchido à mão e um
`LEIA-ME.md`. **`piso-05.jpeg` é o controle negativo**: passeio de pedra
intertravada, textura de material e nenhum piso tátil. Se a camada de visão
afirmar que há piso tátil ali, é falso positivo puro — afirma sinalização de
segurança onde não existe. Essa linha do gabarito vale mais que as outras seis.

## O número grande do laudo — três defeitos corrigidos (set/2026)

Encontrados olhando um laudo real da rodada 02. O índice sempre foi
"porcentagem do peso avaliado que está conforme" — a conta nunca esteve
errada, mas o que ela comunicava, sim.

**1. Zero inventado.** Foto que não permitiu avaliar critério nenhum saía com
um "0%" enorme ao lado de "SEM DADOS". "0%" se lê como *este lugar é
totalmente inacessível*, quando significa *não consegui medir nada*.
`indice_conformidade` agora é `None` nesse caso, e o cartão mostra "—" em
cinza, com a frase "isto não é uma nota baixa: é ausência de medição".
Regra nº3 aplicada ao índice: zero é um valor, e valor não medido não se
inventa.

**2. Cobertura promovendo vermelho a âmbar.** A trava "cobertura baixa nunca
sai verde" foi escrita ANTES das faixas de cor e devolvia âmbar para qualquer
cobertura baixa — inclusive para índice 0. Fazia o oposto do pretendido:
suavizava resultado ruim em vez de impedir verde indevido. Agora a regra tem
um sentido só: **cobertura baixa pode rebaixar verde para âmbar, nunca
melhorar nada.** Há teste travando isso, porque é fácil reintroduzir ao mexer
na ordem.

**3. Porcentagem sobre amostra de um.** Com um critério avaliado o índice só
pode dar 0% ou 100% — precisão que a amostra não tem, e que soa como nota do
prédio. Abaixo de `MINIMO_DE_CRITERIOS_PARA_PERCENTUAL` (3) o cartão mostra a
**fração** ("0 de 1"), que diz a mesma coisa sem fingir escala.

**4. Classificação incoerente.** 0% com "PARCIALMENTE CONFORME" ao lado. Se
tudo que deu para avaliar reprovou, não há parte conforme: agora é
"NÃO CONFORME". "PARCIALMENTE CONFORME" exige pelo menos um conforme.

A tela do app (`static/index.html`) repete as mesmas três regras. **Se mudar
uma, mude a outra** — tela e PDF não podem contar histórias diferentes sobre
o mesmo número.

## Rodada 02 — calçada da rodovia, luz difusa (set/2026)

Duas fotos de piso tátil avermelhado sobre concreto claro, ao ar livre, em
luz difusa de manhã. Contraste medido: **3,0 e 5,1 pontos** contra os 30 que
a norma exige. Não conformidade real e grave — aquela sinalização é
praticamente invisível para quem tem baixa visão.

**As duas mediram limpo**: dispersão baixa nas quatro amostras, nenhum
bloqueio, nenhuma confirmação pedida. Primeiro veredito de campo direto e sem
ressalva que o sistema produziu.

**Achado que vira instrução de captura:** o problema das fotos externas da
rodada 01 nunca foi "ser externa" — era **sombra dura**. Sob luz difusa,
calçada ao ar livre mede tão bem quanto corredor interno. Orientar captura de
manhã cedo ou em dia nublado, evitando sol de meio-dia.

**Não conformidade que o sistema não vê:** uma das fotos tem peças de piso
tátil trincadas e soltas. Não existe critério de integridade da sinalização
nos 22 parâmetros — candidato a novo critério.

## Aferição da camada de visão — primeira rodada completa (set/2026)

12 fotos reais do IFC Camboriú contra gabarito preenchido à mão. Saída em
`fotos-teste/afericao-visao-set2026.csv`. **95% de acerto (75/79), 0 falhas de
chamada.** Primeiro número de acurácia que o projeto tem — até aqui a resposta
à pergunta de banca era "não medimos".

| elemento | avaliado | acerto | falso+ | falso− | taxa |
| --- | --- | --- | --- | --- | --- |
| tem_rampa | 12 | 10 | **2** | 0 | 83% |
| tem_degrau_entrada | 9 | 8 | 0 | 1 | 89% |
| tem_corrimao | 12 | 12 | 0 | 0 | 100% |
| tem_piso_tatil_alerta | 12 | 11 | 0 | 1 | 92% |
| tem_piso_tatil_direcional | 12 | 12 | 0 | 0 | 100% |
| tem_sia | 12 | 12 | 0 | 0 | 100% |
| obstaculos_na_calcada | 10 | 10 | 0 | 0 | 100% |

**O controle negativo passou.** `piso-05` (passeio intertravado, sem piso tátil
nenhum) não gerou piso tátil fantasma — a linha que valia mais que as outras.

**Os dois falsos positivos são ambos `tem_rampa`, e são o erro da regra nº5:**

- `piso-04` — soleira com faixas antiderrapantes lida como "rampa com piso
  antiderrapante". Caso genuinamente ambíguo; o gabarito humano marcou degrau.
  Na mesma foto o modelo também perdeu o degrau (falso negativo), ou seja,
  trocou uma barreira por uma solução.
- `piso-06` — **declarou rampa onde há meio-fio** entre a vaga acessível e a
  calçada. É a foto em que a barreira É o assunto: vaga com SIA pintado e sem
  rebaixamento para chegar nela. O modelo afirmou acessibilidade exatamente
  onde ela falta.

**Mitigação que já existia e funcionou:** `tem_rampa` **não alimenta critério**
— `para_medicoes` só promove `macaneta_tipo` e `sia_presente`. Os dois falsos
positivos não entraram em índice nenhum; aparecem no laudo como indicação, no
bloco que diz "Indicação, não medição". A decisão de ago/2026 de não deixar
flag de presença virar critério foi o que segurou este caso.

### Segunda rodada — maçanetas, e o que a confiança realmente mede (set/2026)

Entraram `porta-01` (bola) e `porta-02` (alavanca), fechando o buraco de
`macaneta_tipo`, que estava 0/0 e é **um dos dois únicos campos que viram
critério**. Resultado: **2/2, 100%** — a metade do que a visão decide no laudo
saiu de "nunca medida" para "medida e correta".

Com 14 fotos: **97% (90/93)**.

**Correção de uma afirmação da primeira rodada.** Ficou registrado que "a
confiança declarada é inerte". Está errado, e o erro veio da amostra: as 12
fotos iniciais eram todas de cena aberta. Com as duas fotos de maçaneta em
close, a confiança **disparou corretamente** (`baixa` nas duas) — são fotos em
que nenhum elemento de rota aparece, e o modelo declarou insegurança sobre o
que não dava para ver, acertando `macaneta_tipo` ao mesmo tempo.

A caracterização certa é mais útil que a anterior:

> `confianca` é um sinal de **"o enquadramento mostra isto?"**, não de **"eu
> estou certo?"**. Ela dispara quando o assunto está fora do quadro; não
> dispara quando o modelo lê errado algo que está claramente visível.

Isso justifica a trava existente (confiança baixa não alimenta critério) e ao
mesmo tempo proíbe tratá-la como rede de segurança contra leitura errada.

**Sinal que funciona contra ambiguidade: discordância entre rodadas.** Quatro
rodadas sobre as mesmas fotos mostraram que `piso-04` (soleira com faixas
antiderrapantes) **alterna a resposta em todas as quatro** — é o caso
genuinamente ambíguo do conjunto, e a discordância o denuncia sem perguntar
nada ao modelo. Caminho concreto para o futuro: rodar a detecção duas vezes e
marcar como não confiável o campo que discordar. Custo: duas chamadas.
**Limite:** discordância pega ambiguidade, não erro sistemático — `piso-06`
concordava consigo mesmo e estava errado nas duas rodadas.

**`temperature: 0` não dá determinismo.** O comentário em `vision.py` dizia
"determinismo máximo"; quatro rodadas sobre as mesmas fotos desmentem. O
comentário foi corrigido.

### Mudança de prompt medida, mantida por causa da regra nº5

A definição de rampa foi afiada para excluir explicitamente o que o modelo
confundia: meio-fio, soleira com faixa antiderrapante e caimento de drenagem.
Medido em duas rodadas antes e duas depois:

| foto | antes | depois | leitura |
| --- | --- | --- | --- |
| `piso-06` (meio-fio lido como rampa) | ERRO, ERRO | ok, ok | **corrigido** |
| `piso-04` (soleira antiderrapante) | ERRO, ok | ERRO, ok | moeda ao ar, sem relação com o prompt |
| `piso-07` (bancos de praça) | ok, ok | ERRO, ERRO | **regressão causada pelo prompt** |

A contagem total não mudou (97% antes e depois), mas **a troca é favorável e é
por isso que a mudança fica**: saiu um falso positivo em `tem_rampa`, que
afirma acessibilidade onde há meio-fio, e entrou um em
`obstaculos_na_calcada`, que reprova banco de praça a mais. Um erra para o
lado que a regra nº5 chama de mais grave; o outro erra para o lado cauteloso.

**Limite metodológico a respeitar:** 14 fotos, com variação de 1 a 2 campos
entre rodadas idênticas. Diferenças pequenas de acurácia **não são
mensuráveis** neste conjunto — só efeitos que se repetem nas duas rodadas
(como os três da tabela) valem como sinal. E ajustar prompt medindo no mesmo
conjunto é sobreajuste: para decidir mudanças finas, o conjunto precisa
crescer e ganhar um recorte separado de validação.

## Escopo do Bloco 1 (calçada) — restrito à entrada do ambiente (set/2026)

Decisão de produto (10/set/2026, a partir de conversa direta sobre o que a Ficha de Validação Normativa deveria
cobrir): o Bloco 1 (CAL01/CAL02/CAL03) audita **apenas a calçada/rota de acesso à entrada do ambiente avaliado**
— o trecho entre o limite do lote e a porta de entrada. **Não audita malha viária pública, quadra ou outros
pontos da rua.** Isso formaliza, no artefato que vai para validação normativa, algo que já era a resposta dada à
banca (ver seção "Problema" acima: *"Hoje o AXIS audita fachada/edificação"*) — agora explícito também na ficha
que o consultor técnico revisa, para que ele não valide um escopo mais amplo do que o produto realmente cobre.

**O que mudou de fato:** só o título e a descrição de CAL01/CAL02/CAL03 na Ficha de Validação Normativa
(AXIS-VN-001, versão preenchível gerada para Marcos Vitalis) — de "calçada e rota externa" para "calçada de
entrada do ambiente", com uma nota de escopo explícita no topo do bloco. **O que não mudou:** os valores e
limites em si (`app/nbr9050.py`) continuam os mesmos — mínimo 1,20 m de largura, mínimo 2,10 m de altura livre,
máximo 3,0% de inclinação transversal. Só o contexto de onde esses limites se aplicam ficou mais estreito.

**Por que isso importa para a revisão do Marcos:** CAL01 (largura da faixa livre) é 1 dos 3 únicos parâmetros
marcados CRÍTICO (peso 5) — pela regra de veto em `_consolidar()` (`app/rules.py`), se esse item reprovar, o
laudo inteiro vira "NÃO CONFORME" automaticamente, não importa o resto. Vale ele confirmar explicitamente se a
NBR 9050 trata esse trecho de acesso como parte da "rota acessível" (o que sustentaria manter CAL01 como
crítico) ou se a leitura normativa correta exige outro enquadramento — usar o campo de correção/observação do
bloco na ficha se for o caso.

**Pendência:** se o produto evoluir para cobrir calçada pública/malha viária no futuro, isso é vertical nova
(relacionar com a "vertical 4 — conformidade urbanística municipal" do roadmap de longo prazo), não uma
expansão do Bloco 1 atual.

## Sondagem com entradas hostis — defeitos fechados (set/2026)

Auditoria feita antes de abrir aos primeiros usuários: o endpoint foi
bombardeado com payload torto, upload falso e texto malicioso. Cinco defeitos,
todos corrigidos.

**1. HTML do usuário entrava no laudo (o mais grave).** Um local chamado
`<script>alert(1)</script>` virava script executável dentro de um documento
que circula por e-mail e WhatsApp, e `<b>CAU 12345</b>` virava registro
profissional em negrito. Agora tudo que o auditor digita passa por `esc()` em
`app/report.py`. Não é só segurança — é integridade: laudo em que o conteúdo
digitado altera a forma não é laudo.

**2. Payload torto virava HTTP 500.** `payload` não-JSON, lista, `null` ou
`"abc"` num campo de metros derrubavam a requisição. Novo módulo
`app/saneamento.py`: JSON inválido vira **400 com mensagem em português**, e
valor inválido em campo conhecido **vira ausente, nunca zero** — que é o que a
regra nº3 manda. Recusa também booleano em campo numérico (em Python `True` é
1, e viraria 1,00 m em silêncio), infinito e NaN, e corta texto acima de 300
caracteres.

**3. Upload aceitava qualquer arquivo.** Texto puro, arquivo vazio e um `.php`
eram gravados em disco sem reclamação. Agora `_e_imagem()` abre e verifica
antes de gravar, a extensão vem do conteúdo e não do nome enviado, e há teto
de 25 MB por foto.

**4. `foto: -1` media a foto errada em silêncio.** Índice negativo dá a volta
na lista em Python: mediria a última foto enquanto o laudo diria que mediu a
primeira. Atribuição errada em silêncio é pior que recusa.

**5. Sem login.** Ver abaixo.

**O que passou na sondagem sem precisar de correção:** travessia de caminho em
`/laudo/{id}` (404, o Starlette normaliza), a pasta de uploads não é servida
pela web, e o texto livre do VLM (`observacao`) nunca chega ao laudo — só
booleanos e enums passam por tabelas de tradução, que é a disciplina de
esquema da regra nº4 pagando dividendo inesperado.

## Login mínimo (set/2026)

`app/contas.py` + tabela `usuarios` + `ferramentas/usuario.py`.

**O que é:** uma porta, para o produto sair a campo sem ficar aberto a quem
tiver o endereço. **O que não é:** sistema de identidade — sem cadastro
aberto, sem recuperação de senha, sem papéis. Substituir quando houver usuário
pagante.

- **Zero dependência nova.** `hashlib.scrypt` para a senha, `hmac` para
  assinar o cookie, `secrets` para comparar em tempo constante.
- **Senha nunca é guardada**, só o hash scrypt com sal por usuário.
- **Sessão assinada, não armazenada:** cookie com usuário e validade,
  assinado com `AXIS_SEGREDO`. Sem tabela de sessões, e reiniciar o servidor
  não desloga ninguém. Cookie `HttpOnly` e `SameSite=Lax`.
- **Middleware, não dependência por rota.** Tudo que não está na lista
  `ABERTAS` exige sessão, então esquecer de proteger um endpoint novo **falha
  fechado**.
- **Resposta por tipo de cliente:** navegador é redirecionado para `/login`,
  chamada de API leva 401 com JSON — redirecionamento dentro de um `fetch`
  vira erro incompreensível na tela.
- **Mensagem única** para usuário inexistente e senha errada: dizer qual dos
  dois falhou entrega a lista de quem tem conta.
- **Conta só se cria no servidor:** `python3 ferramentas/usuario.py criar NOME`.
  *(Superado em set/2026: o cadastro passou a ser aberto, com verificação de
  e-mail — ver "Pronto para publicar" abaixo. A CLI continua existindo.)*
  Senha pedida sem eco, nunca como argumento (argumento fica no histórico do
  shell e na lista de processos).

**Antes de publicar:** defina `AXIS_SEGREDO` no `.env`. Sem ele o servidor
sorteia um a cada subida e todo reinício desloga todo mundo — há aviso no log.
Em HTTPS, defina também `AXIS_COOKIE_SEGURO=1`.

## Arranque do contêiner publicado — set/2026

`ferramentas/preparar_deploy.py`, chamado pelo `CMD` do Dockerfile antes do
uvicorn. Existe porque nem o Hugging Face Spaces nem o Render dão shell, e os
dois erros de configuração abaixo são invisíveis até doerem.

- **Sem `AXIS_SEGREDO`, o contêiner NÃO sobe.** É erro de deploy: aparece no
  log no momento do deploy, com o operador na frente do painel. Deixar subir
  trocaria uma falha visível por sessões morrendo em silêncio semanas depois,
  com o auditor em campo.
- **Sem nenhuma conta, o contêiner sobe e grita.** Pode ser o primeiro deploy,
  com a conta a caminho pelas variáveis abaixo; derrubar aqui atrapalharia.
- **Conta inicial por variável de ambiente:** `AXIS_USUARIO_INICIAL` e
  `AXIS_SENHA_INICIAL`, definidas nos segredos do serviço. Sem isso o app
  publicado fica **trancado para sempre** — o portão de login barra inclusive
  quem publicou, e não há shell para rodar `ferramentas/usuario.py`. Só cria
  se **não houver nenhuma conta**: a variável esquecida no painel nunca
  reabre uma senha antiga.
- O guard carrega o `.env` antes de checar, para avaliar exatamente a mesma
  configuração que a aplicação vai ver. No contêiner o `.env` não existe (está
  no `.dockerignore`) e isso vira no-op.

**Checklist de publicação:** definir `AXIS_SEGREDO`, `GEMINI_API_KEY`,
`AXIS_USUARIO_INICIAL`, `AXIS_SENHA_INICIAL` e `AXIS_COOKIE_SEGURO=1` nos
segredos do serviço; depois do primeiro acesso, trocar a senha e remover
`AXIS_SENHA_INICIAL` do painel.

## Pronto para publicar — bloqueadores fechados (out/2026)

Análise "o que falta para postar o app" feita depois do cadastro aberto
(commit `fed4e47`). Cinco bloqueadores; os de código foram fechados aqui.

**1. Todo usuário via as auditorias de todos (o mais grave).** O commit do
cadastro dizia "galeria do próprio usuário", mas o filtro nunca existiu:
`/api/auditorias` listava o banco inteiro e `/api/exportar/tudo` baixava laudos,
fotos e ART/RRT de todo mundo. Agora a tabela tem coluna `dono` (migração por
`ADD COLUMN`, como as anteriores) e listagem, exportação, `/laudo/{id}` (HTML,
JSON, PDF) e o rascunho de `/api/analisar` filtram pelo e-mail da sessão.
- Laudo de outro usuário dá **404, não 403** — "existe, mas não é seu"
  confirmaria o id.
- Auditoria antiga com `dono` NULL **não aparece para ninguém**: falha fechada,
  não há como saber de quem era.
- `_usuario()` devolve `""` sem sessão, nunca `None` (que no banco significa
  "sem filtro"). Se uma rota for aberta por engano, ela não entrega o banco.

**2. A conta inicial do deploy nascia bloqueada.** `preparar_deploy.py` criava
`AXIS_USUARIO_INICIAL` sem `verificado=True`; com a verificação de e-mail, o
login respondia "e-mail não verificado" e o app publicado ficava trancado sem
shell. Corrigido e travado em `tests/test_preparar_deploy.py`.

**3. Laudo regenera do banco.** `/laudo/{id}` agora lê o `resultado_json` do
banco quando o arquivo em `laudos/` sumiu (disco efêmero). O `resultado_json`
já carrega as fotos embutidas, então o laudo regenerado sai igual. Com isso,
`DATABASE_URL` sozinha passa a preservar laudos, não só a lista.

**4. Limite de tentativas** (`app/limite.py`): login (por IP e por e-mail),
cadastro, recuperação e rotas de token. Em memória, um processo — coerente com
"sem cache, sem Redis". IP lido do **fim** do `X-Forwarded-For` (o começo é
forjável; atrás do Render/ngrok o IP da conexão é o do proxy). Recusa por
e-mail em "esqueci minha senha" é **silenciosa** (mesma resposta), senão
revelaria que a conta existe. Tentativa recusada não conta, senão o dono
legítimo ficaria bloqueado para sempre.

**5. Termos e privacidade** (`static/privacidade.html`, rota `/privacidade`,
aberta sem login). Aceite obrigatório no cadastro (só no cliente). O contato
vem de `AXIS_CONTATO`; sem ele a página diz "contato ainda não definido" em vez
de esconder a falta. **Texto escrito pela equipe técnica, não revisado por
advogado.** Declara o envio das fotos (borradas) ao Google — no plano gratuito
da API do Gemini o Google pode usar o conteúdo; com usuário real, ativar
faturamento no AI Studio.

**Outros:**
- Tela de cadastro deixou de prometer e-mail em modo dev (`/api/sessao` informa
  `email_modo_dev`) e rola até a caixa do link — no celular ela ficava abaixo
  da dobra e passava despercebida (aconteceu no primeiro teste real).
- `preparar_deploy.py` avisa no log quando falta SMTP ou `AXIS_CONTATO`.
- **A suíte não lê mais o `.env` local** (`AXIS_SEM_ENV`, definido no
  `conftest.py`). Com `AXIS_COOKIE_SEGURO=1` no `.env`, cinco testes de login
  falhavam só na máquina de quem tinha a variável — o `reload` do `main`
  desfazia o `monkeypatch.delenv`.
- `render.yaml`: blueprint do Render **Starter + disco de 1 GB** em `/data`. O
  disco persistente só existe em plano pago; com ele o SQLite funciona sem
  banco externo. Depois do deploy, conferir em `/api/versao` que `dados` é
  `/data`.

**O que continua com a equipe (não é código):** criar o serviço no Render,
configurar SMTP, definir `AXIS_CONTATO`, ativar faturamento do Gemini, revisar
o texto de privacidade, e a validação normativa com o Marcos
(`VERIFICADO_CONTRA_NORMA_OFICIAL` segue `False`; o laudo já se declara
"documento preliminar"). Testar memória com fotos reais de 12 MP no plano de
512 MB antes de divulgar.

## Limpeza do repositório (out/2026)

O repositório passou a conter só o app. **Removidos:** `Claude outputs/`
(pitch, roteiro, laudos de exemplo, prints), `marca/` (ativos brutos; os
ícones em uso estão em `static/icons/`), as fichas de validação normativa,
`AGENTS.md`, `.kiro/`, `rodar.sh` e `exemplo.py`. O que vale guardar foi para
o Google Drive, pasta **AXIS — Documentos**: deck do pitch, roteiro de fala,
estado do projeto, laudo de exemplo, fichas do Marcos (PDF preenchível e
DOCX) e o símbolo da marca em PNG. Referências a esses arquivos nas seções
acima são histórico.

Comentários e docstrings foram reduzidos ao "porquê" que evita regressão, em
uma a três linhas; a explicação longa de cada decisão vive neste arquivo.
Ao escrever código novo, siga o mesmo padrão: comentário curto no código,
contexto aqui.

## Primeiro uso real no iPhone — correções (out/2026)

Publicado no Render (Starter + disco). O primeiro uso pelo celular mostrou:

- **Inclinômetro dava 200%+ com o celular levemente inclinado.** A conta pegava
  o maior entre beta e gamma, pensada para o celular apoiado de lado; na mão
  ela lia 60–90°. Agora mede a inclinação do **plano** com o celular deitado na
  rampa, tela para cima: `acos(|cos β · cos γ|)`. Acima de 20° não há leitura
  (celular fora de posição). **Sensor sem dado virava 0° e "CONFORME"** — falso
  conforme pela regra nº5; agora não há leitura nenhuma.
- **Aba "Auditar" jogava para a tela inicial** no meio da auditoria. Agora volta
  para a etapa em andamento ou para o resultado. O formulário é limpo quando o
  laudo sai (auditor e responsável técnico ficam).
- **Gemini lento:** uma chamada levou 69 s e a mesma, depois, 8 s — oscilação do
  plano gratuito, não "thinking". Espera máxima caiu para 40 s com uma
  repetição (pior caso ~85 s, antes ~6 min). Ativar faturamento ajuda; uma chave
  de quem assina o "Gemini Pro" (app de conversa) não muda nada na API.
- **iPhone:** "Gerar laudo" fixo ficava atrás da tab bar e o botão flutuante de
  Suporte cobria os botões. "Gerar laudo" voltou para o fluxo da página e o
  Suporte foi para o Perfil. Legenda do resultado estava cinza-escuro sobre
  grafite (ilegível) — corrigida.
- **Convite:** painel com link, copiar, WhatsApp e e-mail.

## Assinatura eletrônica simples — temporária (out/2026)

Pedido explícito: botão "Assinar laudo" para a engenheira usar no piloto. Não
contradiz a decisão "o AXIS não assina": é o **registro da declaração** de
quem revisou, declarado como tal no próprio laudo.

- `POST /api/laudo/{id}/assinar` (só o dono do laudo). Exige nome, conselho,
  registro e ART/RRT completos (mesma regra de tudo-ou-nada de
  `responsavel.py`) e o aceite da declaração "revisei e assumo a
  responsabilidade técnica".
- Grava nome, registro, ART/RRT, conta, data/hora (Brasília) e o **SHA-256 do
  conteúdo revisado**, calculado antes de a assinatura entrar. O código curto
  impresso no laudo são os 12 primeiros caracteres desse hash.
- O laudo diz: "Assinatura eletrônica simples, sem certificado digital
  ICP-Brasil". O aviso "Documento preliminar" continua.
- Assinar duas vezes dá 409; o PDF em cache é apagado para não circular a
  versão sem assinatura. Coluna `assinado_em` fora do INSERT, para um novo
  `salvar` não apagá-la.
- **O selo "Assinado" do Histórico era sorteado** pelo último caractere do id
  (≈2 de cada 3 laudos apareciam assinados sem ninguém ter assinado). Removido:
  agora vem de `assinado_em`.

**Achado junto:** o aviso "Documento preliminar" **não saía em laudo nenhum**:
`gerar_html` reaproveitava a variável `aviso` para a frase de cobertura e
sobrescrevia a ressalva. Corrigido, com teste.

**Outros:** foto pela câmera ou pela galeria (sem `capture`); resultado com
"Baixar laudo (PDF)" e "Abrir laudo (PDF)", com queda para HTML se o servidor
não gerar PDF.

## Recuperação de senha, cidade e tipo de local (out/2026)

- **Falha de segurança fechada:** sem SMTP, o link de **redefinição de senha**
  voltava na resposta de `/api/recuperar` — qualquer um que soubesse o e-mail
  de alguém trocava a senha dessa pessoa no app publicado. Agora esse link só
  aparece com `AXIS_MODO_DEV=1` (máquina de desenvolvimento; nunca no Render).
  Sem SMTP e sem modo dev, a tela "Esqueci minha senha" diz que a recuperação
  não está ativa; a troca é feita pela equipe pelo Shell do Render:
  `python ferramentas/usuario.py senha EMAIL`. O link de **verificação** de
  cadastro continua na tela (risco aceito: só confirma a conta recém-criada).
- **Filtro "Cidade" do Histórico adivinhava a cidade** pelo último pedaço do
  nome do local ("Hotel — Av. Atlântica, 1200" virava cidade "1200"). A
  Identificação ganhou os campos **Cidade** e **Tipo de local** (lista fixa em
  `saneamento.TIPOS_DE_LOCAL`; fora dela é descartado), gravados em colunas
  próprias; os filtros usam esses campos. Auditorias antigas ficam sem cidade,
  e não se adivinha.
- Troca de senha com botão "Mostrar" em cada campo.

## Contexto do projeto

Projeto de extensão universitária do IFC — Campus Camboriú, em processo de
submissão a programas de incubação. Consultor técnico: Marcos Vitalis,
arquiteto e urbanista, responsável por validar os parâmetros normativos.

O sistema é **pré-diagnóstico de triagem**, não laudo com valor legal. Laudo
de acessibilidade exige ART ou RRT de profissional habilitado no CREA ou CAU.
Todo relatório emitido deve conter essa ressalva.

## Origem acadêmica (Checkpoint 5, Extensão Universitária I — 2026.1)

Registro do documento acadêmico que originou o produto, para não se perder o
histórico de decisão. **Onde este documento diverge das regras acima, as
regras acima têm prioridade — o produto já evoluiu para além da proposta
original.**

- Nome completo do projeto acadêmico: AXIS — Visão Computacional de Auditoria
  para Acessibilidade em Ambientes Urbanos.
- Autoras no TCC/checkpoint: Fabricia Kalnin Loos, Maria Luiza Santos Suckow e
  Vitória Maria Carvalho da Mota. Orientação: profs. André Fabiano de Moraes
  e Joaquim M. M. Valverde.
- Consultoria de validação: Núcleo de Acessibilidade do IFC e APAE de
  Balneário Camboriú (pesquisa de campo + entrevista com a coordenadora).

**Decisões já superadas pela implementação atual** (mantidas aqui só como
histórico — não seguir):
- Detecção via YOLO puro → substituído por VLM (Gemini Flash-Lite) hoje, RF-DETR
  depois, por causa da licença AGPL do Ultralytics YOLO.
- Supabase/PostgreSQL com autenticação de usuários (RF05) → substituído por
  SQLite local; autenticação adiada; Postgres só entra se `DATABASE_URL`
  existir (Render free tier).
- Frontend Mobile multiplataforma (framework nativo) → substituído por
  HTML/JS puro, sem build step, rodando via URL no navegador do celular.
- Dashboards de Business Intelligence e "Accessibility Health Score" público
  para poder público/privado — ainda não implementado, avaliar se entra no
  roadmap de produto (ver seção de evolução para empresa).

**Validação de mercado (dados a preservar — usar em pitch/plano de negócio):**
- Pesquisa com público geral: 43 respostas válidas. 62,8% nunca ouviram falar
  da NBR 9050. 90,7% relatam encontrar locais que se dizem acessíveis online
  mas não são na prática ("sempre" 30,2% + "frequentemente" 60,5%). Confiança
  nos dados de acessibilidade da internet é baixíssima (só 2,3% dão nota
  máxima).
- Barreira física mais citada como crítica: calçadas esburacadas/desníveis
  (60,5%), seguida de piso tátil ausente/falho (14%) e rampas com inclinação
  incorreta (14%).
- Validação institucional (Núcleo de Acessibilidade do IFC): auditoria manual
  hoje é "lenta, cara e pouco escalável"; ferramenta de IA para laudo
  automatizado foi classificada como "extremamente útil, revolucionária".
  Depoimento do núcleo define o que um laudo precisa ter: diagnóstico claro
  dos obstáculos, sinalização visual/tátil, rotas/calçadas/estacionamento, e
  **plano de ação hierarquizado** (o que consertar primeiro) — não só métricas
  frias. Isso deve orientar o formato de `app/report.py`.
- Pesquisa de campo na APAE de Balneário Camboriú: rampa de entrada da própria
  instituição tem angulação incorreta — caso real que valida o produto e pode
  virar case/prova de conceito.
- Protótipo de UI (feito no Lovable, mobile-first) já validado presencialmente
  com a coordenação da APAE, com aceitação unânime.

**Cronograma histórico do checkpoint 5:** mar/2026 fundamentação teórica e
curso de visão computacional; abr/2026 entrevista APAE e primeiras imagens;
mai/2026 protótipo de interface; jun/2026 dataset inicial + YOLO no Colab
(hoje substituído, ver acima); jul/2026 fechamento da disciplina de Extensão I.

Documento fonte: `CheckPoint-5.pdf` (relatório final da disciplina de Extensão
Universitária I, IFC Campus Camboriú, 2026.1).

## Benchmark Sab.IA e pitch de 3 minutos no fluxo Nascer (set/2026)

Pedido explícito: pesquisar a Sab.IA — outra participante do Programa Nascer —, usá-la como
espelho de sucesso, e montar um pitch de 3 minutos num fluxo específico (o mesmo usado em
pitches de Super Pitch Day): problema com número → consequência geral na sociedade → quem
somos → plataforma → mercado (SaaS) → diferencial do produto → vendas → próximos passos
(investimento) → QR Code. Isto **não substitui** o "Pitch (versão enxuta, ago/2026)" acima —
aquele é o pitch analítico de banca, testado contra perguntas técnicas; este é o formato de
Super Pitch Day, mais visual e mais curto no texto por bloco. Os dois coexistem; usar o que o
formato do evento pedir.

### Quem é a Sab.IA (pesquisa via `iasabia.com`, set/2026)

Plataforma de IA para consultoria **ambiental** (licenciamento, estudos, laudos), não para
acessibilidade — mesmo programa de origem (Nascer), mercado adjacente, não concorrente.

- **Fundador:** Victor Valente Silvestre, engenheiro sanitarista/ambiental, 15 anos de
  licenciamento ambiental, 1.700+ processos geridos, mestrando em IA. Sócia tecnológica:
  QWize (empresa de IA e automação).
- **Produto:** 19 agentes de IA especializados (legislação, QGIS, HEC-RAS, fauna/flora,
  resíduos, carbono, AutoCAD), módulo de estudos ambientais, CRM ambiental, análise de
  documentos.
- **Modelo:** SaaS por assinatura, três planos — Semente R$69,90/mês, Raiz R$119,90/mês,
  Floresta R$249,90/mês (anual com ~33% de desconto).
- **Resultado no Nascer:** **2º lugar estadual** no Super Pitch Day do Programa Nascer 2025,
  **R$150 mil em subvenção econômica**.
- **Não divulgado:** número de clientes pagantes ou receita — mesmo estágio de tração que o
  AXIS hoje (validação e depoimentos, não vendas fechadas).

### Comparação direta

| Dimensão | Sab.IA | AXIS |
| --- | --- | --- |
| Setor | Consultoria ambiental (licenciamento) | Acessibilidade/segurança de edificação (NBR 9050) |
| Origem | Empresa privada + sócia de tecnologia (QWize) | Extensão universitária (IFC Camboriú) |
| Entrada de dado | Documentos e prompts em texto | Três fotos + sensor do celular |
| IA | 19 agentes de linguagem, uso amplo | Visão restrita a presença/categoria; medida vem de sensor/colorimetria, nunca de modelo |
| Modelo de negócio | SaaS, 3 planos (R$69,90–R$249,90/mês) | SaaS por profissional/escritório, hipótese ~R$150/mês (não validado) |
| Resultado Nascer | 2º lugar estadual, R$150 mil (2025) | Ainda não submetido/resultado desta edição |

**O que a Sab.IA valida para o AXIS:** que o mercado de profissionais técnicos regulados
(engenheiro/arquiteto) já paga por IA vertical B2B na faixa de R$70–R$250/mês, e que o
Programa Nascer premia com subvenção real (R$150 mil) uma tese nesse formato. É a referência
usada nos blocos "Mercado" e "Próximos passos" do pitch abaixo.

### Pitch de 3 minutos (fluxo Nascer, revisão de set/2026 — 8 blocos + QR, ~430 palavras)

**Revisão explícita pedida pela Vitória** sobre a primeira versão do pitch: (1) trocar o dado
de "pesquisa própria" do bloco de consequência por um dado de circulação/mobilidade de pessoas
com deficiência; (2) simplificar "quem somos" para "devs e um arquiteto", deixando claros os
processos de validação (APAE, formulários, entrevistas, landing page); (3) reduzir o
diferencial a 3 itens principais, com uma ilustração; (4) **remover o bloco de vendas** do
fluxo; (5) garantir que o QR code aponte para a landing page real
(`https://vmota09.github.io/axis-page/`). O texto abaixo já reflete essas cinco mudanças — é a
versão vigente, substitui o pitch da seção anterior.

> O Censo do IBGE de 2022 mostra que 84% dos brasileiros moram em rua com calçada — mas só
> 18,8% dela é livre de obstáculos. Entre as escolas públicas, apenas 26% têm instalações
> acessíveis. No papel, o prédio está acessível; na prática, não está.
>
> Isso afeta 14,4 milhões de brasileiros com deficiência — 7,3% da população, segundo o Censo.
> E não é falta de lei: é que ninguém fiscaliza na escala necessária. Segundo o Instituto
> Locomotiva/Uber, 79% das pessoas com deficiência já chegaram atrasadas ou perderam
> compromissos por falta de acessibilidade — cerca de 13 milhões de pessoas —, e 66% apontam a
> rua ou o trânsito como o lugar onde mais sofrem com isso ao se deslocar pela cidade.
>
> Somos devs e um arquiteto. Um time enxuto construindo o produto, com um arquiteto e
> urbanista atuante no mercado validando cada parâmetro normativo antes de ele virar critério
> no motor de regras. E não é só código: cada versão do AXIS já passou por gente de verdade,
> em campo, antes de virar pitch — piloto na APAE de Balneário Camboriú, formulário com
> público geral (n=43), entrevistas com o Núcleo de Acessibilidade do IFC e a coordenação da
> APAE, e uma landing page no ar captando interesse de arquitetos, engenheiros e prefeituras.
>
> O AXIS transforma três fotos e o sensor do celular em laudo técnico: entrada, piso e porta.
> O sensor mede a inclinação da rampa direto, sem estimar. Em segundos, o sistema confronta
> cada medida com a NBR 9050 e devolve um índice de conformidade e um plano de ação
> priorizado. Já testado com fotos reais de campo, com laudo em PDF e JSON, e fila offline
> para quando falta sinal na obra.
>
> É assinatura SaaS em três camadas: piloto gratuito, profissional a R$150 por mês — nosso
> ticket médio —, e escritório ou governo sob consulta. Começamos por Santa Catarina, mirando
> os 612 mil profissionais do CAU e do CREA no Brasil. Cada laudo manual custa hoje cerca de
> R$1.100 em pesquisa, cálculo e redação; por R$150 por mês, o profissional troca isso por uma
> assinatura.
>
> Não é um ChatGPT olhando a foto. Primeiro, a IA nunca inventa medida: só reconhece presença
> e categoria, e toda medida vem do sensor do celular ou de cálculo determinístico sobre o
> pixel. Segundo, o sistema nunca arrisca "conforme" na dúvida — reprova, ou marca como não
> avaliado. Terceiro, a evidência fica auditável na própria foto: as amostras usadas no cálculo
> ficam marcadas no pixel, e dois auditores, com a mesma foto, chegam ao mesmo número.
>
> O caminho que buscamos já tem espelho: a Sab.IA, também do Nascer, ficou em 2º lugar
> estadual e recebeu R$150 mil em subvenção para escalar a plataforma. É esse o degrau que
> buscamos agora — investimento para fechar o MVP em três meses, calibrar contra instrumento
> profissional e treinar nosso primeiro modelo de detecção próprio.
>
> Aponte a câmera e veja o AXIS ao vivo.

**Checagem de dados usados nesta versão:** 84%/18,8% (IBGE Censo 2022), 26% (QEdu), 14,4
milhões/7,3% pessoas com deficiência (IBGE, Censo 2022, divulgado em mai/2025 — primeira vez
que o IBGE publicou esse recorte), 79%/66% e ~13 milhões (Instituto Locomotiva/Uber, 2023,
n=800, 11 regiões metropolitanas, margem de erro 3,5 p.p. — substitui o dado de pesquisa
própria n=43 usado na versão anterior deste pitch, que passou a aparecer só como um dos
processos de validação em "quem somos"), 5,5% do PIB/295 prefeituras (CBIC, já checado na
versão anterior), 612 mil profissionais CAU+CREA (já citado no Plano de Negócio acima),
R$1.100/laudo manual (premissa já registrada no Plano de Negócio, não validada com cliente
real), dados da Sab.IA (site oficial `iasabia.com`, set/2026).

### Apresentação (pptx) gerada a partir deste pitch

Arquivo `AXIS-pitch-nascer.pptx`, entregue à Vitória em set/2026, com uma rodada de revisão
logo em seguida (mesmo mês) incorporando os 5 ajustes descritos acima. Versão vigente: **9
blocos** (capa + consequência + quem somos + plataforma + mercado + diferencial + próximos
passos + QR code — o bloco de vendas foi removido do fluxo original de 10), com a identidade
visual grafite/ciano/âmbar já validada (ver "Identidade visual — decisão final" acima):

- Tela "1. Fotos do local" e tela do sensor de inclinação/formulário, capturadas por
  screenshot real de `static/index.html` rodando localmente (mobile, 390×844) — fotos reais do
  MVP, não mockups fabricados.
- Página real de um laudo gerado pelo sistema (`Claude outputs/laudo-piso-08-final.pdf`),
  caso "NÃO CONFORME" de piso tátil, cobertura 6% — mostra o produto com todas as suas
  ressalvas, não uma versão maquiada.
- Bloco "Quem somos" simplificado para "Devs e um arquiteto", com os 4 processos de validação
  (APAE de Balneário Camboriú, formulários, entrevistas, landing page atual) como cards à
  direita — substitui a versão anterior, que citava nomes da equipe e um card de "consultoria
  técnica especializada".
- Bloco "Diferencial" reduzido de 4 para 3 itens (nunca inventa medida / nunca arrisca
  "conforme" na dúvida / evidência auditável na própria foto), com uma **ilustração vetorial
  original** (rampa + celular escaneando + callout do ângulo, no estilo de imagem técnica que
  o produto documenta) no lugar de uma foto de banco de imagens — download de fotos de bancos
  de imagem (Pexels, Wikimedia Commons) está bloqueado pela política de rede do ambiente onde
  este pitch foi montado; a Vitória escolheu explicitamente a ilustração autoral em vez de
  esperar por upload de foto própria ou deixar o bloco sem imagem.
- QR code (rodapé final) aponta para a landing page real, `https://vmota09.github.io/axis-page/`
  — não é mais um placeholder de e-mail; a pendência anterior está resolvida.

**Segunda rodada de revisão (mesmo mês) — modelo de negócio no bloco "Mercado":** pedido
explícito de deixar monetização, ticket médio e modelo de negócio claros no slide de mercado,
sem estender o pitch, usando como fonte o que já está publicado na landing page
(`vmota09.github.io/axis-page`). O card da direita do bloco "Mercado" (antes uma comparação
com os 3 planos da Sab.IA) virou um card **"Modelo de negócio"** com os 3 planos reais do
próprio AXIS, extraídos da landing page:

| Plano | Preço | O que inclui |
| --- | --- | --- |
| Piloto | R$ 0/mês (durante o piloto) | auditorias ilimitadas, laudo HTML/JSON, vagas limitadas em SC |
| Profissional | R$ 150/mês (estimado) — **ticket médio** | laudo em PDF com CAU/CREA, histórico, reauditoria comparativa |
| Escritório e Governo | Sob consulta | multiconta, API pública, pré-checagem antes do Habite-se |

O plano "Profissional" é destacado com borda âmbar no slide como o ticket médio de referência
(R$150/mês, mesmo número já usado no cálculo de TAM/SAM/SOM e no Plano de Negócio). Uma nota
de rodapé no próprio card mantém a validação externa em uma linha só: consultoria manual custa
R$150–R$400/hora técnica, ~4h por laudo simples (≈R$1.100), a mesma faixa que a Sab.IA já
cobra por assinatura (R$69,90–R$249,90/mês) — preservando o dado sem precisar das 3 caixas de
preço da Sab.IA que ocupavam esse espaço antes. Nenhum preço do AXIS foi validado com cliente
real; isso segue explícito no card. A tabela TAM/SAM/SOM à esquerda do slide não mudou. O
parágrafo de "plataforma"/monetização do pitch falado também foi ajustado para nomear as três
camadas e o ticket médio em uma frase, sem alongar o texto.

**Terceira rodada de revisão (mesmo mês) — capa, problemática, diferencial e título de
"próximos passos":** quatro pedidos pontuais de ajuste fino, cada um resolvido isoladamente.

1. **Capa mais atrativa.** A versão anterior era um símbolo + wordmark centralizados sobre
   fundo grafite liso — funcional, mas sem nenhuma textura ou hierarquia visual além do texto.
   Adicionado: um símbolo AXIS gigante (6,6in), rotacionado −10°, sangrando pelo canto
   inferior direito com 90% de transparência — textura de marca-d'água que dá profundidade sem
   virar decoração gratuita (não é uma barra de destaque nova, é o próprio símbolo da marca).
   O rodapé de "NBR 9050 · PITCH — PROGRAMA NASCER 2026", antes um texto solto com uma linha
   fininha embaixo, virou um badge/pill com contorno ciano — mais parecido com um selo do que
   com uma legenda esquecida. Tipografia do "AXIS" aumentada de 60pt para 68pt.

2. **Dados da problemática trocados.** Os 3 cards de estatística do slide "O problema" (84%
   moram em rua com calçada / 18,8% livre de obstáculos / 26% escolas acessíveis) foram
   apontados como pouco conectados ao recorte de deficiência que o AXIS resolve — eram dados
   de mobilidade urbana geral, não de pessoas com deficiência especificamente. Substituídos por:
   - **14,4 milhões** de brasileiros com deficiência — 7,3% da população (IBGE, Censo 2022,
     mesma fonte/número já usado no bloco de consequência — repetição proposital como
     reforço retórico, não erro).
   - **42,6%** dos prédios das próprias prefeituras não são acessíveis (IBGE, Pesquisa de
     Informações Básicas Municipais — MUNIC, 2012 — é o levantamento nacional mais recente
     encontrado sobre acessibilidade em prédios da administração municipal; nenhum dado mais
     novo desse recorte específico foi localizado). Substitui a demanda por um número de
     "fiscais de acessibilidade" (não existe uma série oficial com essa métrica) por uma prova
     ainda mais forte do mesmo argumento: nem o próprio poder público, que deveria fiscalizar,
     cumpre a norma nos seus prédios — e, segundo o arquiteto do IBAM citado na reportagem
     usada como fonte secundária, "não existe um órgão específico de controle e fiscalização
     da acessibilidade" no Brasil.
   - **26%** das escolas públicas com instalações acessíveis (QEdu/INEP) — mantido da versão
     anterior, já verificado.
   Fonte do slide atualizada para citar as três origens (IBGE Censo 2022, IBGE MUNIC, QEdu).

3. **Ilustração do slide "Diferencial" trocada por um dado duro.** A ilustração vetorial da
   rampa (ver "Ilustração vetorial original" acima) foi substituída por um card de estatística:
   **48,8%** — a acurácia do melhor modelo multimodal (InternVL2.5-26B, à frente de GPT-4o e
   o1) em tarefas de raciocínio espacial no benchmark **"Mind the Gap: Benchmarking Spatial
   Reasoning in Vision-Language Models"** (arXiv 2503.19707, 2025), apenas 16 pontos acima do
   chute aleatório (32,4%). O paper não isola uma métrica específica de "estimar distância/
   medida", mas cobre seis categorias de raciocínio espacial (rotação mental, dobra de papel,
   navegação, orientação, relações espaciais) — suficiente para sustentar o argumento central
   do slide ("não é um ChatGPT olhando a foto"): modelos de IA multimodal genéricos erram mais
   da metade das vezes em tarefas espaciais, e é exatamente por isso que o AXIS nunca deixa a
   IA medir. A ilustração vetorial original não foi descartada, só saiu deste slide — o arquivo
   `diferencial-illustration.png` continua em `/tmp/shots/` caso sirva em outro material.

4. **Título do slide "Próximos passos" trocado.** De "Um caminho que já tem espelho." para
   "O mercado já investe em auditoria por IA." — a versão anterior enquadrava a Sab.IA como
   espelho pessoal do AXIS; a nova frase generaliza para "o mercado", reforçando que
   investimento em auditoria por IA (não só o caso específico da Sab.IA) já é uma tese
   validada pelo próprio Programa Nascer. O conteúdo do slide (card "Espelho de sucesso" da
   Sab.IA e os 3 passos do investimento) não mudou, só o título.

**Quarta rodada de revisão (mesmo mês) — fusão problema+consequência, e ajustes em "quem
somos":** dois pedidos estruturais, o deck caiu de 9 para **8 blocos**.

1. **O slide "A consequência" foi removido, e seu layout (não seu conteúdo inteiro) migrou
   para o slide "O problema".** Pedido explícito: "tire esse slide de consequência", usando o
   layout de lá (fundo escuro, estatística grande à esquerda, linha divisória vertical, duas
   estatísticas empilhadas à direita) para reconstruir a problemática, com o **79%** (Instituto
   Locomotiva/Uber — já chegaram atrasadas ou perderam compromissos por falta de
   acessibilidade) entrando como o **último dado** do slide. O novo slide único "O problema" (2
   de 8) ficou:
   - Estatística grande (esquerda): **14,4 milhões** de brasileiros vivem com deficiência —
     7,3% da população (IBGE, Censo 2022).
   - Duas estatísticas empilhadas (direita): **42,6%** dos prédios das próprias prefeituras não
     são acessíveis (IBGE, MUNIC 2012) e, por último, **79%** já chegaram atrasadas ou
     perderam compromissos por falta de acessibilidade (Instituto Locomotiva/Uber, 2023,
     n=800).
   O **26%** de escolas públicas acessíveis (QEdu) e o **66%** que apontam rua/trânsito como
   pior lugar (Locomotiva) saíram do deck nesta fusão — só cabiam 3 estatísticas no layout
   herdado (1 grande + 2 à direita), e o pedido priorizou entrar com o 79% no lugar deles. Se
   fizerem falta depois, ambos continuam verificados e documentados nas rodadas anteriores
   deste arquivo. A headline do slide ("No papel, o prédio está acessível. Na prática, não
   está.") não mudou. Fundo do slide passou de claro para escuro (herdado do layout da
   consequência) — o deck agora abre com **dois slides escuros seguidos** (capa + problema),
   o que quebra a alternância clara/escura que os slides anteriores mantinham à risca, mas foi
   a consequência direta e aceita de reaproveitar o layout pedido.

2. **Slide "Quem somos" (agora 3 de 8): parágrafo trocado por lista de integrantes, landing
   page trocada por parceria com engenheira civil.** O parágrafo pequeno abaixo do título
   ("Time enxuto construindo o produto, com um arquiteto e urbanista atuante no mercado
   validando cada parâmetro normativo...") foi removido e substituído por uma lista simples com
   marcador quadrado ciano:
   - Dev
   - Dev
   - Arquiteto e urbanista

   Sem nomes — mantendo a mesma decisão da rodada anterior de não citar nomes da equipe,
   só papéis. O card de validação "Landing page atual" (4º card da direita) foi removido e
   substituído por **"Parceria com engenheira civil"**: "Parceria com uma engenheira civil e
   sua empresa, revisando critérios técnicos e validando o laudo com olhar de mercado." —
   perguntei à Vitória se ela quería citar nome da engenheira/empresa e ela optou
   explicitamente por manter genérico, sem nome. Os outros 3 cards de validação (APAE de
   Balneário Camboriú, Formulários, Entrevistas) não mudaram. O link da landing page
   (`vmota09.github.io/axis-page`) **continua** no slide final de QR code — o pedido de tirar a
   landing page era só sobre o card de validação em "quem somos", não sobre o CTA final.

**Renumeração:** com a fusão do slide 3 (consequência) dentro do slide 2 (problema),
`TOTAL_SLIDES` caiu de 9 para 8 e todos os `pageNum()` dos slides seguintes foram
decrementados em 1 (quem somos 4→3, plataforma 5→4, mercado 6→5, diferencial 7→6, próximos
passos 8→7, QR code 9→8).

**Quinta rodada de revisão (mesmo mês) — título de "quem somos", papel das devs, e
alinhamento no slide "Plataforma":**

1. **Slide "Quem somos" (3 de 8): o eyebrow pequeno em cima saiu, e o título grande agora diz
   "Quem somos" mesmo** — antes o eyebrow mono pequeno dizia "QUEM SOMOS" e o título grande
   (30pt) dizia "Devs e um arquiteto."; ficavam redundantes/competindo pela mesma função.
   Agora só existe o título grande, com o texto "Quem somos", subindo de y=1.0 para y=0.75
   para preencher o espaço que o eyebrow deixou.
2. **"Dev" virou "Desenvolvedora de Software" nos dois itens da lista de integrantes** — a
   lista passou a ser: Desenvolvedora de Software / Desenvolvedora de Software / Arquiteto e
   urbanista.
3. **Slide "Plataforma" (4 de 8): as 3 imagens (2 celulares + 1 documento do laudo) não
   alinhavam.** Bug de geometria na função `docCard()`: ela desenhava o card do laudo com
   altura `targetH - 0.26` (0,26in mais baixo que os celulares, que usam `targetH` cheio via
   `phoneMock()`) e posicionava a legenda **dentro** dessa altura reduzida (`y + outerH -
   0.20`), enquanto `phoneMock()` desenha a legenda **abaixo** do card (`y + outerH + 0.10`).
   Resultado visual: o card do laudo ficava mais baixo e sua legenda num nível diferente das
   legendas dos celulares. Corrigido para `docCard()` seguir a mesma convenção de
   `phoneMock()` — card com altura `targetH` cheia, legenda sempre em `y + outerH + 0.10` — o
   que alinha os três elementos (topo, base e legenda) na mesma linha. A imagem do laudo fica
   levemente maior dentro do card (menos recorte de margem interna), mas a proporção
   (aspect ratio) da imagem não muda.

**Sexta rodada de revisão (mesmo mês) — capa virou split-screen com a ilustração hero dos
3 celulares.** A Vitória anexou uma imagem pronta (ilustração escura, três celulares
sobrepostos mostrando o fluxo real de 3 fotos do app — "FACHADA INTEIRA" / "DETALHE DO SOLO" /
"PORTA E ENTRADA", com marcadores ciano de viewfinder e pontos âmbar de piso tátil, já dentro
da paleta da marca) e pediu para colocá-la na capa junto com os elementos que já existiam lá.
Salva em `/tmp/shots/capa-hero-phones.png` (constante `HERO` no `build.js`). A capa deixou de
ser um layout centralizado único e virou **split-screen**: metade esquerda com o bloco de
identidade (símbolo, wordmark "AXIS", tagline, badge NBR 9050), agora alinhado à esquerda em
vez de centralizado; metade direita com a ilustração hero em tamanho grande, ocupando do
x=6,85in até a borda da página, altura proporcional à sua razão de aspecto (imagem
1346×1314px). O símbolo gigante em marca-d'água (90% transparente) da rodada 3 foi removido —
a ilustração hero já cumpre esse papel de dar densidade visual à capa, e as duas coisas juntas
ficariam poluídas. Fica uma linha de transição visível entre o fundo grafite puro da metade
esquerda e o fundo escuro (levemente azulado, com grid técnico) da própria imagem hero na
direita — não tentei mascarar essa borda por edição de imagem, já que o pedido foi só
posicionar a imagem ao lado dos elementos existentes, não integrá-la via tratamento de imagem.

## Roteiro falado do pitch (set/2026)

Pedido: "como ficaria a minha fala roteirizada para apresentar esse pitch". Escrevi o texto
falado, bloco a bloco, batendo exatamente com o conteúdo dos 8 slides vigentes nesse momento
(pós sexta rodada de revisão) — 398 palavras, ~2min40 a 3min num ritmo de 140–150
palavras/minuto. Entreguei em dois lugares:

1. **Arquivo separado** `roteiro-pitch-axis.md` — o roteiro completo, bloco a bloco, com
   tempo estimado por bloco e observações de entrega (onde pausar, onde apontar para a tela).
2. **Notas do apresentador dentro do próprio `.pptx`** (`s.addNotes(...)` em cada bloco do
   `build.js`) — o mesmo texto, para aparecer no modo apresentador do PowerPoint/Keynote sem
   precisar abrir um arquivo à parte.

**Decisões de conteúdo do roteiro:**
- Sem nomes de integrantes da equipe (mesma decisão já tomada para os slides): só os papéis
  — "duas desenvolvedoras de software e um arquiteto e urbanista" — e "parceria com engenheira
  civil" genérica.
- Os dados que saíram do slide "O problema" na quarta rodada de revisão (66% que apontam rua/
  trânsito como pior lugar, e 26% de escolas acessíveis) **não entraram no roteiro**, já que o
  roteiro segue o que está nos slides — mas ficam anotados no roteiro como resposta de reserva
  caso a banca pergunte por eles.
- Abertura e fechamento em primeira pessoa do singular ("Sou a Vitória" / "Obrigada"); o resto
  do texto em primeira pessoa do plural ("somos", "nosso"), consistente com o tom do resto do
  pitch.

## Sétima rodada de revisão (mesmo mês) — ligação entre "O problema" e "Quem somos"

Pedido: "faça uma ligação melhor do slide ali de problemática com a equipe". O corte entre o
fim do bloco de dados (fechando em "79%... cerca de 13 milhões de pessoas") e a abertura do
slide de equipe ("Quem somos: duas desenvolvedoras...") era seco — saía do dado direto para a
lista de integrantes, sem transição. Adicionei a mesma frase-ponte em dois lugares:

1. **Slide 3 (Quem somos), visualmente**: nova linha em itálico, cor `C.muted`, entre o título
   "Quem somos" e a lista de integrantes — "Foi para resolver isso que existimos." (x=MARGIN,
   y=1,68, fontSize 14). A lista de integrantes desceu de `ly=2,1` para `ly=2,2` para abrir
   espaço para essa linha, sem encostar no bloco "COMO VALIDAMOS" nem nos badges da direita
   (conferido visualmente após rebuild — sem sobreposição).
2. **Notas do apresentador do slide 2 (`s.addNotes`)**: a mesma frase foi acrescentada ao final
   do texto falado do bloco "O problema", como última linha antes de passar para o slide de
   equipe — "Foi para resolver isso que existimos." fecha o bloco 2 e serve de gancho falado
   para o bloco 3.
3. **`roteiro-pitch-axis.md`**: mesma frase acrescentada ao final do bloco "## 2 — O problema",
   com a observação de entrega atualizada para registrar que essa última frase já é a ponte
   para o slide seguinte. Contagem de palavras do cabeçalho do arquivo atualizada de 398 para
   404 palavras (mesma faixa de tempo, ~2min40 a 3min).

Não foi necessário mexer no slide 2 visualmente (os dados e o layout continuam os mesmos) —
só as notas de apresentador mudaram ali.

## Oitava rodada de revisão (mesmo mês) — plataforma com base normativa, e mercado com TAM/SAM/SOM falado

**1. Slide "A plataforma" — tirada a captura de tela do sensor, entrou uma demonstração real da
norma.** Pedido: "no slide do mvp tire a img 2 e coloque no canto direito uma demonstração da
norma em que é baseado". O segundo mockup de celular ("2 — Sensor mede a rampa",
`tela-02-identificacao.png`) saiu do slide. No lugar, o laudo (`docCard`) subiu para a posição 2,
e o canto direito — que já sobrava como espaço vazio no layout anterior (a fileira de 3 mockups
nunca preenchia a largura toda do slide) — ganhou um card novo, função `normCard()` em
`build.js`: título "NBR 9050:2020 — § 6.4 Rampas", e a tabela real da norma que relaciona
desnível a vencer com inclinação máxima admitida (1,50 m → i ≤ 5%; 1,00 m → i ≤ 6,25%; 0,80 m →
i ≤ 8,33%), confirmada por busca antes de usar (fonte: artigo técnico da Sienge sobre cálculo de
rampa conforme NBR 9050:2020 — a mesma tabela aparece consistentemente em outras fontes de
engenharia/arquitetura pesquisadas). Fecha com a frase "Cada limite auditado vem direto do texto
da norma — nunca estimado pela IA", reforçando a doutrina de que a IA nunca produz medida (regra
nº4 do projeto). Título do slide ("Três fotos. Um laudo técnico.") não mudou — continua verdade
sobre o produto real, mesmo com só 2 mockups visíveis agora. Notas do slide 4 (apresentador e
`roteiro-pitch-axis.md`) ganharam um adendo — "por exemplo, a tabela de inclinação máxima de
rampas" — e a observação de entrega física foi corrigida (apontava para "os 3 celulares na
tela", que não existem mais; agora aponta para o celular e para o novo card da norma).

**2. Ligação problema→equipe: reconfirmada, já existia no texto visível.** Pedido: "no texto
mesmo, quero que exista essa ligação entre o problema e a equipe de alguma forma" — já
implementado na sétima rodada (linha em itálico "Foi para resolver isso que existimos." no
próprio slide 3, não só nas notas faladas). Conferido de novo nesta rodada: a frase segue visível
entre o título "Quem somos" e a lista de integrantes, sem sobreposição com o resto do slide.

**3. Roteiro do bloco "Mercado" passou a citar TAM, SAM e SOM, sem esticar o tempo do bloco.**
Pedido: "quero que caiba a fala do tam, do sam, e do som no mesmo tempo de fala". O slide visual
já trazia a tabela TAM/SAM/SOM desde a segunda rodada; só o texto falado não citava essas siglas
por nome. Reescrevi o parágrafo do meio do bloco 5 — trocando "Mirando os 612 mil profissionais
do CAU e do CREA no Brasil" por "Mirando um TAM de 612 mil profissionais no Brasil, SAM de 21,5
mil em Santa Catarina, e SOM de 50 clientes no ano 1" — e cortei palavras redundantes nas outras
duas frases do bloco ("em três camadas", "entre", "técnica" antes de "— cerca de", "a nossa" →
"nossa") para compensar. Resultado: bloco 5 foi de ~63 para 70 palavras (~26s para ~29s no mesmo
ritmo de fala) — não ficou idêntico, mas a diferença é de ~3 segundos, não os ~10s que a versão
não cortada teria custado. Aplicado nos dois lugares de sempre: notas do apresentador (`s.addNotes`
do slide 5) e `roteiro-pitch-axis.md`. Contagem total do roteiro atualizada de 404 para 422
palavras (~2min50 a 3min no total) — cabeçalho do arquivo passou a sugerir dois cortes possíveis
(a frase de TAM/SAM/SOM e o exemplo da tabela de rampas) como os primeiros candidatos se o tempo
apertar na apresentação real.

## Nona rodada de revisão (mesmo mês) — dado de fiscalização trocado, laudo "pronto para assinar", tabela de custo hoje

**1. Slide "O problema" — 79%/13 milhões trocado por "1 fiscal para 7 mil moradores".** Pedido:
"quero que ao invés desse dado de 79% na problemática, seja o dado 1:7 mil moradores por fiscal
(TCU, 2015) mostrando que tem muita demanda pra pouco auditor." Busquei a fonte antes de trocar
— **não encontrei nenhum levantamento do TCU de 2015 com esse número.** O que encontrei foi uma
reportagem do jornal *O Tempo* (2024) sobre Belo Horizonte, com dado da própria Prefeitura de BH
e do sindicato dos servidores (Sindibel): a capital tem 325 fiscais de controle urbanístico e
ambiental ativos — 1 para cada 7 mil moradores —, quando o cargo, criado em 2011, previa 600
(quase o dobro). Perguntei à Vitória como proceder (opções: usar o dado de BH com a fonte
correta / ela indicar a fonte TCU 2015 que eu não achei / eu continuar buscando um dado nacional)
— ela escolheu **usar o dado de BH com a fonte correta**. Trocado no slide: stat card âmbar
"79%" (que citava atraso/perda de compromissos, Instituto Locomotiva/Uber) virou "1 : 7 mil" —
"fiscal de controle urbanístico e ambiental por morador em Belo Horizonte — menos da metade do
quadro previsto". Fonte do rodapé do slide atualizada (saiu Instituto Locomotiva/Uber — que não
tinha mais nenhum dado citado no slide —, entrou Prefeitura de Belo Horizonte/Sindibel via O
Tempo, 2024). Notas do apresentador (slide 2) e `roteiro-pitch-axis.md` (bloco 2) reescritos com
o mesmo dado, e uma nota nova em "Notas gerais" do roteiro deixando explícito que é um dado
municipal (BH), não uma média nacional do TCU, para a Vitória responder com precisão se a banca
perguntar sobre o escopo.

**2. Slide "A plataforma" — laudo pronto para assinar.** Pedido: adicionar que o laudo sai
pronto para assinar e que isso facilita a vida de quem assina/dos escritórios. Adicionada uma
linha em itálico logo abaixo do título — "Sai pronto para assinar — menos trabalho para quem
assina, mais agilidade para o escritório." (y=1,68, entre o título em y=1,0-1,7 e a fileira de
cards em y=2,05 — coube no vão de 0,35in que já existia ali). Mesma frase acrescentada ao final
das notas do apresentador do slide 4 e ao final do bloco 4 do `roteiro-pitch-axis.md`.

**3. Slide "Mercado" — tabela pequena de quanto custa um laudo manual hoje.** Pedido: "de um
jeito para que no slide que apresente preços, tenha uma tabela pequena mostrando quanto custa
cada laudo prático hoje." Esse dado já existia como uma frase de rodapé solta no card "Modelo de
negócio" ("consultoria manual custa R$150–R$400/hora técnica, ~4h por laudo simples ≈ R$1.100");
virou uma tabela de fato — label mono "QUANTO CUSTA HOJE, NO MANUAL" e duas linhas: "Hora técnica
(consultoria manual) — R$150–R$400" e "Laudo simples (~4h de trabalho) — ≈R$1.100" —, com a
ressalva de comparação com a Sab.IA e o aviso de preço não validado preservados como legenda
abaixo da tabela, em fonte menor. O card do "Modelo de negócio" cresceu de 4,35in para 4,75in de
altura para caber a tabela nova sem espremer os 3 planos já existentes; conferido visualmente
que nada estourou o card (a legenda final termina dentro da borda, sem sobra nem corte).

Todas as três mudanças revalidadas (`validate.py` passou, `markitdown` sem placeholder) e
conferidas visualmente via render das páginas 2, 4 e 5 — sem sobreposição em nenhuma.

## Décima rodada de revisão (mesmo mês) — novo título e fecho para "A plataforma"

Pedido: acrescentar, no final da fala do bloco "A plataforma", algo como "o que antes era
medido no olho, vai ser medido com tecnologia", e trocar o título do slide por essa mesma ideia.

**Título do slide 4 trocado.** Saiu "Três fotos. Um laudo técnico." Entrou "O que antes era
medido no olho,\nagora é medido com tecnologia." — quebrado em duas linhas explícitas (mesmo
padrão já usado no título do slide 2), porque em uma linha só a frase (63 caracteres) não caberia
no fontSize 28 sem estourar a largura do slide. Isso empurrou o resto do layout do slide para
baixo: a legenda "Sai pronto para assinar..." desceu de y=1,68 para y=2,35, e a fileira de
mockups (celular, laudo, card da norma) desceu de rowY=2,05 para rowY=2,75 — com isso, rowH teve
que encolher de 4,35in para 3,65in para manter o fundo da fileira no mesmo lugar de sempre
(y≈6,4, deixando espaço para as legendas e o rodapé). Conferido visualmente: os 3 elementos
ficaram um pouco menores, mas proporcionais e sem cortar nada — inclusive o card "BASE
NORMATIVA", que já estava com pouca folga sobrando, ainda coube a tabela de inclinação de rampas
inteira dentro da nova altura menor.

**Fala do bloco 4 ganhou um fecho novo.** Última frase do bloco, tanto nas notas do apresentador
do slide 4 quanto no `roteiro-pitch-axis.md`: "O que antes era medido no olho, vai ser medido com
tecnologia." — mesma ideia do título, dita em voz alta como fechamento do bloco (repetição
proposital visual+falada, mesmo recurso retórico já usado em outras partes do pitch). Anotei no
roteiro que essa frase não deve entrar na lista de cortes de emergência, já que ela ecoa o título
do próprio slide.

Contagem total do roteiro atualizada de 449 para 461 palavras (~3min05 a 3min20 a 140–150
palavras/minuto) — já passou o alvo de 3 minutos do Nascer; o cabeçalho do arquivo já recomenda
ensaiar com cronômetro e lista os cortes de emergência em ordem de prioridade.

Revalidado (`validate.py` passou, `markitdown` sem placeholder) e conferido visualmente via
render da página 4 — título em duas linhas limpo, sem sobreposição com a legenda ou a fileira
abaixo.

## Décima primeira rodada de revisão (mesmo mês) — reordenação pós-apresentação, plataforma concreta, inovação, tração honesta

Pedido: análise do feedback da apresentação real (a primeira vez que o pitch foi apresentado de
fato, bateu certo os 3 minutos). Resumo do feedback recebido: apresentação boa e dentro do
tempo, mas a plateia ficou em dúvida sobre o que a plataforma de fato faz mesmo com o slide do
MVP presente, e ficou se perguntando qual era a real diferença do AXIS para qualquer outra IA
até chegar no slide de Diferencial (que matava a dúvida, mas só ali). Sugestão não-obrigatória
recebida: tirar a Sab.IA e usar esse tempo para explicar mais a solução. Requisito adicional:
falar sobre vendas de forma convincente, mesmo sem vendas reais ainda — deixando claro que
estamos em processo. Depois, a Vitória acrescentou mais um dado para a análise: um dos critérios
de avaliação da banca é **inovação**.

Antes de implementar, apresentei um plano e pedi confirmação de 4 pontos em aberto — respostas
recebidas via pergunta direta:
1. Um texto de proposta comercial de um cliente diferente (K&M Protótipos) veio colado junto
   com o feedback, por engano — confirmado que deveria ser ignorado por completo, não usado nem
   como referência de estilo.
2. Dado real de vendas/tração disponível: só a landing page ativa, captando interesse — nenhum
   número de vendas, contrato ou piloto pago existe ainda.
3. Preferência para resolver a confusão "AXIS vs. outra IA": mover o slide Diferencial para
   logo depois de Plataforma, em vez de só adiantar uma linha teaser em Problema/Plataforma.
4. Sab.IA: encolher o card, não remover — mantém a referência ao "mesmo Programa Nascer, já
   validado pela banca", só ocupando menos espaço visual e menos tempo de fala.

**1. Reordenação: Diferencial passou da posição 6 para a posição 5 (logo após Plataforma);
Mercado foi para a posição 6.** Conteúdo de ambos os slides não mudou na reordenação em si — só
o argumento `pageNum(s, N, dark)` de cada um trocou (Diferencial: 6→5; Mercado: 5→6). Motivo
direto do feedback: a plateia ficava com a dúvida "isso não é só um ChatGPT olhando a foto?" já
no meio do pitch, entre Plataforma e Mercado, e só via a resposta (o slide Diferencial) dois
slides depois. Aproximar os dois mata a dúvida assim que ela nasce.

**2. Slide "A plataforma" — fala do apresentador reescrita para ser um passo a passo concreto.**
A fala antiga (herdada da oitava rodada) mencionava a tabela de inclinação de rampas como um
exemplo solto, mas ainda descrevia o funcionamento da plataforma de forma abstrata — o que bateu
exatamente com o feedback de que, mesmo com o slide do MVP, ficou vago o que a plataforma faz de
fato. Reescrevi como um exemplo caminhado, sempre com a rampa como fio condutor: "você tira a
foto, o sensor do celular mede a inclinação direto, sem estimar, e compara com o limite que a
NBR 9050 permite. Fora do limite, o laudo sai reprovado, com o que precisa ser corrigido." O
título do slide e o restante do layout visual não mudaram (título de duas linhas "O que antes
era medido no olho, agora é medido com tecnologia.", já da décima rodada). Só a nota do
apresentador (`s.addNotes` do slide 4) e o bloco 4 do `roteiro-pitch-axis.md` mudaram.

**3. Slide "Diferencial" — eyebrow e subtítulo novos, cobrindo o critério de inovação.** Eyebrow
trocado de "Diferencial" para "Diferencial · Inovação" (a função `eyebrow()` teve sua largura de
caixa aumentada de `w: 6` para `w: 8` para caber o texto mais longo — mudança que afeta a caixa
de eyebrow de todos os slides, mas como o texto de eyebrow é sempre curto e alinhado à esquerda,
não muda nada visualmente nos outros slides; conferido visualmente em todas as 8 páginas depois
do rebuild). Abaixo do título, entrou uma nova linha em itálico: "A inovação aqui não é usar
mais IA — é saber exatamente onde ela não pode decidir." — decidi não inventar uma tecnologia
nova para "provar" inovação; em vez disso, nomeei a inovação real que o produto já tinha: a
arquitetura que separa reconhecimento (IA) de medição (sensor/cálculo determinístico), ao
contrário do que a maioria dos concorrentes de IA generativa faz (deixar o modelo "decidir"
tudo, inclusive medidas). Mesma frase acrescentada ao final da nota do apresentador do slide 5 e
ao final do bloco 5 do `roteiro-pitch-axis.md`. Conferido visualmente: a nova linha de subtítulo
não encosta nas três linhas de ícone (`iconRow`) abaixo.

**4. Slide "Próximos passos" — card da Sab.IA encolhido, e entrou "Tração até aqui".** O card
"Espelho de sucesso" antes tinha estatísticas grandes em destaque (2º lugar estadual em
fontSize 20, R$150 mil em fontSize 30). Ele foi reduzido a uma introdução compacta em parágrafo
(mesma informação, sem os números em destaque isolados) para abrir espaço, dentro do mesmo card
escuro, para uma seção nova: "TRAÇÃO ATÉ AQUI", citando o único fato real disponível — a landing
page ativa, captando interesse de arquitetos, engenheiros e prefeituras — sem inventar nenhum
número de vendas, contrato ou piloto que não existe. A frase fecha admitindo honestamente que o
próximo passo é converter esse interesse no primeiro piloto pago, em vez de fingir tração que
não há. Isso responde diretamente ao requisito "vendas: não há vendas atualmente, porém tem que
ser convincente no processo de falar que estamos em processo." O card manteve a mesma altura
total (`mh = 4,35in`); conferido visualmente que a nova seção cabe sem sobreposição ou corte,
com a URL da landing page (`vmota09.github.io/axis-page`) ainda visível no rodapé do card. Nota
do apresentador do slide 7 e bloco 7 do `roteiro-pitch-axis.md` reescritos com o mesmo argumento.

**5. Bug encontrado e corrigido durante a QA visual desta rodada: cards de validação do slide
"Quem somos" (`badgeCard()`) com título e descrição sobrepostos.** Não fazia parte do pedido
desta rodada — foi um problema de espaçamento vertical na função `badgeCard()` (a caixa de texto
da descrição tinha só `h - 1.0` de altura, o que para a altura de card então usada (`bh = 1,02in`)
dava uma caixa de ~0,02in — praticamente zero —, fazendo o texto da descrição renderizar
sobreposto ao título acima. Corrigido aumentando a altura de cada card de `bh = 1,02in` para
`bh = 1,42in` e o espaçamento entre eles de `bgap = 0,14in` para `0,12in` (mantendo os 4 cards
dentro do limite vertical do slide, com folga antes do rodapé/numeração de página), e ajustando
os deslocamentos internos da função (`title` em `y+0,48` com `h=0,3`; `sub` em `y+0,80` com
`h = h − 0,92`) para dar espaço real de 2 linhas ao título e à descrição. Conferido visualmente
após a correção: os 4 cards (APAE de Balneário Camboriú, Formulários, Entrevistas, Parceria com
engenheira civil) renderizam sem sobreposição.

**6. Ajuste de tempo de fala.** A fala do bloco 4 (Plataforma) cresceu ao ficar mais concreta, e
o bloco 5 (Diferencial) ganhou a linha de inovação — juntos, isso teria acrescentado quase 50
palavras ao total. Para não estourar o alvo de 3 minutos do Nascer (que a apresentação real já
bateu certinho), cortei frases redundantes dos dois blocos (por exemplo "por exemplo", "não é
uma nota solta", "pouco acima do chute aleatório", "menos trabalho manual para quem assina, mais
agilidade para o escritório" — que já está dita visualmente na legenda do slide) até o total
voltar para perto do valor anterior. Contagem final: 467 palavras (era 461 antes desta rodada) —
6 a mais, dentro da mesma margem de erro do cronômetro, mantendo a mesma faixa de ~3min05 a
3min20 a 140–150 palavras/minuto.

**Recuperação de sessão nesta rodada:** o container foi reiniciado no meio da conversa (todos os
arquivos de trabalho temporários foram perdidos). Recuperei os 10 assets de imagem extraindo-os
diretamente do arquivo `.pptx` re-enviado pela Vitória para a análise do feedback (que
coincidentemente já continha tudo o que era preciso), e reconstruí o `build.js` inteiro a partir
do histórico desta conversa antes de aplicar as mudanças desta rodada — por isso a QA visual
desta rodada foi mais rigorosa que o normal (conferidas todas as 8 páginas, não só as que
mudaram), e por isso o bug do item 5 foi encontrado (regressão da reconstrução, não do pedido
original).

Revalidado (`validate.py` passou, `markitdown` sem placeholder nem texto solto) e conferido
visualmente via render de todas as 8 páginas — reordenação, plataforma, diferencial, mercado e
próximos passos todos sem sobreposição.

## Décima segunda rodada de revisão (mesmo mês) — 3 pedidos visuais pontuais: título de validação, captura real na plataforma, ícone de norma

Pedido direto (sem passar por análise de feedback desta vez — pedidos visuais específicos):
1. No slide "Quem somos", dividir a coluna de validações com um título "Validação".
2. No slide "A plataforma", trocar a primeira imagem por uma simulação de foto sendo tirada
   pela câmera do celular — em formato de celular, mostrando só a captura em si.
3. No mesmo slide, no card que compara com a norma, incluir uma representação de documento/
   símbolo que remeta à ABNT.

**1. Slide "Quem somos" — título "VALIDAÇÃO" acima dos 4 cards.** Adicionado label mono, bold,
cor ciano, com uma linha divisória fina abaixo (`E7E8E6`), no mesmo estilo dos eyebrows do resto
do deck ("O PROBLEMA", "A PLATAFORMA" etc.) — cria a separação visual pedida entre a coluna de
texto (à esquerda) e a coluna de validações (à direita). Isso empurrou os cards para baixo, então
a altura de cada card (`bh`) foi recalculada de 1,42in para 1,31in e o espaçamento entre eles
(`bgap`) ajustado para manter os 4 cards dentro do limite vertical do slide, com folga antes da
numeração de página — conferido visualmente que os títulos e descrições dos 4 cards continuam
sem sobreposição (o mesmo tipo de bug corrigido na rodada anterior).

**2. Slide "A plataforma" — primeira imagem trocada por uma simulação real de captura.** A
imagem antiga (`tela-01-fotos.png`) era a tela de instruções do app ("Fotos do local", lista do
que fotografar) — não mostrava a câmera em uso de fato. Em vez de desenhar uma tela nova do
zero, recortei o visor de câmera que já existe na imagem do herói do slide 1 (`capa-hero-phones.
png`) — especificamente o celular central, que mostra o viewfinder ao vivo fotografando a
fachada: badge "1/3 FACHADA INTEIRA", marcadores de enquadramento, a calçada com piso tátil
destacada, texto de orientação ("Enquadre da calçada até o topo da porta, sem cortar a rampa") e
botão de obturador. Recortada só a área de "tela" (sem a moldura física do celular, que o
`phoneMock()` já desenha por conta própria), salva como `tela-00-captura.png`, e passou a ser a
imagem usada na constante `PHONE_1` — ficando a primeira posição da fileira, como pedido.
Reaproveitar a mesma cena do slide 1 também reforça a identidade visual entre os dois slides (a
mesma "prova visual" de como o app funciona, vista duas vezes). Legenda do card não mudou ("1 —
CAPTURA GUIADA"), continua descrevendo certo a imagem nova.

**3. Card "Baseado na norma" — ícone de documento normativo.** Como o logo oficial da ABNT é uma
marca registrada de terceiros, não reproduzi o logo real — criei um ícone genérico que remete a
um documento técnico/norma: uma "folha" branca com duas linhas de texto, um pequeno acento ciano
no canto (lendo como um selo/carimbo) e a palavra "NBR" impressa como um bloco de título do
próprio documento — função nova `normDocBadge()`, chamada no canto superior direito do card,
ao lado do label "BASEADO NA NORMA" (que teve sua largura reduzida em 0,5in para não colidir com
o ícone). Uma primeira versão usava uma forma de "canto dobrado" (triângulo rotacionado) para
simular a dobra de uma folha de papel, mas renderizou como uma seta grande e chamativa em vez de
um dobra sutil — trocada por um quadradinho ciano no canto, que lê como selo/carimbo sem parecer
um ícone de navegação. Conferido visualmente com zoom no ícone antes e depois da correção.

Revalidado (`validate.py` passou, `markitdown` sem placeholder) e conferido visualmente via
render de todas as 8 páginas — as três mudanças (slides 3 e 4) sem sobreposição, e as páginas não
tocadas nesta rodada seguem idênticas às da rodada anterior.

## Correção do Checkpoint-2 acadêmico (Extensão Universitária II) — set/2026

Pedido: revisar o documento "EX2_CheckPoint-2" (Google Docs, Checkpoint 2 da disciplina de
Extensão Universitária II, 2026.2) e corrigir diretamente nele toda ideia que já não corresponde
ao sistema real, seguindo o padrão de seções já existente no documento, adicionando tópicos que
expliquem a arquitetura de hoje e uma tabela com as tecnologias em uso.

**Bloqueio de acesso e resolução:** o navegador embutido não estava autenticado na conta Google
da Vitória, então a primeira tentativa de abrir o documento mostrou "Pedir acesso de edição" /
"Fazer login" — sem permissão de escrita. Perguntei como proceder; a Vitória escolheu **abrir o
compartilhamento do documento por link com edição liberada**. Após a mudança, o documento abriu
com a barra de edição completa, confirmada por um teste de digitação antes de iniciar as
correções em massa.

**Correções feitas via Localizar e substituir** (frase por frase, sempre conferindo "1 de 1"
antes de substituir, para não alterar texto errado por coincidência de trecho):

- **Resumo:** trecho que descrevia "modelo YOLO... e treinamento de algoritmos de Deep Learning
  para extração de índices de conformidade" virou a descrição real — VLM restrito a
  presença/categoria + motor de regras determinístico que confronta a medição (sensor ou cálculo
  fechado) com a NBR 9050.
- **Introdução:** segunda menção a "modelo YOLO (You Only Look Once)" trocada por "modelo de
  Visão Computacional (VLM)".
- **Objetivos Específicos:** o item de "Implementação de Modelos de Deep Learning... arquitetura
  YOLO" virou "Integração de Visão Computacional via API" (VLM de terceiro, substituível por
  RF-DETR no futuro); o item de "Algoritmos de Medição... geometria projetiva" virou a descrição
  real (sensor inercial para inclinação + colorimetria para LRV, fotogrametria adiada).
- **Metodologia:** parágrafo inteiro sobre "Supabase (PostgreSQL)", "API própria de Visão
  Computacional desenvolvida pela equipe", "framework de Frontend Mobile multiplataforma" e
  "dashboards de Business Intelligence com Accessibility Health Score" foi reescrito frase por
  frase para refletir SQLite/Postgres-opcional, API de terceiro (Gemini) substituível, HTML/JS
  puro sem build step, e BI/Health Score como ideia de roadmap ainda não implementada. O passo 3
  do fluxo de 4 etapas ("Integração de modelos de Visão Computacional (YOLO)... geometria
  projetiva") também foi corrigido.
- **Tabela 1 (Requisitos):** RF02 ("Detecção via YOLO") virou "Detecção via VLM"; RF05
  (autenticação "via Supabase") passou a descrever o login mínimo real; RNF01 (SLA de "menos de 2
  segundos" do YOLO) virou descrição de retry em falha transitória; RNF03 (escalabilidade via
  "PostgreSQL/Supabase" e "microsserviços da IA") virou SQLite/Postgres opcional em serviço único;
  RNF04 (portabilidade "multiplataforma" nativa) virou HTML/JS via navegador.
- **Diagrama de Casos de Uso:** "processa o modelo YOLO" virou "processa o modelo de Visão
  Computacional (VLM) e a lógica de engenharia do motor de regras"; menção a "Accessibility Health
  Score" ganhou a ressalva de que é roadmap, não implementado.
- **Protótipo visual:** "bounding boxes geradas pelo modelo YOLO" virou "sinais identificados pelo
  modelo de Visão Computacional" (o sistema não desenha bounding box, só responde presença e
  categoria).
- **Dataset e desenvolvimento do aprendizado de máquina:** o parágrafo final, que descrevia
  treinamento de rede neural YOLO no Google Colab com algoritmos de geometria projetiva, foi
  reescrito para contar a história real: início com YOLO, revisão por causa da licença AGPL-3.0
  (incompatível com produto comercial fechado), adoção do VLM via API como solução atual, RF-DETR
  (Apache 2.0) como detector próprio futuro, e a substituição da geometria projetiva por sensor
  inercial (inclinação) e colorimetria determinística (LRV). As duas menções a "YOLO" que restam
  no documento são intencionais — fazem parte dessa explicação histórica de por que o projeto
  saiu do YOLO, não erros a corrigir.

**Conteúdo novo adicionado** (seguindo o padrão de subseções em negrito já usado no documento,
inserido entre "Dataset e desenvolvimento do aprendizado de máquina" e "Planejamento e
cronograma"):

- **Seção "Arquitetura atual do sistema (atualização set/2026)"**: explica as três camadas
  desacopladas (visão em `app/vision.py`, motor de regras em `app/rules.py`, laudo em
  `app/report.py`) e a Doutrina da Imagem (três origens legítimas de número: sensor, colorimetria,
  fotogrametria futura; nunca um modelo de linguagem opinando sobre medida).
- **Tabela 2 — Stack Tecnológico Atual**: preenche o gap de numeração que já existia no documento
  entre "Tabela 1" e "Tabela 3" (nunca houve uma "Tabela 2" no original). Onze linhas cobrindo
  backend, banco de dados, frontend, visão computacional, detector futuro, PDF, medição de
  inclinação, medição de contraste, anonimização, autenticação e deploy — sempre com a coluna "o
  que foi evitado e por quê", no mesmo espírito da tabela de stack já mantida no repositório
  (`AXIS - Stack Tecnologico.xlsx`).
- **Nota de status na Tabela 3 (cronograma)**: parágrafo logo após "Fonte: Autoral" da Tabela 3
  deixando explícito que o cronograma original (Agosto–Dezembro, "protótipo funcional" em
  outubro, "testes do software" em novembro) é registro histórico do planejamento inicial da
  disciplina, não o status atual — hoje o sistema já tem 307 testes automatizados, laudo em
  PDF/JSON, anonimização, login mínimo, responsabilidade técnica e fila offline implementados.

**O que foi preservado sem alteração**, por continuar válido: os 43 registros da pesquisa com
público geral, a validação institucional do Núcleo de Acessibilidade do IFC, a pesquisa de campo
na APAE de Balneário Camboriú (citações da coordenadora incluídas), a validação do protótipo
visual, RF04 (laudo PDF/JSON) e RNF02 (confiabilidade/RNF02 — na verdade reforçado pela regra nº1
deste documento), e RNF05 (anonimização, hoje implementada de fato). A referência bibliográfica a
REDMON et al. (paper original do YOLO) foi mantida — é citação histórica legítima do que
fundamentou a pesquisa inicial, não uma afirmação de uso atual.

**Verificação final:** documento relido por inteiro via ferramenta de leitura do Google Drive
após todas as edições, conferindo frase a frase que cada correção landou no texto certo e que a
formatação (negrito só no rótulo de cada item de lista, não na frase inteira) ficou consistente
com o padrão do restante do documento. Dois itens da lista de Objetivos Específicos tinham saído
com a frase inteira em negrito (efeito colateral do Localizar e substituir herdando a formatação
do trecho localizado) — corrigido manualmente selecionando o texto após os dois-pontos e
removendo o negrito.

**Pendência explícita, não decidida nesta sessão:** registrar no CLAUDE.md e sincronizar com o
Notion (a) a evidência de campo da vistoria de Araguaína/TO e o depoimento da fiscal "Malu" sobre
o que se confere numa vistoria municipal, e (b) a resposta única da planilha de
`mauroreiscivil@gmail.com` (tempo por laudo "entre 1 e 5 dias" e disposição a pagar "até
R$100/mês" — ambos em tensão com premissas já registradas neste documento). Nenhuma confirmação
foi dada para gravar essas duas entradas antes desta sessão terminar; ficam como próximo passo.

## Décima terceira rodada de revisão (set/2026) — checklist de banca (FAPESC/SC/SEBRAE), slide novo de Concorrência, deck de 8 para 9 páginas

**Origem do pedido.** Vitória trouxe um checklist de pitch usado por bancas do tipo FAPESC/
Secretaria de Ciência e Tecnologia de SC/SEBRAE e pediu uma análise de lacunas: o deck (então com
8 slides) precisava conter tudo daquela lista, "não necessariamente nessa ordem ou em slides
diferentes". A análise confirmou que quase tudo já estava coberto — inclusive a citação da
Sab.IA, que ela queria muito garantir que estivesse presente e segura, e que já estava, desde a
décima primeira rodada. Faltavam quatro pontos: (1) concorrência, (2) impacto financeiro do
problema em R$, (3) uma leitura honesta de "clientes" (hoje são parceiros de validação em campo,
não clientes pagantes), e (4) uma meta explícita de crescimento além do ano 1. Uma prévia de um
slide avulso de Concorrência foi montada primeiro em PDF separado para aprovação visual antes de
mexer no deck real; aprovada a direção, veio o pedido de refazer o deck inteiro encaixando os
quatro pontos.

**1. Slide "O problema" — grade 2×2 e novo dado de impacto financeiro.** O layout de estatísticas
(que era 1 card grande + 2 empilhados) virou uma grade simétrica 2×2 pra caber um quarto dado sem
apertar os já existentes (14,4 milhões, 42,6%, 1:7 mil). O novo card: **R$ 22 bi/ano** — poder de
consumo de pessoas com deficiência no Brasil, com a leitura "cada prédio inacessível fecha essa
porta". Fonte: estudo da Accenture (2018), encontrado e cross-verificado em duas fontes de
imprensa independentes com o mesmo texto (Estado de Minas, 2022, e Mundo RH) — só entrou no slide
depois dessa checagem cruzada. Durante a pesquisa apareceu um número tentador, mas errado para o
caso: as multas da Lei de Cotas (R$2.284,05 a R$22.840,21 por vaga de PCD não preenchida, Lei
8.213/1991). Foi descartado deliberadamente — trata de cota de contratação, não de acessibilidade
predial, que é o problema real do AXIS, e misturar os dois teria sido uma associação enganosa.
A fala ganhou a linha "É analgésico, não vitamina", reforçando que o problema tem custo real, não
é um nice-to-have.

**2. Slide "Quem somos" — honestidade sobre parceiros vs. clientes.** Adicionada, no espaço vazio
abaixo do bloco "Como validamos", a frase "Hoje são parceiros de validação em campo — ainda não
temos clientes pagantes." Mudança só visual — a fala já era honesta sobre isso desde a rodada
anterior.

**3. Slide novo — "Concorrência & Posicionamento" (posição 6, entre Diferencial e Mercado).**
Pesquisa de mercado (WebSearch/WebFetch) não encontrou nenhuma startup brasileira fazendo
auditoria de acessibilidade física por IA. Descartados como concorrentes reais: ferramentas de
acessibilidade digital/web (WCAG/ADA scanners tipo Allyable, EqualWeb — problema diferente, é
acessibilidade de site, não de prédio) e um projeto acadêmico não-comercial dos EUA
(ADA-Compliance-Scanner-iOS, trabalho final de disciplina, sem tração nem financiamento).
Encontrado um concorrente direto real: **Vision Access AI** (Katowice, Polônia —
visionaccess.ai), com a mesma proposta central — foto/vídeo vira medida por IA de rampas e outras
características de acessibilidade, gerando relatório de conformidade e mapa público — financiada
por programas poloneses (PARP, Top 10 Incredibles Program, 2º lugar no Startup Mine), ~300 locais
mapeados, mas focada no mercado polonês, sem qualquer ligação com NBR 9050 ou Habite-se no
Brasil. Posicionamento escolhido: honesto sobre a existência do concorrente, mas virando isso a
favor — "não somos os únicos com a ideia, somos os primeiros pra NBR 9050, no Brasil". O slide
tem três cards (Substituto = consultoria manual, Alternativa = IA genérica tipo ChatGPT,
Concorrência direta = Vision Access AI) reaproveitando dados já verificados em slides anteriores
(preço da consultoria manual do card "Modelo de negócio" do slide Mercado; os 48,8% de acurácia
em raciocínio espacial do estudo "Mind the Gap" 2025, já citado no slide Diferencial) — nenhuma
fonte nova nesses dois cards, só a da Vision Access AI. Uma primeira versão do card de
concorrência direta usava "1 achado" como estatística de destaque, o que soava ambíguo (parecia
"1 concorrente encontrado", não "zero no Brasil") — corrigido para "Zero" com o complemento
"concorrentes atuando no Brasil pra NBR 9050 — o mais próximo fica na Polônia".

**4. Slide "Mercado" — rótulo B2B2G e meta de crescimento.** O card "Modelo de negócio" ganhou o
sufixo "· B2B E B2B2G", deixando explícito que o modelo cobre tanto profissional/escritório
quanto contrato institucional/governo. Um bloco "Crescimento" foi inserido no espaço livre
abaixo do funil TAM/SAM/SOM: meta de ano 2 é dobrar a base em SC (~100 profissionais, ~R$180
mil/ano) e abrir o primeiro estado vizinho. As duas adições ficaram só no visual — a fala deste
slide não mudou, para não pesar mais no tempo total.

**5. Renumeração.** `TOTAL_SLIDES` foi de 8 para 9, com o slide de Concorrência entrando na
posição 6 e todos os `pageNum()` das páginas seguintes renumerados (Mercado 6→7, Próximos passos
7→8, QR 8→9). Conferido visualmente que a numeração ("01/09" a "09/09") está correta em todas as
páginas.

**Tempo de fala — corte deliberado.** A primeira versão de todas as mudanças somava 550 palavras
nas notas de fala (≈3min49 a 144 palavras/min) — quase 35 segundos acima da rodada anterior (467
palavras, ≈3min05–3min20). A maior parte do aumento vinha do slide novo de Concorrência (55
palavras na primeira versão) e do reforço do Problema (de 90 para 118 palavras). Foram feitos
dois cortes, no mesmo espírito da nona/décima primeira rodadas (cortar frase redundante, manter o
dado): a fala da Concorrência caiu de 55 para 35 palavras, deixando só a ideia central e confiando
no conteúdo visual dos cards para o resto; a fala do Problema caiu de 118 para 84 palavras,
cortando repetições ("isso não é um nice-to-have: é analgésico" → "é analgésico"; "e tem um custo
real nisso" → "isso custa"; a repetição do "1:7 mil" via "quadro previsto seria o dobro" foi
removida por já estar implícita na proporção). Resultado final: **496 palavras, ≈3min18–3min27**
— cerca de 15 a 20 segundos acima do teto histórico de ~3min20, mas o mínimo possível sem cortar
conteúdo que o checklist da banca pedia explicitamente. Os outros seis blocos de fala (Capa, Quem
somos, Plataforma, Diferencial, Mercado, Próximos passos, QR) ficaram idênticos à rodada
anterior — as adições de conteúdo nesses slides (B2B2G, Crescimento, parceiros vs. clientes)
foram deliberadamente mantidas só no visual, sem entrar na fala.

**QA.** `node build.js` sem erro, `validate.py` com "All validations PASSED!", conversão para PDF
e render de todas as 9 páginas em JPG, inspeção visual página a página (sem sobreposição, sem
artefato de render, numeração sequencial correta) e `markitdown` sobre o `.pptx` final sem
placeholder, typo ou referência solta (por exemplo, nenhuma menção remanescente a "8 slides", e o
rótulo "MODELO DE NEGÓCIO · B2B E B2B2G" aparece correto e sozinho, sem duplicata do rótulo
antigo). `roteiro-pitch-axis.md` reescrito por inteiro para bater com a nova estrutura de 9
slides, incluindo a contagem de palavras final e a nota do corte de tempo de fala.

## Décima quarta rodada de revisão (set/2026) — fotos reais da equipe, funil de mercado, prints reais do app, inclinômetro e piso tátil

**Pedido.** A partir do deck de 9 slides da rodada anterior, a Vitória pediu quatro mudanças
visuais concretas, com fotos e prints reais em anexo: (1) fotos da equipe no slide "Quem somos",
com impacto; (2) o funil de TAM/SAM/SOM em formato de funil de verdade, não uma lista de cards;
(3) trocar os prints simulados do app por capturas reais (tela "Fotos do local" e tela do laudo),
em formato de celular, e incluir uma representação visual do inclinômetro e da leitura do piso
tátil no mesmo slide da plataforma, removendo o bloco "Baseado na norma" para abrir espaço; e (4)
garantir que a fala tocasse em cinco pontos de valor que ainda não estavam explícitos: resolver na
prática os problemas do slide 2 (barateia pra prefeitura, facilita a vida do profissional que
audita muitos locais), o sistema ficar mais inteligente com o uso, expansão futura para
engenharia, o laudo seguir o código de obras de cada cidade (além da NBR nacional), e o plano de
ação priorizado com melhorias pequenas e urgentes.

**Composição do time — confirmada antes de mexer no slide.** O slide "Quem somos" citava, desde
rodadas bem anteriores, "duas desenvolvedoras de software e um arquiteto e urbanista" (3 pessoas).
As fotos enviadas nesta rodada eram só de 2 pessoas (Vitória e Marcos). Em vez de presumir,
perguntei diretamente antes de redesenhar: confirmado que a equipe é só os 2 fundadores. O texto e
a fala do slide foram corrigidos para não citar uma terceira pessoa que não existe — o tipo de
correção que este documento trata como prioridade (nunca deixar uma imprecisão factual entrar no
pitch, mesmo uma pequena, mesmo vinda de rodadas antigas).

**1. Slide "Quem somos" — redesenhado com fotos.** Os bullets de cargo sem foto viraram 2 cards
lado a lado (função nova `teamCard()`): foto circular (`rounding: true`), nome, cargo com um
marcador ciano, e credenciais. Vitória Maria — Desenvolvedora de Software — premiada em hackathons
internacionais, mais de 5 anos na área. Marcos Vitalis — Arquiteto e Urbanista — formado pela
Univali (nome oficial da universidade corrigido a partir do material de referência enviado, que
tinha "Univalli"), renderização/interiores/fachada. O bloco "Como validamos" e a nota "parceiros
de validação, não clientes pagantes" (da décima terceira rodada) foram mantidos, só reposicionados
abaixo dos cards — nenhum conteúdo de validação foi perdido, e a coluna de 4 badges de validação à
direita (APAE, formulários, entrevistas, engenheira civil) não mudou.

**2. Slide "Mercado" — funil de verdade.** Os 3 cards retangulares de TAM/SAM/SOM (mesma largura)
viraram 3 barras centralizadas de largura decrescente (5,6in → 4,55in → 3,5in), empilhadas com
quase nenhum espaço entre si — lê visualmente como um funil, ao contrário da lista de antes. O
nível SOM (meta do ano 1, a métrica mais próxima de virar realidade) ganhou destaque com borda
âmbar. Nenhum número mudou, só o formato do contêiner. O bloco "Crescimento" (da rodada anterior)
ganhou a menção à expansão para engenharia, tanto no texto visual quanto na fala.

**3. Slide "A plataforma" — reconstruído com material real.** Os dois mockups de celular trocaram
as imagens simuladas (`tela-00-captura.png`) por prints reais do app enviados pela Vitória: a tela
"Fotos do local" (captura guiada) e a tela do laudo em PDF completo — ambos dentro da mesma
moldura de celular já usada no resto do deck (`phoneMock()`), como pedido ("como se estivesse
mostrando em um celular"). O bloco "Baseado na norma" (tabela de inclinação da NBR 9050, com o
badge que evitava reproduzir o logo da ABNT) foi removido por completo, como pedido. No espaço
aberto entrou um card "Como medimos", com dois exemplos lado a lado: um desenho técnico do
inclinômetro (função nova `drawInclinometer()` — perfil de rampa em triângulo retângulo, linha de
referência tracejada, ponto de sensor em âmbar e leitura "i ≤ 8,33%"; é uma ilustração do conceito,
não uma foto real, deixado explícito no design) e o crop real enviado pela Vitória mostrando os
círculos de amostragem de contraste no piso tátil (exibido via função nova `imageCard()`, que
ajusta a imagem ao espaço disponível sem distorcer). A informação que estava no bloco removido —
que os limites vêm direto da norma, nunca estimados pela IA — continua coberta pelo resto do slide
e pela fala.

**4. Cinco pontos de valor novos — onde entraram.** Os quatro primeiros foram para a fala do slide
"A plataforma" (mais próximo de explicar o que o produto faz): a NBR 9050 + código de obras de
cada cidade; o plano de ação priorizado com as melhorias mais urgentes primeiro; o custo menor pra
prefeitura e o ganho de tempo pro profissional que audita muitos locais de uma vez; e o sistema
ficando mais inteligente com o uso. O quinto (expansão para engenharia) foi para o slide
"Mercado", tanto no bloco visual "Crescimento" quanto na fala, por ser um ponto de crescimento de
mercado, não de capacidade de produto.

**Tempo de fala.** A versão inicial com todos os pontos novos chegou a 541 palavras (≈3min45 a
144 palavras/min) — quase 45 segundos acima da décima terceira rodada (496 palavras). Cortado nos
dois blocos que cresceram mais: a fala da Plataforma caiu de 94 para 76 palavras (cortando
repetições como "pronto para assinar" duplicado e "de uma vez" redundante) e a do Mercado caiu de
84 para 79. Resultado final: **518 palavras, ≈3min27–3min36** — 10 a 20 segundos acima do teto da
rodada anterior, mas o mínimo possível sem deixar de cobrir os cinco pontos que a Vitória pediu
explicitamente para garantir que a fala tocasse. Os outros cinco blocos de fala (Capa, Diferencial,
Concorrência, Próximos passos, QR) ficaram idênticos à rodada anterior.

**QA.** `node build.js` sem erro, `validate.py` com "All validations PASSED!", conversão para PDF
e render de todas as 9 páginas em JPG, inspeção visual página a página — os 3 slides redesenhados
(Quem somos, Plataforma, Mercado) sem sobreposição, com o funil/cards/inclinômetro lendo como
pretendido, e as 6 páginas não tocadas nesta rodada seguem idênticas. `markitdown` sobre o `.pptx`
final sem placeholder, typo ou referência solta. `roteiro-pitch-axis.md` reescrito por inteiro para
bater com a fala ajustada, incluindo a contagem de palavras final e o detalhe dos cortes.
