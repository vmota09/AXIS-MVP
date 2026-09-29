"""
Testes do motor de regras.

Estes testes são a garantia do RNF02. Se alguém (humano ou IA) alterar um
limite normativo por engano, o teste quebra. Rode `pytest` antes de todo commit.
"""

import pytest

from app import nbr9050 as N
from app import rules
from app.rules import STATUS_CONFORME, STATUS_NAO_CONFORME, STATUS_NAO_AVALIADO


# ---------------------------------------------------------------------------
# 1. As constantes da norma não podem mudar sem intenção explícita
# ---------------------------------------------------------------------------

def test_constantes_normativas_congeladas():
    assert N.RAMPA_INCLINACAO_MAX.maximo == 8.33
    assert N.RAMPA_LARGURA_MINIMA.minimo == 1.20
    assert N.PORTA_VAO_LIVRE.minimo == 0.80
    assert N.CALCADA_FAIXA_LIVRE.minimo == 1.20
    assert N.DESNIVEL_DISPENSA_TRATAMENTO.maximo == 5.0
    assert N.DESNIVEL_CHANFRO_MAX.maximo == 20.0
    assert N.CONTRASTE_LRV.minimo == 30.0
    assert N.MACANETA_TIPO.valores_aceitos == ("alavanca",)


def test_parametros_sao_imutaveis():
    with pytest.raises(Exception):
        N.RAMPA_INCLINACAO_MAX.maximo = 99.0  # dataclass frozen


# ---------------------------------------------------------------------------
# 2. Conversão graus <-> percentual (a ponte entre o celular e a norma)
# ---------------------------------------------------------------------------

def test_conversao_graus_percentual():
    # 8,33% corresponde a ~4,764 graus
    assert N.percentual_para_graus(8.33) == pytest.approx(4.764, abs=0.01)
    assert N.graus_para_percentual(4.764) == pytest.approx(8.33, abs=0.01)


def test_conversao_ida_e_volta():
    for pct in [0.5, 3.0, 5.0, 8.33, 12.5]:
        assert N.graus_para_percentual(N.percentual_para_graus(pct)) == pytest.approx(pct)


def test_45_graus_e_100_por_cento():
    assert N.graus_para_percentual(45.0) == pytest.approx(100.0)


# ---------------------------------------------------------------------------
# 3. Rampa
# ---------------------------------------------------------------------------

def test_rampa_no_limite_exato_e_conforme():
    r = rules.verificar_rampa(8.33)[0]
    assert r.status == STATUS_CONFORME


def test_rampa_acima_do_limite_e_nao_conforme():
    r = rules.verificar_rampa(8.34)[0]
    assert r.status == STATUS_NAO_CONFORME
    assert r.severidade == "critico"


def test_rampa_da_apae_reprovada():
    """Caso real: rampa da entrada da APAE, relatada como fora de angulação."""
    r = rules.verificar_rampa(12.0)[0]
    assert r.status == STATUS_NAO_CONFORME


def test_rampa_desnivel_dentro_da_tabela():
    # 6% de inclinação permite até 1,50 m de desnível por segmento
    res = rules.verificar_rampa(6.0, desnivel_m=1.40)
    assert res[1].status == STATUS_CONFORME


def test_rampa_desnivel_excede_tabela():
    # 7% de inclinação permite apenas 1,00 m por segmento
    res = rules.verificar_rampa(7.0, desnivel_m=1.40)
    assert res[1].status == STATUS_NAO_CONFORME
    assert "patamar" in res[1].recomendacao.lower()


def test_rampa_suave_sem_limite_de_desnivel():
    res = rules.verificar_rampa(4.0, desnivel_m=3.00)
    assert res[1].status == STATUS_CONFORME


def test_rampa_sem_medicao_nao_avaliada():
    r = rules.verificar_rampa(None)[0]
    assert r.status == STATUS_NAO_AVALIADO
    assert r.valor_medido is None


# ---------------------------------------------------------------------------
# 4. Soleira / desnível — as três faixas
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("mm,esperado", [
    (0.0, STATUS_CONFORME),
    (3.0, STATUS_CONFORME),
    (5.0, STATUS_CONFORME),      # limite exato
    (5.1, STATUS_NAO_CONFORME),  # exige chanfro
    (20.0, STATUS_NAO_CONFORME),
    (35.0, STATUS_NAO_CONFORME),  # degrau
])
def test_faixas_de_soleira(mm, esperado):
    assert rules.verificar_desnivel_entrada(mm).status == esperado


def test_soleira_acima_de_20mm_recomenda_rampa():
    r = rules.verificar_desnivel_entrada(35.0)
    assert "rampa" in r.recomendacao.lower()


def test_soleira_entre_5_e_20_recomenda_chanfro():
    r = rules.verificar_desnivel_entrada(12.0)
    assert "chanfro" in r.recomendacao.lower()


# ---------------------------------------------------------------------------
# 5. Porta e maçaneta
# ---------------------------------------------------------------------------

def test_porta_no_limite():
    assert rules.verificar_numerico(N.PORTA_VAO_LIVRE, 0.80).status == STATUS_CONFORME
    assert rules.verificar_numerico(N.PORTA_VAO_LIVRE, 0.79).status == STATUS_NAO_CONFORME


def test_macaneta_bola_reprovada():
    r = rules.verificar_categoria(N.MACANETA_TIPO, "bola")
    assert r.status == STATUS_NAO_CONFORME


def test_macaneta_alavanca_aprovada():
    r = rules.verificar_categoria(N.MACANETA_TIPO, "alavanca")
    assert r.status == STATUS_CONFORME


# ---------------------------------------------------------------------------
# 6. Auditoria completa
# ---------------------------------------------------------------------------

AUDITORIA_BOA = {
    "local": "Estabelecimento fictício conforme",
    "rampa_inclinacao_pct": 7.0,
    "rampa_desnivel_m": 0.80,
    "rampa_largura_m": 1.50,
    "soleira_desnivel_mm": 3.0,
    "porta_vao_livre_m": 0.90,
    "macaneta_tipo": "alavanca",
    "calcada_faixa_livre_m": 1.45,
    "contraste_lrv_pontos": 42.0,
    "sia_presente": True,
}

AUDITORIA_RUIM = {
    "local": "Estabelecimento fictício não conforme",
    "rampa_inclinacao_pct": 15.0,
    "rampa_largura_m": 0.90,
    "soleira_desnivel_mm": 40.0,
    "porta_vao_livre_m": 0.70,
    "macaneta_tipo": "bola",
    "calcada_faixa_livre_m": 0.80,
    "contraste_lrv_pontos": 8.0,
    "sia_presente": False,
}


def test_auditoria_boa_tem_indice_alto():
    r = rules.auditar(AUDITORIA_BOA)
    assert r["indice_conformidade"] == 100.0
    assert r["classificacao"] == "CONFORME"
    assert r["plano_acao"] == []


def test_auditoria_ruim_tem_indice_zero_e_plano():
    r = rules.auditar(AUDITORIA_RUIM)
    assert r["indice_conformidade"] == 0.0
    assert r["classificacao"] == "NÃO CONFORME"
    assert len(r["plano_acao"]) > 0


def test_plano_de_acao_ordenado_por_severidade():
    r = rules.auditar(AUDITORIA_RUIM)
    ordem = {"critico": 0, "alto": 1, "medio": 2, "baixo": 3}
    severidades = [ordem[i["severidade"]] for i in r["plano_acao"]]
    assert severidades == sorted(severidades), "Plano de ação deve vir hierarquizado"


def test_criterio_ausente_nao_e_inventado():
    """O sistema nunca deve inventar medição. Ausente = não avaliado."""
    r = rules.auditar({"local": "Teste", "porta_vao_livre_m": 0.90})
    assert r["criterios_nao_avaliados"] > 0
    for item in r["resultados"]:
        if item["status"] == STATUS_NAO_AVALIADO:
            assert item["valor_medido"] is None


def test_auditoria_vazia_nao_quebra():
    r = rules.auditar({})
    # `None`, e não 0.0: sem nada avaliado não existe índice para mostrar.
    # Ver `test_sem_criterio_avaliado_nao_existe_indice` mais abaixo.
    assert r["indice_conformidade"] is None
    assert r["classificacao"] == "SEM DADOS"


def test_indice_e_ponderado_por_severidade():
    """Falhar um item crítico deve derrubar mais o índice do que falhar um leve."""
    base = {"porta_vao_livre_m": 0.90, "porta_altura_livre_m": 2.20}
    falha_leve = dict(base, porta_altura_livre_m=1.90)   # severidade baixa
    falha_critica = dict(base, porta_vao_livre_m=0.60)   # severidade crítica
    assert (rules.auditar(falha_critica)["indice_conformidade"]
            < rules.auditar(falha_leve)["indice_conformidade"])


def test_saida_e_serializavel_em_json():
    import json
    json.dumps(rules.auditar(AUDITORIA_BOA), ensure_ascii=False)


def test_determinismo():
    """Mesma entrada, mesma saída. Sempre."""
    a = rules.auditar(AUDITORIA_RUIM)
    b = rules.auditar(AUDITORIA_RUIM)
    assert a == b


# ---------------------------------------------------------------------------
# Cobertura — a trava contra "100% CONFORME" tendo olhado quase nada
# ---------------------------------------------------------------------------

def test_conformidade_com_cobertura_baixa_nao_diz_conforme():
    """O falso "conforme" por omissão, medido na rodada 01 com fotos reais.

    Um laudo de piso tátil saiu "100% — CONFORME" tendo avaliado 1 critério de
    17. O índice não estava errado; a palavra ao lado dele estava.
    """
    r = rules.auditar({"local": "X", "contraste_lrv_pontos": 45})
    assert r["indice_conformidade"] == 100.0
    assert r["criterios_avaliados"] == 1
    assert r["cobertura"] < r["cobertura_minima_para_conforme"]
    assert r["classificacao"] == "CONFORME NO QUE FOI AVALIADO"


def test_cobertura_suficiente_volta_a_dizer_conforme():
    r = rules.auditar({
        "local": "X",
        "calcada_faixa_livre_m": 1.5, "calcada_altura_livre_m": 2.5,
        "calcada_inclinacao_transversal_pct": 2.0,
        "rampa_inclinacao_pct": 6.0, "rampa_largura_m": 1.5,
        "rampa_desnivel_m": 0.8, "soleira_desnivel_mm": 3,
        "porta_vao_livre_m": 0.9, "porta_altura_livre_m": 2.2,
        "macaneta_tipo": "alavanca", "macaneta_altura_m": 1.0,
        "sia_presente": True, "contraste_lrv_pontos": 45,
        "piso_tatil_alerta_largura_cm": 30,
        "piso_tatil_direcional_largura_cm": 30,
    })
    assert r["cobertura"] >= r["cobertura_minima_para_conforme"]
    assert r["classificacao"] == "CONFORME"


def test_nao_conformidade_critica_vence_a_cobertura():
    """Cobertura baixa não pode suavizar uma reprovação crítica."""
    r = rules.auditar({"local": "X", "rampa_inclinacao_pct": 15.0})
    assert r["classificacao"] == "NÃO CONFORME"


def test_cobertura_nunca_passa_de_um():
    r = rules.auditar({"local": "X", "contraste_lrv_pontos": 45})
    assert 0.0 <= r["cobertura"] <= 1.0


# ---------------------------------------------------------------------------
# O número grande do laudo — o que ele pode e não pode dizer
# ---------------------------------------------------------------------------

def test_sem_criterio_avaliado_nao_existe_indice():
    """Uma foto que não permitiu avaliar nada não vale um "0%".

    0,0 é um número, e número grande no topo do laudo é lido como nota. "0%"
    ao lado de "SEM DADOS" se lê como "totalmente inacessível" — quando
    significa "não consegui medir". Inventar zero é inventar medição.
    """
    r = rules.auditar({"local": "Foto qualquer"})
    assert r["indice_conformidade"] is None
    assert r["classificacao"] == "SEM DADOS"
    assert r["criterios_avaliados"] == 0


def test_tudo_reprovado_nao_e_parcialmente_conforme():
    """Se não há parte conforme, não há "parcialmente conforme"."""
    r = rules.auditar({"local": "X", "contraste_lrv_pontos": 3})
    assert r["indice_conformidade"] == 0.0
    assert r["criterios_conformes"] == 0
    assert r["classificacao"] == "NÃO CONFORME"


def test_parcial_exige_pelo_menos_um_conforme():
    r = rules.auditar({"local": "X",
                       "contraste_lrv_pontos": 3,      # reprova
                       "porta_vao_livre_m": 0.90})     # passa
    assert r["criterios_conformes"] >= 1
    assert r["classificacao"] == "PARCIALMENTE CONFORME"
