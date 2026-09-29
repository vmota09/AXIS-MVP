"""
Contraste de LRV medido na própria foto (VIS01 / NBR 16537).

O QUE ESTE MÓDULO DESTRAVA
--------------------------
`app/lrv.py` sabia calcular LRV desde o começo do projeto e não era chamado
por ninguém — e não existia campo de contraste no formulário. O VIS01 era
inalcançável na prática: saía "não avaliado" em toda auditoria. Este módulo é
o elo que faltava: o auditor toca no piso tátil e no piso adjacente da foto, e
o servidor devolve a diferença de LRV.

POR QUE ISTO NÃO QUEBRA A REGRA Nº4
-----------------------------------
Não há modelo nenhum: é colorimetria determinística sobre os pixels (sRGB →
luminância relativa por ITU-R BT.709), a origem que a "Doutrina da imagem" do
CLAUDE.md já reconhece como legítima. Mesma foto e mesmos pontos ⇒ mesmo
número, sempre.

Quem escolhe O QUE medir continua sendo humano. O sistema não adivinha onde
está cada piso — adivinhar seria inventar medição (regra nº3).

POR QUE EXISTEM TRAVAS DE QUALIDADE, E NÃO SÓ O CÁLCULO
-------------------------------------------------------
Este módulo lê a cor *registrada na foto*, não a da superfície. Foto de
calçada ao meio-dia estoura o branco do concreto; sombra de poste dentro da
amostra derruba a leitura; janela em cima da junta entre dois pisos mede os
dois ao mesmo tempo. Qualquer um desses casos produz um número plausível e
errado — e, se ele passar de 30 pontos, o laudo atesta contraste que não
existe. É o falso "conforme" da regra nº5, na sua forma mais fácil de
acontecer.

Por isso `medir()` audita a própria amostra e devolve `confiavel`. Amostra
reprovada não vira medição: o critério continua "não avaliado", que é o que a
regra nº3 manda fazer com dado que não se tem.
"""

from pathlib import Path

import numpy as np

from . import lrv, nbr9050

# Lado da janela de amostragem, como fração do menor lado da imagem. Uma
# janela, e não um pixel: pixel único pega ruído do sensor, e um respingo de
# reflexo viraria "medição". A mediana de `lrv.py` faz o resto do trabalho.
#
# O valor precisa ser MAIOR QUE O PASSO DA TEXTURA. Piso tátil de alerta é
# feito de calotas: topo iluminado, base sombreada. Uma janela menor que o
# espaçamento entre calotas cai inteira num topo ou inteira numa fresta, e a
# mesma faixa passa a dar leituras diferentes conforme onde o auditor toca —
# medido em simulação, variava 10 pontos de LRV ao longo da mesma faixa, o
# suficiente para atravessar o limite da norma nos dois sentidos. Em 0,08 a
# variação cai à metade sem estourar a trava de dispersão.
#
# Ajustado contra foto SIMULADA. Confirmar contra foto real na bancada de
# calibração — este número e o teto de dispersão são acoplados.
JANELA_REL = 0.08

# --- Travas de qualidade da amostra ---------------------------------------
# NENHUM número aqui é limite normativo — são controle de qualidade da
# medição, e é por isso que moram neste arquivo e não em `nbr9050.py`.

# Dispersão interna máxima tolerada numa amostra, como fração do contraste que
# a norma exige (a exigência é consultada, nunca reescrita — regra nº1). Uma
# janela cuja variação interna chega à metade do contraste inteiro que se quer
# provar não está medindo uma superfície: está pegando duas, ou uma sombra.
FRACAO_DISPERSAO_MAX = 0.5

# Pixel queimado no branco ou esmagado no preto perdeu a luminância: o sensor
# saturou e o LRV daquele ponto não significa mais nada. Acima desta fração de
# pixels perdidos a amostra não vale.
#
# A conta olha TODOS os canais juntos, não cada um: amarelo de piso tátil tem
# o vermelho em 255 por natureza da cor, e reprovar por causa disso mataria o
# caso mais comum de campo. O que denuncia estouro é o pixel inteiro no alto
# (branco) ou inteiro embaixo (preto).
FRACAO_SATURADA_MAX = 0.20
NIVEL_SATURADO_ALTO = 250
NIVEL_SATURADO_BAIXO = 5

# LRV abaixo do qual a amostra é tratada como sombra, não como superfície.
#
# POR QUE ISTO EXISTE: foto medida é luminância, e luminância é refletância
# VEZES iluminação. Sombra dura sobre uma das duas amostras — e só uma — infla
# a diferença e produz falso "conforme". Em simulação, uma sombra sobre o piso
# adjacente levou um piso de 27,6 pontos (não conforme) a medir 52,8 e passar
# como conforme, sem disparar nenhuma outra trava.
#
# Superfície de rota acessível abaixo de 10 pontos de LRV é rara; amostra
# assim numa foto é quase sempre sombra ou subexposição. Piso legitimamente
# muito escuro será recusado junto — e recusar é o lado seguro (regra nº5).
#
# LIMITE DESTA TRAVA, a ser dito em voz alta: ela pega sombra dura. Sombra
# suave desloca o número sem chegar perto de 10, e passa. Resolver isso de
# verdade exige referência fotométrica na cena (cartão cinza de refletância
# conhecida) — mesmo problema de escala que a fotogrametria tem, na versão
# fotométrica. Ver a análise de ago/2026 no CLAUDE.md.
LRV_MINIMO_CONFIAVEL = 10.0

# Abaixo de quanta dispersão uma amostra escura é aceita como SUPERFÍCIE, e
# não como sombra.
#
# POR QUE ESTA EXCEÇÃO EXISTE: medida contra as fotos reais do IFC (rodada 01,
# set/2026). Piso tátil grafite em ambiente interno mede LRV 8,8 e 9,6 — abaixo
# do piso de 10 — e era recusado como "sombra" nos dois casos mais fáceis do
# conjunto, onde o contraste real era de 38 e 48 pontos, os dois conformes com
# folga. A trava estava falhando justamente onde o produto tem que acertar.
#
# O discriminador já estava calculado e não era usado: sombra dura sobre uma
# junta ou borda produz dispersão ALTA (27,9 e 17,0 nas fotos externas da mesma
# rodada); superfície escura uniforme produz dispersão quase nula (0,7 e 1,1).
# Um terço do teto de dispersão separa os dois casos com margem larga.
#
# O QUE ESTA EXCEÇÃO NÃO RESOLVE: sombra UNIFORME sobre superfície clara
# também é escura e uniforme. Pixel nenhum separa "piso preto" de "piso claro
# na sombra" — isso exigiria referência fotométrica na cena (cartão cinza de
# refletância conhecida), o mesmo problema da escala, na versão fotométrica.
#
# Como o sistema NÃO pode decidir isso sozinho, ele não decide: a amostra
# escura e uniforme produz medida, mas a medida fica PENDENTE DE CONFIRMAÇÃO
# e não entra no índice até alguém que esteve no local responder se as duas
# superfícies estavam sob a mesma luz. Uma pergunta, dois casos destravados, e
# nenhuma suposição virando laudo.
FRACAO_DISPERSAO_SUPERFICIE_UNICA = 1 / 3

TATIL = "piso_tatil"
ADJACENTE = "piso_adjacente"
ROTULO_AMOSTRA = {TATIL: "piso tátil", ADJACENTE: "piso adjacente"}


def dispersao_maxima() -> float:
    """Teto de dispersão em pontos de LRV, derivado da exigência da norma.

    Consulta `nbr9050`, não reescreve o valor: se a norma mudar, esta trava
    acompanha sozinha.
    """
    return nbr9050.CONTRASTE_LRV.minimo * FRACAO_DISPERSAO_MAX


def dispersao_de_superficie_unica() -> float:
    """Dispersão abaixo da qual a janela pegou uma superfície só."""
    return round(dispersao_maxima() * FRACAO_DISPERSAO_SUPERFICIE_UNICA, 1)


def _caixa(ponto, largura: int, altura: int) -> tuple[int, int, int, int]:
    """Converte um ponto normalizado (0–1) na caixa de amostragem em pixels.

    Coordenada normalizada porque o navegador reduz a foto antes de enviar: um
    ponto em pixels de tela não corresponderia ao arquivo que chega ao disco.
    """
    x, y = float(ponto[0]), float(ponto[1])
    if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
        raise ValueError(f"ponto fora da imagem: {ponto}")

    lado = max(2, int(min(largura, altura) * JANELA_REL))
    meio = lado // 2
    cx, cy = int(x * largura), int(y * altura)
    # Recorta nos limites: amostra pedida na borda não pode virar caixa vazia.
    esq = max(0, min(cx - meio, largura - lado))
    topo = max(0, min(cy - meio, altura - lado))
    return (esq, topo, esq + lado, topo + lado)


def _lrv_por_pixel(recorte: np.ndarray) -> np.ndarray:
    """LRV de cada pixel do recorte. Mesma fórmula de `lrv.py`, vetorizada.

    Serve só para medir a DISPERSÃO da amostra. O número que vai para o laudo
    continua vindo de `lrv.lrv_de_regiao`, para não haver duas implementações
    disputando qual é a oficial.
    """
    canais = recorte / 255.0
    linear = np.where(canais <= 0.04045, canais / 12.92,
                      ((canais + 0.055) / 1.055) ** 2.4)
    return (0.2126 * linear[..., 0] + 0.7152 * linear[..., 1]
            + 0.0722 * linear[..., 2]) * 100


def _amostrar(imagem, caixa: tuple) -> dict:
    """LRV da janela mais os dois indicadores de que ela é confiável."""
    recorte = np.asarray(imagem.crop(caixa), dtype=float)
    por_pixel = _lrv_por_pixel(recorte)

    saturados = np.logical_or(recorte.min(axis=-1) >= NIVEL_SATURADO_ALTO,
                              recorte.max(axis=-1) <= NIVEL_SATURADO_BAIXO)
    # Intervalo interquartil, não desvio padrão: resiste a um punhado de
    # pixels aberrantes (um brilho, uma folha) sem reprovar a amostra inteira.
    p25, p75 = np.percentile(por_pixel, [25, 75])

    return {
        "lrv": lrv.lrv_de_regiao(imagem, caixa),
        "dispersao": round(float(p75 - p25), 1),
        "fracao_saturada": round(float(saturados.mean()), 3),
    }


def _alertas(nome: str, amostra: dict) -> tuple[list[str], list[str]]:
    """O que há de errado com esta amostra, em linguagem de quem fotografou.

    Devolve (bloqueios, ressalvas). **Bloqueio anula a medição** — o critério
    volta a "não avaliado". **Ressalva acompanha a medição** até o laudo: é
    dúvida que o auditor precisa resolver olhando o local, não motivo para
    jogar fora um número que provavelmente está certo.
    """
    rotulo = ROTULO_AMOSTRA.get(nome, nome)
    bloqueios, ressalvas = [], []

    if amostra["fracao_saturada"] > FRACAO_SATURADA_MAX:
        bloqueios.append(
            f"amostra do {rotulo} está estourada ou no preto em "
            f"{amostra['fracao_saturada']:.0%} dos pixels — refaça a foto sem "
            "sol direto nem sombra dura sobre o piso")

    if amostra["dispersao"] > dispersao_maxima():
        bloqueios.append(
            f"amostra do {rotulo} varia {amostra['dispersao']:g} pontos dentro "
            f"da própria janela (teto: {dispersao_maxima():g}) — provavelmente "
            "pegou junta, sombra ou dois materiais; toque no meio de uma "
            "superfície só")

    if amostra["lrv"] < LRV_MINIMO_CONFIAVEL:
        # Escura E irregular: é borda de sombra. Recusa, como sempre foi.
        if amostra["dispersao"] > dispersao_de_superficie_unica():
            bloqueios.append(
                f"amostra do {rotulo} está escura demais (LRV "
                f"{amostra['lrv']:g}) e irregular — é sombra caindo sobre o "
                "piso, não a cor dele. Refaça com as duas superfícies sob a "
                "mesma luz")
        # Escura e UNIFORME: pode ser piso escuro (provável) ou sombra
        # uniforme (possível). O sistema não escolhe — pergunta.
        else:
            ressalvas.append(
                f"amostra do {rotulo} é escura (LRV {amostra['lrv']:g}) e "
                f"uniforme (varia só {amostra['dispersao']:g} pontos): tem "
                "cara de superfície escura, não de sombra. Confirme que as "
                "duas superfícies estavam sob a mesma luz para esta medida "
                "valer como critério")
    return bloqueios, ressalvas


def _sobrepostas(a: tuple, b: tuple) -> bool:
    """As duas janelas se tocam? Aí não são duas superfícies, é uma só."""
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def medir(foto: "str | Path | bytes", ponto_tatil, ponto_adjacente) -> dict:
    """Diferença de LRV entre as duas amostras indicadas na foto.

    `foto` aceita caminho OU os bytes da imagem. Os bytes existem por um
    motivo de correção, não de conveniência: a medição tem que acontecer sobre
    a foto ORIGINAL, e o original nunca chega ao disco (RNF05/LGPD). Ver a
    nota em `app/main.py`, em `_processar_fotos`.

    `ponto_tatil` e `ponto_adjacente` são pares (x, y) normalizados de 0 a 1,
    com origem no canto superior esquerdo — o que o navegador entrega ao
    dividir a coordenada do toque pelo tamanho exibido da imagem.

    Devolve o dicionário da medida com `confiavel` e `alertas`. **Medida com
    `confiavel=False` não deve alimentar o critério**: quem decide isso é
    `app/main.py`, e a decisão é deixar em "não avaliado".

    Levanta exceção só em entrada inválida (ponto fora da imagem, arquivo
    ilegível) — problema de qualidade da foto não é exceção, é resultado.
    """
    import io

    from PIL import Image, ImageOps

    fonte = io.BytesIO(foto) if isinstance(foto, (bytes, bytearray)) else foto
    with Image.open(fonte) as arquivo:
        # Endireita pela EXIF antes de qualquer coisa: o navegador exibe a foto
        # já girada, então o toque do auditor está nas coordenadas da imagem em
        # pé. Amostrar o buffer deitado mediria o lugar errado, em silêncio.
        imagem = ImageOps.exif_transpose(arquivo).convert("RGB")

    largura, altura = imagem.size
    caixa_t = _caixa(ponto_tatil, largura, altura)
    caixa_a = _caixa(ponto_adjacente, largura, altura)

    amostras = {TATIL: _amostrar(imagem, caixa_t),
                ADJACENTE: _amostrar(imagem, caixa_a)}

    alertas, ressalvas = [], []
    if _sobrepostas(caixa_t, caixa_a):
        alertas.append("os dois toques caíram quase no mesmo ponto — toque no "
                       "piso tátil e depois no piso ao lado dele")
    for nome, amostra in amostras.items():
        bloqueios_da_amostra, ressalvas_da_amostra = _alertas(nome, amostra)
        alertas.extend(bloqueios_da_amostra)
        ressalvas.extend(ressalvas_da_amostra)

    valor = round(abs(amostras[TATIL]["lrv"] - amostras[ADJACENTE]["lrv"]), 1)
    # A dispersão das amostras é o piso da incerteza desta leitura: se cada
    # superfície já varia tanto, a diferença entre elas não é mais fina que
    # isso. Não é margem calibrada contra instrumento — essa ainda não existe.
    incerteza = round(max(amostras[TATIL]["dispersao"],
                          amostras[ADJACENTE]["dispersao"]), 1)

    return {
        "parametro": "VIS01",
        "valor": valor,
        "unidade": "pontos de LRV",
        "componentes": {n: a["lrv"] for n, a in amostras.items()},
        "dispersao": {n: a["dispersao"] for n, a in amostras.items()},
        "incerteza_minima": incerteza,
        "no_limiar": abs(valor - nbr9050.CONTRASTE_LRV.minimo) <= incerteza,
        "confiavel": not alertas,
        "alertas": alertas,
        "ressalvas": ressalvas,
        # Medida boa, mas que depende de um fato que só quem esteve no local
        # conhece. Enquanto não confirmada, NÃO alimenta o índice — ver
        # `app/main.py`. Sem isto, sombra uniforme viraria contraste inflado.
        "exige_confirmacao_de_luz": bool(ressalvas),
        "origem": ("colorimetria determinística sobre a foto "
                   "(sRGB → luminância ITU-R BT.709), amostras indicadas "
                   "pelo auditor"),
        "ressalva": ("lê a cor registrada na foto, não a da superfície: "
                     "balanço de branco, sombra e compressão deslocam o "
                     "valor. A margem contra instrumento calibrado ainda não "
                     "foi aferida."),
    }


def das_medicoes(medicoes: dict, fontes: list) -> dict | None:
    """Extrai o pedido de LRV do payload e mede. `None` se não houver pedido.

    `fontes` é a lista de fotos na ordem em que foram enviadas — caminhos ou
    bytes. Preferir bytes do original; ver `medir`.

    Formato esperado em `medicoes["lrv_amostras"]`:
        {"foto": 1, "tatil": [0.42, 0.61], "adjacente": [0.70, 0.55]}

    Qualquer coisa fora disso devolve `None` em vez de estourar: um payload
    torto do navegador não pode derrubar a auditoria inteira (regra nº3 —
    campo ausente vira "não avaliado", nunca valor inventado).
    """
    pedido = medicoes.get("lrv_amostras")
    if not isinstance(pedido, dict):
        return None

    try:
        indice = int(pedido.get("foto", 0))
        # Índice negativo é aceito por lista em Python e daria a volta: `-1`
        # mediria a ÚLTIMA foto enquanto o laudo diria que mediu a primeira.
        # Atribuição errada em silêncio é pior que recusa — regra nº3.
        if indice < 0:
            return None
        return medir(fontes[indice], pedido["tatil"], pedido["adjacente"])
    except (KeyError, IndexError, TypeError, ValueError, OSError):
        return None
