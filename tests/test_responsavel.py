"""Responsabilidade técnica — a regra de tudo-ou-nada."""

from app import responsavel, rules

COMPLETO = {
    "resp_nome": "Marcos Vitalis",
    "resp_conselho": "CAU",
    "resp_registro": "a123456-7",
    "resp_art_rrt": "rrt-987654",
}


def test_completo_normaliza_e_reconhece():
    d = responsavel.normalizar(COMPLETO)
    assert d["completo"] is True
    assert d["nome"] == "Marcos Vitalis"
    assert d["registro"] == "A123456-7"          # normalizado para maiúscula
    assert d["numero_documento"] == "RRT-987654"
    assert d["documento"] == "RRT"               # CAU emite RRT
    assert d["pendencias"] == []


def test_crea_emite_art():
    d = responsavel.normalizar({**COMPLETO, "resp_conselho": "crea"})
    assert d["conselho"] == "CREA"
    assert d["documento"] == "ART"


def test_vazio_nao_e_responsabilidade():
    d = responsavel.normalizar({})
    assert d["completo"] is False
    assert len(d["pendencias"]) == 4


def test_parcial_nunca_conta_como_responsabilidade():
    """Regra nº5 aplicada ao campo jurídico: meia declaração é declaração
    nenhuma. Sem isto o laudo sugeriria respaldo profissional inexistente."""
    for faltando in COMPLETO:
        parcial = {k: v for k, v in COMPLETO.items() if k != faltando}
        d = responsavel.normalizar(parcial)
        assert d["completo"] is False, f"passou faltando {faltando}"
        assert d["pendencias"]


def test_conselho_invalido_e_descartado():
    d = responsavel.normalizar({**COMPLETO, "resp_conselho": "OAB"})
    assert d["conselho"] == ""
    assert d["completo"] is False


def test_espaco_em_branco_nao_preenche_campo():
    d = responsavel.normalizar({**COMPLETO, "resp_nome": "   "})
    assert d["completo"] is False


def test_nunca_devolve_none_no_texto():
    """Campo ausente vira string vazia — `None` acabaria impresso no laudo."""
    d = responsavel.normalizar({"resp_nome": None, "resp_conselho": None})
    assert all(isinstance(d[c], str)
               for c in ("nome", "conselho", "registro", "numero_documento"))


def test_descricao_so_existe_quando_completo():
    assert responsavel.descricao(responsavel.normalizar({})) == ""
    d = responsavel.descricao(responsavel.normalizar(COMPLETO))
    assert "Marcos Vitalis" in d and "CAU" in d and "RRT-987654" in d


def test_motor_de_regras_carrega_o_responsavel():
    r = rules.auditar({"local": "Teste", **COMPLETO})
    assert r["responsavel_tecnico"]["completo"] is True


def test_motor_sem_responsavel_marca_incompleto():
    r = rules.auditar({"local": "Teste"})
    assert r["responsavel_tecnico"]["completo"] is False
