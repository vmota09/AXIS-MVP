"""
Bancada de calibração — quanto o AXIS erra contra instrumento.

O teste central não é sobre média: é sobre a ferramenta detectar **inversão de
veredito**. Erro médio bonito esconde o caso que mata o produto — o AXIS
dizendo conforme onde o instrumento reprova.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ferramentas"))
import aferir_calibracao as af  # noqa: E402


# Separador `;`: é o que `app/exportar.py` grava, para o Excel em português
# não tratar "8,33" como texto.
CABECALHO = ("auditoria_id;criado_em;local;codigo;criterio;item_norma;"
             "valor_axis;unidade;limite;status;valor_referencia;diferenca;"
             "instrumento;observacao\n")


def planilha(tmp_path, linhas):
    caminho = tmp_path / "calibracao.csv"
    caminho.write_text(CABECALHO + "".join(linhas), encoding="utf-8")
    return caminho


def linha(codigo, axis, referencia, unidade="%", criterio="X"):
    return (f"a1;2026-08-01;Local;{codigo};{criterio};6.6.2;{axis};{unidade};"
            f"lim;conforme;{referencia};;trena;\n")


# ---------------------------------------------------------------------------
# 1. Leitura — linha sem instrumento não conta
# ---------------------------------------------------------------------------

def test_linha_sem_referencia_sai_da_conta(tmp_path):
    # Regra nº3 aplicada à medição: contar linha não medida como acerto daria
    # uma acurácia bonita e falsa.
    p = planilha(tmp_path, [linha("RAM01", "8.0", "8.1"), linha("RAM01", "7.0", "")])
    assert len(af.ler(p)) == 1


def test_aceita_virgula_decimal(tmp_path):
    # Planilha em português escreve 8,33 — e é assim que o auditor preenche.
    p = planilha(tmp_path, [linha("RAM01", "8,50", "8,20")])
    assert af.ler(p)[0]["erro"] == pytest.approx(0.30)


def test_calcula_o_erro_com_sinal(tmp_path):
    p = planilha(tmp_path, [linha("RAM01", "7.0", "8.0")])
    assert af.ler(p)[0]["erro"] == pytest.approx(-1.0)


# ---------------------------------------------------------------------------
# 2. Estatística
# ---------------------------------------------------------------------------

def test_agrupa_por_criterio(tmp_path):
    p = planilha(tmp_path, [linha("RAM01", "8.0", "8.0"),
                            linha("RAM01", "7.0", "7.2"),
                            linha("POR01", "0.9", "0.85", "m")])
    a = af.analisar(af.ler(p))
    assert {c["codigo"] for c in a["criterios"]} == {"RAM01", "POR01"}
    assert next(c for c in a["criterios"] if c["codigo"] == "RAM01")["n"] == 2


def test_separa_vies_de_ruido(tmp_path):
    # Erro médio longe de zero é erro sistemático, corrigível. Erro médio zero
    # com desvio alto é ruído, que não é.
    p = planilha(tmp_path, [linha("RAM01", "9.0", "8.0"), linha("RAM01", "9.0", "8.0")])
    c = af.analisar(af.ler(p))["criterios"][0]
    assert c["erro_medio"] == pytest.approx(1.0)
    assert c["desvio"] == 0.0


def test_pior_caso_usa_valor_absoluto(tmp_path):
    p = planilha(tmp_path, [linha("RAM01", "5.0", "8.0"), linha("RAM01", "8.5", "8.0")])
    assert af.analisar(af.ler(p))["criterios"][0]["pior_caso"] == pytest.approx(3.0)


# ---------------------------------------------------------------------------
# 3. Inversão de veredito — o número que decide se isto pode ser vendido
# ---------------------------------------------------------------------------

def test_detecta_falso_conforme(tmp_path):
    """RAM01 tem máximo de 8,33%. AXIS lê 8,0 (passa), trena mede 9,5 (reprova).

    É o falso "conforme" da regra nº5, medido em vez de temido.
    """
    p = planilha(tmp_path, [linha("RAM01", "8.0", "9.5")])
    a = af.analisar(af.ler(p))
    assert len(a["inversoes_perigosas"]) == 1
    assert not a["inversoes_cautelosas"]
    assert 'FALSO "CONFORME"' in af.relatar(a)


def test_falso_nao_conforme_e_classificado_como_cauteloso(tmp_path):
    # AXIS reprova, instrumento aprova: custa uma revisita, não risco.
    p = planilha(tmp_path, [linha("RAM01", "9.0", "7.0")])
    a = af.analisar(af.ler(p))
    assert len(a["inversoes_cautelosas"]) == 1
    assert not a["inversoes_perigosas"]


def test_sem_inversao_o_relatorio_diz_isso(tmp_path):
    p = planilha(tmp_path, [linha("RAM01", "8.0", "8.1")])
    assert "Nenhum falso" in af.relatar(af.analisar(af.ler(p)))


def test_o_limite_vem_da_norma_nao_do_arquivo(tmp_path):
    # Regra nº1: a coluna "limite" do CSV é texto livre e é ignorada; o
    # veredito consulta `nbr9050.py`.
    from app import nbr9050
    assert af._veredito("RAM01", nbr9050.RAMPA_INCLINACAO_MAX.maximo + 1) == "nao_conforme"
    assert af._veredito("RAM01", nbr9050.RAMPA_INCLINACAO_MAX.maximo - 1) == "conforme"


def test_codigo_desconhecido_nao_vira_inversao(tmp_path):
    p = planilha(tmp_path, [linha("ZZZ99", "1.0", "99.0")])
    a = af.analisar(af.ler(p))
    assert not a["inversoes_perigosas"] and not a["inversoes_cautelosas"]


# ---------------------------------------------------------------------------
# 4. Relatório
# ---------------------------------------------------------------------------

def test_planilha_vazia_orienta_em_vez_de_quebrar(tmp_path):
    texto = af.relatar(af.analisar(af.ler(planilha(tmp_path, []))))
    assert "Meça em campo" in texto
