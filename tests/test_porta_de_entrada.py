"""A porta"""

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def cliente(tmp_path, monkeypatch):
    monkeypatch.setenv("AXIS_DADOS", str(tmp_path))
    monkeypatch.setenv("AXIS_SEGREDO", "segredo-de-teste")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    import importlib

    from app import main
    importlib.reload(main)
    return TestClient(main.app), main


@pytest.fixture
def logado(cliente):
    c, main = cliente
    from app import contas
    main.BD.criar_usuario("vitoria@exemplo.com",
                          contas.criar_hash("senha-de-teste-123"),
                          nome="Vitória", verificado=True)
    r = c.post("/api/login", data={"usuario": "vitoria@exemplo.com",
                                   "senha": "senha-de-teste-123"})
    assert r.status_code == 200
    return c, main


# --- sem sessão ------------------------------------------------------------

@pytest.mark.parametrize("rota", [
    "/api/auditorias", "/api/exportar/tudo", "/laudo/abc", "/laudo/abc/json",
])
def test_api_sem_sessao_devolve_401(cliente, rota):
    c, _ = cliente
    assert c.get(rota).status_code == 401


def test_auditar_sem_sessao_e_bloqueado(cliente):
    c, _ = cliente
    r = c.post("/api/auditar", data={"payload": '{"local":"X"}'})
    assert r.status_code == 401


def test_pagina_sem_sessao_vai_para_o_login(cliente):
    c, _ = cliente
    r = c.get("/", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/login"


def test_saude_e_login_ficam_abertos(cliente):
    """Precisam ficar: monitoramento e a própria tela de entrar."""
    c, _ = cliente
    assert c.get("/api/saude").status_code == 200
    assert c.get("/login").status_code == 200
    assert c.get("/api/sessao").json()["autenticado"] is False


# --- login ----------------------------------------------------------------

def test_senha_errada_nao_entra(cliente):
    c, main = cliente
    from app import contas
    main.BD.criar_usuario("vitoria@exemplo.com",
                          contas.criar_hash("senha-de-teste-123"),
                          verificado=True)
    r = c.post("/api/login", data={"usuario": "vitoria@exemplo.com",
                                   "senha": "errada"})
    assert r.status_code == 401


def test_mensagem_nao_revela_quem_tem_conta(cliente):
    """Usuário inexistente e senha errada respondem igual."""
    c, main = cliente
    from app import contas
    main.BD.criar_usuario("vitoria@exemplo.com",
                          contas.criar_hash("senha-de-teste-123"),
                          verificado=True)
    a = c.post("/api/login", data={"usuario": "vitoria@exemplo.com",
                                   "senha": "errada"})
    b = c.post("/api/login", data={"usuario": "ninguem@exemplo.com",
                                   "senha": "errada"})
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_cookie_de_sessao_nao_e_legivel_por_javascript(logado):
    c, _ = logado
    from app import contas
    bruto = c.cookies.jar._cookies  # noqa: SLF001
    assert any(contas.COOKIE in v for dominio in bruto.values()
               for v in dominio.values())
    # o atributo HttpOnly é o que importa, e vem no Set-Cookie
    r = c.post("/api/login", data={"usuario": "vitoria@exemplo.com",
                                   "senha": "senha-de-teste-123"})
    assert "httponly" in r.headers["set-cookie"].lower()


# --- com sessão -----------------------------------------------------------

def test_logado_acessa_a_auditoria(logado):
    c, _ = logado
    assert c.get("/api/auditorias").status_code == 200
    assert c.get("/api/sessao").json()["usuario"] == "vitoria@exemplo.com"


def test_sair_encerra_a_sessao(logado):
    c, _ = logado
    assert c.post("/api/sair").status_code == 200
    assert c.get("/api/auditorias").status_code == 401


def test_diagnostico_de_email_exige_login(cliente):
    c, _ = cliente
    assert c.get("/api/diagnostico/email").status_code == 401


def test_script_de_mostrar_senha_abre_sem_login(cliente):
    """As telas de login e cadastro carregam este script antes de haver sessão."""
    c, _ = cliente
    r = c.get("/senha.js")
    assert r.status_code == 200 and "ver-senha" in r.text
