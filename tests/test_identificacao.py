"""Cidade e tipo de local: campos próprios, em vez de adivinhar pelo texto do local.

O filtro "Cidade" do Histórico pegava o último pedaço do nome do local; com o
exemplo da própria tela ("Hotel — Av. Atlântica, 1200") a cidade virava "1200".
"""

import json

import pytest
from fastapi.testclient import TestClient

SENHA = "senha-de-teste-123"


@pytest.fixture
def ana(tmp_path, monkeypatch):
    monkeypatch.setenv("AXIS_DADOS", str(tmp_path))
    monkeypatch.setenv("AXIS_SEGREDO", "segredo-de-teste")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    import importlib

    from app import contas, main
    importlib.reload(main)
    main.BD.criar_usuario("ana@exemplo.com", contas.criar_hash(SENHA), verificado=True)
    c = TestClient(main.app)
    c.post("/api/login", data={"usuario": "ana@exemplo.com", "senha": SENHA})
    return c


def _auditar(c, **campos):
    r = c.post("/api/auditar", data={"payload": json.dumps(
        {"local": "Escola Básica — Rua das Flores, 10", **campos})})
    assert r.status_code == 200
    return r.json()["id"]


def test_cidade_e_tipo_vao_para_o_historico_e_para_o_laudo(ana):
    id_ = _auditar(ana, cidade="Itajaí", tipo_local="escola")
    item = ana.get("/api/auditorias").json()["auditorias"][0]
    assert item["cidade"] == "Itajaí"
    assert item["tipo_local"] == "escola"
    html = ana.get(f"/laudo/{id_}").text
    assert "Itajaí" in html and "Escola" in html


def test_tipo_de_local_fora_da_lista_e_descartado(ana):
    _auditar(ana, tipo_local="<script>")
    assert ana.get("/api/auditorias").json()["auditorias"][0]["tipo_local"] is None


def test_sem_cidade_fica_vazio_e_nao_e_adivinhada(ana):
    _auditar(ana)
    assert ana.get("/api/auditorias").json()["auditorias"][0]["cidade"] is None
