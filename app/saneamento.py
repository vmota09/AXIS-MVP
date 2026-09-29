"""
Higiene do que chega do navegador, antes de virar auditoria.

POR QUE ESTE MÓDULO EXISTE
--------------------------
Sondagem do endpoint com entradas hostis (set/2026) encontrou um padrão: o
sistema confiava no formato do payload. `payload` que não era JSON, que era
uma lista, ou que trazia `"abc"` num campo numérico derrubavam a requisição
com **HTTP 500**. Isso quebra a regra nº3 do CLAUDE.md, que manda campo
ausente ou inválido virar "não avaliado" — nunca estourar, nunca inventar.

E 500 não é só feio: é o auditor em campo perdendo a captura por causa de um
caractere, sem nenhuma mensagem que ajude.

O CRITÉRIO AQUI É UM SÓ
-----------------------
**Dado que não dá para confiar vira ausente, não vira zero.** Um campo com
lixo é indistinguível de um campo não preenchido — e é assim que ele é
tratado. O motor de regras já sabe lidar com ausência; o que ele não sabe é
lidar com `"abc"` onde deveria haver metro.

O QUE É RECUSADO, E POR QUÊ
---------------------------
- **Booleano em campo numérico.** Em Python `True` é `1`, então `True` num
  campo de metros passaria como 1,00 m em silêncio. É dado falso.
- **Infinito e NaN.** Vêm de `1e309` e de JSON torto, atravessam comparação
  sem erro e produzem laudo sem sentido.
- **Texto em campo numérico.** Mesmo "8,33": converter aqui seria adivinhar a
  intenção de quem digitou, e adivinhação é o que a regra nº3 proíbe.
- **Texto gigante.** Sem teto, um campo de 20 mil caracteres entra no banco,
  no laudo e no PDF. Não é ataque — é colar sem querer.
"""

import json
import math

# Teto de texto livre. Generoso para endereço com complemento, apertado o
# bastante para o laudo continuar um documento.
LIMITE_TEXTO = 300

# Campos numéricos que o motor de regras consulta. A lista vive aqui, e não é
# derivada de `rules`, para que este módulo não precise importar a norma: é
# higiene de transporte, não regra normativa.
CAMPOS_NUMERICOS = (
    "rampa_inclinacao_pct", "rampa_desnivel_m", "rampa_largura_m",
    "soleira_desnivel_mm", "calcada_faixa_livre_m", "calcada_altura_livre_m",
    "calcada_inclinacao_transv_pct", "porta_vao_livre_m",
    "porta_altura_livre_m", "macaneta_altura_m",
    "piso_tatil_alerta_largura_cm", "piso_tatil_direcional_largura_cm",
    "contraste_lrv_pontos", "corrimao_diametro_cm", "corrimao_afastamento_cm",
    "corrimao_prolongamento_m",
)

CAMPOS_TEXTO = (
    "local", "auditor", "data", "macaneta_tipo",
    "resp_nome", "resp_conselho", "resp_registro", "resp_art_rrt",
)

CAMPOS_BOOLEANOS = ("sia_presente", "lrv_mesma_luz")


class PayloadInvalido(ValueError):
    """O corpo não é um objeto JSON — não dá nem para começar."""


def ler_payload(bruto: str) -> dict:
    """Converte o campo `payload` do formulário em dicionário.

    Levanta `PayloadInvalido` com mensagem em português. Quem chama responde
    400, não 500: erro de quem enviou, não falha do servidor.
    """
    try:
        dados = json.loads(bruto)
    except (TypeError, ValueError):
        raise PayloadInvalido(
            "o campo 'payload' precisa ser um objeto JSON válido")
    if not isinstance(dados, dict):
        raise PayloadInvalido(
            "o campo 'payload' precisa ser um objeto JSON, não "
            f"{type(dados).__name__}")
    return dados


def _numero(valor):
    """Número utilizável, ou `None`. Ver a doutrina no topo do módulo."""
    if isinstance(valor, bool):      # antes de int: bool É int em Python
        return None
    if not isinstance(valor, (int, float)):
        return None
    if math.isnan(valor) or math.isinf(valor):
        return None
    return float(valor)


def _texto(valor):
    if valor is None:
        return None
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        valor = f"{valor:g}"
    elif not isinstance(valor, str):
        return None
    limpo = " ".join(valor.split())[:LIMITE_TEXTO]
    return limpo or None


def _booleano(valor):
    return valor if isinstance(valor, bool) else None


def limpar(medicoes: dict) -> dict:
    """Devolve só o que é utilizável, no tipo certo.

    Chave com valor inválido some do dicionário — some, e não vira zero. Para
    o motor de regras, sumir é exatamente "não avaliado".

    Chaves desconhecidas são preservadas como vieram: `lrv_amostras` é um
    dicionário aninhado com validação própria em `app/contraste.py`, e não
    cabe a este módulo conhecer o formato de cada uma.
    """
    limpo = {}
    for chave, valor in medicoes.items():
        if chave in CAMPOS_NUMERICOS:
            novo = _numero(valor)
        elif chave in CAMPOS_TEXTO:
            novo = _texto(valor)
        elif chave in CAMPOS_BOOLEANOS:
            novo = _booleano(valor)
        else:
            novo = valor
        if novo is not None:
            limpo[chave] = novo
    return limpo
