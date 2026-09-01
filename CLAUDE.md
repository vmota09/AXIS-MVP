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
pytest                                    # 131 testes devem passar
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
endpoints de `main.py`. 131 testes passam (contagem em ago/2026, após a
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
