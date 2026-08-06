"""
Parâmetros normativos da ABNT NBR 9050:2020 e NBR 16537:2016.

REGRA DE OURO DESTE ARQUIVO
---------------------------
Este é o único lugar do sistema onde limites normativos podem existir.
Nenhum outro módulo pode conter número mágico de norma. Nenhum limite pode
ser calculado, inferido ou gerado por modelo de linguagem — todos são
constantes fixas, versionadas e testadas.

Isso atende ao RNF02 do projeto: "os relatórios não podem sofrer alucinações
matemáticas; as métricas devem estar estritamente vinculadas à base estática
da NBR 9050".

VERIFICAÇÃO PENDENTE
--------------------
Os valores abaixo são os amplamente publicados da norma. Antes de qualquer
uso com valor de laudo, cada constante deve ser conferida contra o texto
oficial da ABNT NBR 9050:2020 e a referência de item atualizada no campo
`item`. O IFC pode ter acesso institucional via convênio ABNT / Target GEDWeb.

Marque como verificado alterando `VERIFICADO_CONTRA_NORMA_OFICIAL = True`.
"""

from dataclasses import dataclass, field
from typing import Literal

VERIFICADO_CONTRA_NORMA_OFICIAL = False
VERSAO_NORMA = "ABNT NBR 9050:2020 + ABNT NBR 16537:2016"


Severidade = Literal["critico", "alto", "medio", "baixo"]


@dataclass(frozen=True)
class Parametro:
    """Um limite normativo isolado, com rastreabilidade."""
    codigo: str
    descricao: str
    item: str                 # item da norma (ex.: "6.6.2")
    severidade: Severidade    # gravidade se descumprido
    unidade: str
    minimo: float | None = None
    maximo: float | None = None
    valores_aceitos: tuple = field(default_factory=tuple)
    observacao: str = ""


# ---------------------------------------------------------------------------
# ROTA EXTERNA / CALÇADA
# ---------------------------------------------------------------------------

CALCADA_FAIXA_LIVRE = Parametro(
    codigo="CAL01",
    descricao="Largura da faixa livre de circulação da calçada",
    item="6.12.3",
    severidade="critico",
    unidade="m",
    minimo=1.20,
    observacao="Faixa livre desobstruída, sem mobiliário urbano, degraus ou vegetação.",
)

CALCADA_ALTURA_LIVRE = Parametro(
    codigo="CAL02",
    descricao="Altura livre de obstáculos sobre a rota acessível",
    item="6.12.3",
    severidade="alto",
    unidade="m",
    minimo=2.10,
    observacao="Toldos, placas e galhos abaixo de 2,10 m são obstáculos suspensos.",
)

CALCADA_INCLINACAO_TRANSVERSAL = Parametro(
    codigo="CAL03",
    descricao="Inclinação transversal da calçada",
    item="6.12.3",
    severidade="medio",
    unidade="%",
    maximo=3.0,
    observacao="Inclinação lateral de escoamento. Acima de 3% desestabiliza cadeira de rodas.",
)


# ---------------------------------------------------------------------------
# DESNÍVEIS E SOLEIRAS
# ---------------------------------------------------------------------------

DESNIVEL_DISPENSA_TRATAMENTO = Parametro(
    codigo="DES01",
    descricao="Desnível máximo que dispensa qualquer tratamento",
    item="6.1.3",
    severidade="alto",
    unidade="mm",
    maximo=5.0,
    observacao="Até 5 mm o desnível é aceito sem chanfro nem rampa.",
)

DESNIVEL_CHANFRO_MAX = Parametro(
    codigo="DES02",
    descricao="Desnível máximo tratável por chanfro (inclinação máx. 1:2)",
    item="6.1.3",
    severidade="alto",
    unidade="mm",
    maximo=20.0,
    observacao="Entre 5 mm e 20 mm exige chanfro de inclinação máxima 50%. "
               "Acima de 20 mm é considerado degrau e exige rampa ou equipamento.",
)


# ---------------------------------------------------------------------------
# RAMPAS
# ---------------------------------------------------------------------------

RAMPA_INCLINACAO_MAX = Parametro(
    codigo="RAM01",
    descricao="Inclinação máxima admitida para rampa",
    item="6.6.2",
    severidade="critico",
    unidade="%",
    maximo=8.33,
    observacao="Equivale a 1:12, ou aproximadamente 4,76 graus. Acima disso a "
               "rampa é não conforme e representa risco de queda.",
)

RAMPA_INCLINACAO_SEM_LIMITE_DESNIVEL = Parametro(
    codigo="RAM02",
    descricao="Inclinação até a qual não há limite de desnível por segmento",
    item="6.6.2 (Tabela)",
    severidade="baixo",
    unidade="%",
    maximo=5.00,
)

RAMPA_LARGURA_MINIMA = Parametro(
    codigo="RAM03",
    descricao="Largura livre mínima da rampa",
    item="6.6.2",
    severidade="alto",
    unidade="m",
    minimo=1.20,
    observacao="1,50 m é a largura recomendável.",
)

RAMPA_PATAMAR_COMPRIMENTO = Parametro(
    codigo="RAM04",
    descricao="Comprimento mínimo do patamar entre segmentos de rampa",
    item="6.6.2",
    severidade="medio",
    unidade="m",
    minimo=1.20,
)

# Limites de desnível por faixa de inclinação (Tabela da NBR 9050:2020, item 6.6.2)
# Formato: (inclinacao_min_exclusiva, inclinacao_max_inclusiva, desnivel_max_m)
RAMPA_TABELA_DESNIVEL = (
    (0.00, 5.00, None),   # sem limite de desnível por segmento
    (5.00, 6.25, 1.50),
    (6.25, 8.33, 1.00),
)


# ---------------------------------------------------------------------------
# CORRIMÃOS E GUARDA-CORPOS
# ---------------------------------------------------------------------------

CORRIMAO_ALTURA_SUPERIOR = Parametro(
    codigo="COR01",
    descricao="Altura do corrimão superior",
    item="6.9.1",
    severidade="alto",
    unidade="m",
    minimo=0.92,
    maximo=0.92,
    observacao="Corrimão deve existir em duas alturas: 0,70 m e 0,92 m do piso.",
)

CORRIMAO_ALTURA_INFERIOR = Parametro(
    codigo="COR02",
    descricao="Altura do corrimão inferior",
    item="6.9.1",
    severidade="alto",
    unidade="m",
    minimo=0.70,
    maximo=0.70,
)

CORRIMAO_DIAMETRO = Parametro(
    codigo="COR03",
    descricao="Diâmetro da seção do corrimão",
    item="6.9.1",
    severidade="medio",
    unidade="cm",
    minimo=3.0,
    maximo=4.5,
)

CORRIMAO_AFASTAMENTO_PAREDE = Parametro(
    codigo="COR04",
    descricao="Afastamento mínimo entre corrimão e parede",
    item="6.9.1",
    severidade="medio",
    unidade="cm",
    minimo=4.0,
)

CORRIMAO_PROLONGAMENTO = Parametro(
    codigo="COR05",
    descricao="Prolongamento do corrimão nas extremidades",
    item="6.9.1",
    severidade="medio",
    unidade="m",
    minimo=0.30,
    observacao="Item de segurança: evita perda de apoio no início e fim do percurso.",
)


# ---------------------------------------------------------------------------
# PORTAS E ENTRADA
# ---------------------------------------------------------------------------

PORTA_VAO_LIVRE = Parametro(
    codigo="POR01",
    descricao="Vão livre mínimo da porta",
    item="6.11.2",
    severidade="critico",
    unidade="m",
    minimo=0.80,
    observacao="Medido com a folha aberta a 90 graus, de face a face útil.",
)

PORTA_ALTURA_LIVRE = Parametro(
    codigo="POR02",
    descricao="Altura livre mínima da porta",
    item="6.11.2",
    severidade="baixo",
    unidade="m",
    minimo=2.10,
)

MACANETA_TIPO = Parametro(
    codigo="POR03",
    descricao="Tipo de maçaneta",
    item="6.11.2",
    severidade="alto",
    unidade="categoria",
    valores_aceitos=("alavanca",),
    observacao="Maçaneta tipo bola exige preensão e rotação do punho — não conforme.",
)

MACANETA_ALTURA = Parametro(
    codigo="POR04",
    descricao="Altura de instalação da maçaneta",
    item="6.11.2",
    severidade="medio",
    unidade="m",
    minimo=0.80,
    maximo=1.10,
)


# ---------------------------------------------------------------------------
# SINALIZAÇÃO TÁTIL E VISUAL
# ---------------------------------------------------------------------------

PISO_TATIL_ALERTA_LARGURA = Parametro(
    codigo="TAT01",
    descricao="Largura da faixa de piso tátil de alerta",
    item="NBR 16537, 5.2",
    severidade="alto",
    unidade="cm",
    minimo=25.0,
    maximo=60.0,
    observacao="Sinaliza obstáculo, desnível ou mudança de direção. Item de segurança.",
)

PISO_TATIL_DIRECIONAL_LARGURA = Parametro(
    codigo="TAT02",
    descricao="Largura da faixa de piso tátil direcional",
    item="NBR 16537, 5.3",
    severidade="medio",
    unidade="cm",
    minimo=20.0,
    maximo=60.0,
)

CONTRASTE_LRV = Parametro(
    codigo="VIS01",
    descricao="Diferença de LRV entre piso tátil e piso adjacente",
    item="NBR 16537, 5.1",
    severidade="alto",
    unidade="pontos",
    minimo=30.0,
    observacao="LRV = Light Reflectance Value. Contraste insuficiente torna a "
               "sinalização invisível para pessoas com baixa visão.",
)

SIA_PRESENTE = Parametro(
    codigo="VIS02",
    descricao="Símbolo Internacional de Acesso na entrada acessível",
    item="5.4.4",
    severidade="medio",
    unidade="booleano",
    valores_aceitos=(True,),
)


# ---------------------------------------------------------------------------
# ÍNDICE — usado pelo motor de regras e pelo laudo
# ---------------------------------------------------------------------------

TODOS_PARAMETROS = {
    p.codigo: p
    for p in [
        CALCADA_FAIXA_LIVRE, CALCADA_ALTURA_LIVRE, CALCADA_INCLINACAO_TRANSVERSAL,
        DESNIVEL_DISPENSA_TRATAMENTO, DESNIVEL_CHANFRO_MAX,
        RAMPA_INCLINACAO_MAX, RAMPA_INCLINACAO_SEM_LIMITE_DESNIVEL,
        RAMPA_LARGURA_MINIMA, RAMPA_PATAMAR_COMPRIMENTO,
        CORRIMAO_ALTURA_SUPERIOR, CORRIMAO_ALTURA_INFERIOR, CORRIMAO_DIAMETRO,
        CORRIMAO_AFASTAMENTO_PAREDE, CORRIMAO_PROLONGAMENTO,
        PORTA_VAO_LIVRE, PORTA_ALTURA_LIVRE, MACANETA_TIPO, MACANETA_ALTURA,
        PISO_TATIL_ALERTA_LARGURA, PISO_TATIL_DIRECIONAL_LARGURA,
        CONTRASTE_LRV, SIA_PRESENTE,
    ]
}

# Peso de cada severidade no cálculo do índice de conformidade.
# Critério: um item crítico pesa 5x um item de baixa gravidade.
PESO_SEVERIDADE = {
    "critico": 5,
    "alto": 3,
    "medio": 2,
    "baixo": 1,
}


def graus_para_percentual(graus: float) -> float:
    """Converte inclinação em graus (leitura do inclinômetro do celular) para
    percentual, que é a unidade usada pela NBR 9050.

    O celular mede ângulo; a norma fala em porcentagem. Esta é a ponte entre
    o sensor e a norma — provavelmente a função mais usada do sistema inteiro.

    8,33% corresponde a aproximadamente 4,764 graus.
    """
    from math import tan, radians
    return tan(radians(graus)) * 100.0


def percentual_para_graus(percentual: float) -> float:
    """Inverso de `graus_para_percentual`."""
    from math import atan, degrees
    return degrees(atan(percentual / 100.0))
