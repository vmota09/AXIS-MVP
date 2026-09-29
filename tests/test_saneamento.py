"""
Higiene do payload — a fronteira entre o navegador e o motor de regras.

Sondagem do endpoint com entradas hostis (set/2026) mostrou que payload torto
derrubava a requisição com HTTP 500. A regra nº3 do CLAUDE.md manda dado
ausente ou inválido virar "não avaliado"; 500 não é nem uma coisa nem outra, e
em campo é o auditor perdendo a captura por causa de um caractere.
"""

import pytest

from app import saneamento


# --- o payload em si -------------------------------------------------------

@pytest.mark.parametrize("bruto", [
    "isto não é json", "", "[1,2,3]", "null", '"texto"', "42", None,
])
def test_payload_que_nao_e_objeto_e_recusado_com_mensagem(bruto):
    with pytest.raises(saneamento.PayloadInvalido) as e:
        saneamento.ler_payload(bruto)
    assert "payload" in str(e.value)


def test_payload_valido_passa():
    assert saneamento.ler_payload('{"local":"X"}') == {"local": "X"}


# --- campos numéricos ------------------------------------------------------

@pytest.mark.parametrize("lixo", ["abc", "8,33", [1, 2], {"a": 1}, None])
def test_lixo_em_campo_numerico_vira_ausente(lixo):
    # Ausente, e não zero: campo com lixo é indistinguível de campo vazio.
    assert "rampa_inclinacao_pct" not in saneamento.limpar(
        {"rampa_inclinacao_pct": lixo})


def test_booleano_nao_passa_por_numero():
    """Em Python `True` é 1. Sem esta trava, True viraria 1,00 m em silêncio."""
    assert "rampa_largura_m" not in saneamento.limpar({"rampa_largura_m": True})


@pytest.mark.parametrize("valor", [float("inf"), float("-inf"), float("nan")])
def test_infinito_e_nan_nao_entram(valor):
    assert "porta_vao_livre_m" not in saneamento.limpar(
        {"porta_vao_livre_m": valor})


def test_numero_bom_passa_como_float():
    limpo = saneamento.limpar({"rampa_inclinacao_pct": 8, "rampa_largura_m": 1.5})
    assert limpo["rampa_inclinacao_pct"] == 8.0
    assert limpo["rampa_largura_m"] == 1.5


def test_negativo_passa_porque_quem_julga_e_a_norma():
    # Saneamento cuida de tipo, não de plausibilidade — senão viraria regra
    # normativa fora de `app/nbr9050.py` (regra nº1).
    assert saneamento.limpar({"rampa_inclinacao_pct": -5})["rampa_inclinacao_pct"] == -5.0


# --- texto -----------------------------------------------------------------

def test_texto_gigante_e_cortado():
    limpo = saneamento.limpar({"local": "A" * 20000})
    assert len(limpo["local"]) == saneamento.LIMITE_TEXTO


def test_espaco_em_branco_vira_ausente():
    assert "local" not in saneamento.limpar({"local": "   \n\t "})


def test_quebras_de_linha_viram_espaco_simples():
    assert saneamento.limpar({"local": "Rua A\n\n  nº 10"})["local"] == "Rua A nº 10"


def test_texto_nao_vira_a_palavra_none():
    assert "auditor" not in saneamento.limpar({"auditor": None})


# --- booleanos -------------------------------------------------------------

@pytest.mark.parametrize("valor", ["true", 1, "sim", 0])
def test_quase_booleano_nao_conta_como_confirmacao(valor):
    """`lrv_mesma_luz` destrava um critério. Só `true` de verdade confirma."""
    assert "lrv_mesma_luz" not in saneamento.limpar({"lrv_mesma_luz": valor})


def test_booleano_de_verdade_passa():
    assert saneamento.limpar({"lrv_mesma_luz": True})["lrv_mesma_luz"] is True


# --- estruturas que este módulo não conhece --------------------------------

def test_chave_desconhecida_e_preservada():
    """`lrv_amostras` tem validação própria em `app/contraste.py`."""
    amostras = {"foto": 0, "tatil": [0.1, 0.2], "adjacente": [0.8, 0.8]}
    assert saneamento.limpar({"lrv_amostras": amostras})["lrv_amostras"] == amostras
