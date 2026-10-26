"""Assinatura eletrônica simples do laudo pelo responsável técnico.

Temporária até haver integração com certificado ICP-Brasil: registra quem
revisou, com que registro e ART/RRT, quando, e a impressão digital (SHA-256)
do conteúdo revisado. O laudo diz em voz alta que não é assinatura com
certificado digital.
"""

import json

import pytest
from fastapi.testclient import TestClient

SENHA = "senha-de-teste-123"
DADOS = {"nome": "Ana Souza", "conselho": "CREA", "registro": "sc-123456",
         "art_rrt": "abc-2026-1", "declaro": "1"}


@pytest.fixture
def app_main(tmp_path, monkeypatch):
    monkeypatch.setenv("AXIS_DADOS", str(tmp_path))
    monkeypatch.setenv("AXIS_SEGREDO", "segredo-de-teste")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    import importlib

    from app import contas, main
    importlib.reload(main)
    for email in ("ana@exemplo.com", "bia@exemplo.com"):
        main.BD.criar_usuario(email, contas.criar_hash(SENHA), verificado=True)
    return main


def _logar(main, email):
    c = TestClient(main.app)
    assert c.post("/api/login", data={"usuario": email, "senha": SENHA}).status_code == 200
    return c


@pytest.fixture
def ana_com_laudo(app_main):
    ana = _logar(app_main, "ana@exemplo.com")
    r = ana.post("/api/auditar", data={"payload": json.dumps(
        {"local": "Escola", "rampa_inclinacao_pct": 9})})
    return app_main, ana, r.json()["id"]


def test_assinar_registra_e_aparece_no_laudo(ana_com_laudo):
    main, ana, id_ = ana_com_laudo
    r = ana.post(f"/api/laudo/{id_}/assinar", data=DADOS)
    assert r.status_code == 200
    ass = r.json()["assinatura"]
    assert ass["nome"] == "Ana Souza" and ass["documento"] == "ART"
    assert ass["conta"] == "ana@exemplo.com"

    html = ana.get(f"/laudo/{id_}").text
    assert "Ana Souza" in html
    assert ass["codigo"] in html
    assert "ICP-Brasil" in html        # declara que não é certificado digital
    assert "Documento preliminar" in html   # assinar não apaga a ressalva


def test_historico_mostra_assinado_de_verdade(ana_com_laudo):
    main, ana, id_ = ana_com_laudo
    item = ana.get("/api/auditorias").json()["auditorias"][0]
    assert item["assinado_em"] is None
    ana.post(f"/api/laudo/{id_}/assinar", data=DADOS)
    item = ana.get("/api/auditorias").json()["auditorias"][0]
    assert item["assinado_em"]


def test_impressao_digital_e_do_conteudo_revisado(ana_com_laudo):
    import hashlib
    main, ana, id_ = ana_com_laudo
    antes = main.BD.obter(id_)["resultado"]
    esperado = hashlib.sha256(json.dumps(
        antes, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    ass = ana.post(f"/api/laudo/{id_}/assinar", data=DADOS).json()["assinatura"]
    assert ass["sha256"] == esperado


def test_dados_incompletos_nao_assinam(ana_com_laudo):
    main, ana, id_ = ana_com_laudo
    r = ana.post(f"/api/laudo/{id_}/assinar", data={**DADOS, "art_rrt": ""})
    assert r.status_code == 400
    assert "ART ou RRT" in r.json()["erro"]


def test_sem_declaracao_nao_assina(ana_com_laudo):
    main, ana, id_ = ana_com_laudo
    r = ana.post(f"/api/laudo/{id_}/assinar", data={**DADOS, "declaro": ""})
    assert r.status_code == 400


def test_nao_assina_duas_vezes(ana_com_laudo):
    main, ana, id_ = ana_com_laudo
    assert ana.post(f"/api/laudo/{id_}/assinar", data=DADOS).status_code == 200
    assert ana.post(f"/api/laudo/{id_}/assinar", data=DADOS).status_code == 409


def test_nao_assina_laudo_de_outra_pessoa(ana_com_laudo):
    main, _, id_ = ana_com_laudo
    bia = _logar(main, "bia@exemplo.com")
    assert bia.post(f"/api/laudo/{id_}/assinar", data=DADOS).status_code == 404


def test_pdf_antigo_nao_sobrevive_a_assinatura(ana_com_laudo):
    main, ana, id_ = ana_com_laudo
    cache = main.LAUDOS / f"{id_}.pdf"
    cache.write_bytes(b"pdf antigo")
    ana.post(f"/api/laudo/{id_}/assinar", data=DADOS)
    assert not cache.exists()
