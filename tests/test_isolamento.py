"""Cada usuário só enxerga as próprias auditorias."""

import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

SENHA = "senha-de-teste-123"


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
    r = c.post("/api/login", data={"usuario": email, "senha": SENHA})
    assert r.status_code == 200
    return c


def _auditar(c, local="Escola da Ana", **extra):
    r = c.post("/api/auditar",
               data={"payload": json.dumps({"local": local}), **extra})
    assert r.status_code == 200, r.text
    return r.json()["id"]


@pytest.fixture
def ana_e_bia(app_main):
    return app_main, _logar(app_main, "ana@exemplo.com"), \
        _logar(app_main, "bia@exemplo.com")


# --- listagem e exportação -------------------------------------------------

def test_cada_um_lista_so_o_que_e_seu(ana_e_bia):
    _, ana, bia = ana_e_bia
    id_ana = _auditar(ana)

    da_ana = ana.get("/api/auditorias").json()
    assert da_ana["total"] == 1
    assert [a["id"] for a in da_ana["auditorias"]] == [id_ana]

    da_bia = bia.get("/api/auditorias").json()
    assert da_bia["total"] == 0
    assert da_bia["auditorias"] == []


def test_exportar_leva_so_as_proprias(ana_e_bia):
    _, ana, bia = ana_e_bia
    id_ana = _auditar(ana)
    id_bia = _auditar(bia, local="Posto da Bia")

    pacote = zipfile.ZipFile(io.BytesIO(bia.get("/api/exportar/tudo").content))
    tudo = " ".join(pacote.namelist()) + " ".join(
        pacote.read(n).decode("utf-8", "ignore") for n in pacote.namelist())
    assert id_bia in tudo
    assert id_ana not in tudo
    assert "Escola da Ana" not in tudo


# --- laudo -----------------------------------------------------------------

@pytest.mark.parametrize("sufixo", ["", "/json", "/pdf"])
def test_laudo_de_outro_usuario_e_404(ana_e_bia, sufixo):
    """404 e não 403: dizer "existe, mas não é seu" confirma o id."""
    _, ana, bia = ana_e_bia
    id_ana = _auditar(ana)
    assert bia.get(f"/laudo/{id_ana}{sufixo}").status_code == 404


def test_dono_abre_o_proprio_laudo(ana_e_bia):
    _, ana, _ = ana_e_bia
    id_ana = _auditar(ana)
    assert ana.get(f"/laudo/{id_ana}").status_code == 200
    assert ana.get(f"/laudo/{id_ana}/json").json()["local"] == "Escola da Ana"


def test_laudo_regenera_do_banco_se_o_disco_sumiu(ana_e_bia):
    """Simula o reinício no Render free: os arquivos somem, o banco fica."""
    main, ana, _ = ana_e_bia
    id_ana = _auditar(ana)
    for arquivo in main.LAUDOS.glob(f"{id_ana}*"):
        arquivo.unlink()

    r = ana.get(f"/laudo/{id_ana}")
    assert r.status_code == 200
    assert "Escola da Ana" in r.text
    assert ana.get(f"/laudo/{id_ana}/json").json()["id"] == id_ana


# --- rascunho --------------------------------------------------------------

def test_rascunho_de_outro_usuario_e_ignorado(ana_e_bia):
    """Conhecer o id do rascunho não basta para usar as fotos de outra pessoa."""
    main, _, bia = ana_e_bia
    from app import rascunho
    rascunho.salvar(main.UPLOADS, "abc123", {
        "caminhos": [], "medicoes": {"macaneta_tipo": "alavanca"},
        "flags": None, "dono": "ana@exemplo.com"})

    id_bia = _auditar(bia, local="Posto da Bia", rascunho="abc123")
    medicoes = main.BD.obter(id_bia)["medicoes"]
    assert "macaneta_tipo" not in medicoes


def test_rascunho_do_proprio_usuario_e_usado(ana_e_bia):
    main, ana, _ = ana_e_bia
    from app import rascunho
    rascunho.salvar(main.UPLOADS, "abc456", {
        "caminhos": [], "medicoes": {"macaneta_tipo": "alavanca"},
        "flags": None, "dono": "ana@exemplo.com"})

    id_ana = _auditar(ana, rascunho="abc456")
    assert main.BD.obter(id_ana)["medicoes"]["macaneta_tipo"] == "alavanca"


# --- banco -----------------------------------------------------------------

def test_auditoria_antiga_sem_dono_nao_aparece_para_ninguem(ana_e_bia):
    """Gravada antes do isolamento: não há como saber de quem era."""
    main, ana, _ = ana_e_bia
    main.BD.salvar("antiga01", {}, {"local": "x", "indice_conformidade": None,
                                    "classificacao": "SEM DADOS"})
    assert ana.get("/api/auditorias").json()["total"] == 0
    assert ana.get("/laudo/antiga01/json").status_code == 404
