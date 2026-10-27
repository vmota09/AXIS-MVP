"""Higiene do que chega do navegador.

Valor inválido em campo conhecido vira ausente, nunca zero (regra nº3).
"""

import json
import math

LIMITE_TEXTO = 300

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
    "cidade",
)

# Valores aceitos em `tipo_local`; o que vier fora da lista é descartado.
TIPOS_DE_LOCAL = {
    "escola": "Escola / ensino",
    "saude": "Saúde",
    "comercio": "Comércio / serviços",
    "hotel": "Hotel / turismo",
    "publico": "Órgão público",
    "residencial": "Residencial",
    "outro": "Outro",
}

CAMPOS_BOOLEANOS = ("sia_presente", "lrv_mesma_luz")


class PayloadInvalido(ValueError):
    """O corpo não é um objeto JSON — não dá nem para começar."""


def ler_payload(bruto: str) -> dict:
    """Converte o campo `payload` do formulário em dicionário."""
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
    """Devolve só o que é utilizável, no tipo certo."""
    limpo = {}
    for chave, valor in medicoes.items():
        if chave in CAMPOS_NUMERICOS:
            novo = _numero(valor)
        elif chave in CAMPOS_TEXTO:
            novo = _texto(valor)
        elif chave in CAMPOS_BOOLEANOS:
            novo = _booleano(valor)
        elif chave == "tipo_local":
            novo = valor if valor in TIPOS_DE_LOCAL else None
        else:
            novo = valor
        if novo is not None:
            limpo[chave] = novo
    return limpo
