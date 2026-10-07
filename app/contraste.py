"""Contraste de LRV medido na foto (VIS01), por colorimetria determinística.

Amostra que não passa nas travas não alimenta o critério: foto ao sol
infla o contraste e geraria falso "conforme" (regra nº5).
"""

from pathlib import Path

import numpy as np

from . import lrv, nbr9050

JANELA_REL = 0.08                # maior que o passo das calotas; validado em foto real


FRACAO_DISPERSAO_MAX = 0.5       # acoplado à janela: maior que isso recusa amostra boa

FRACAO_SATURADA_MAX = 0.20
NIVEL_SATURADO_ALTO = 250
NIVEL_SATURADO_BAIXO = 5

LRV_MINIMO_CONFIAVEL = 10.0      # abaixo disso pode ser sombra, não material

FRACAO_DISPERSAO_SUPERFICIE_UNICA = 1 / 3

TATIL = "piso_tatil"
ADJACENTE = "piso_adjacente"
ROTULO_AMOSTRA = {TATIL: "piso tátil", ADJACENTE: "piso adjacente"}


def dispersao_maxima() -> float:
    """Teto de dispersão em pontos de LRV, derivado da exigência da norma."""
    return nbr9050.CONTRASTE_LRV.minimo * FRACAO_DISPERSAO_MAX


def dispersao_de_superficie_unica() -> float:
    """Dispersão abaixo da qual a janela pegou uma superfície só."""
    return round(dispersao_maxima() * FRACAO_DISPERSAO_SUPERFICIE_UNICA, 1)


def _caixa(ponto, largura: int, altura: int) -> tuple[int, int, int, int]:
    """Converte um ponto normalizado (0–1) na caixa de amostragem em pixels."""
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
    """LRV de cada pixel do recorte."""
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
    p25, p75 = np.percentile(por_pixel, [25, 75])

    return {
        "lrv": lrv.lrv_de_regiao(imagem, caixa),
        "dispersao": round(float(p75 - p25), 1),
        "fracao_saturada": round(float(saturados.mean()), 3),
    }


def _alertas(nome: str, amostra: dict) -> tuple[list[str], list[str]]:
    """O que há de errado com esta amostra, em linguagem de quem fotografou."""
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
    """Diferença de LRV entre as duas amostras indicadas na foto."""
    import io

    from PIL import Image, ImageOps

    fonte = io.BytesIO(foto) if isinstance(foto, (bytes, bytearray)) else foto
    with Image.open(fonte) as arquivo:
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
    """Extrai o pedido de LRV do payload e mede."""
    pedido = medicoes.get("lrv_amostras")
    if not isinstance(pedido, dict):
        return None

    try:
        indice = int(pedido.get("foto", 0))
        if indice < 0:
            return None
        return medir(fontes[indice], pedido["tatil"], pedido["adjacente"])
    except (KeyError, IndexError, TypeError, ValueError, OSError):
        return None
