"""Fluxo completo de conta pela API"""

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def cliente(tmp_path, monkeypatch):
    monkeypatch.setenv("AXIS_DADOS", str(tmp_path))
    monkeypatch.setenv("AXIS_SEGREDO", "segredo-de-teste")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    # Garante MODO DEV: sem host SMTP, o link volta na resposta da API.
    for v in ("AXIS_SMTP_HOST", "AXIS_URL_BASE"):
        monkeypatch.delenv(v, raising=False)
    import importlib

    from app import main
    importlib.reload(main)
    return TestClient(main.app), main


def _token_do_link(link: str) -> str:
    from urllib.parse import urlparse, parse_qs
    return parse_qs(urlparse(link).query)["token"][0]


def _cadastrar(c, email="ana@exemplo.com", senha="senha-de-teste-123",
               nome="Ana", org=""):
    return c.post("/api/cadastrar", data={
        "email": email, "senha": senha, "nome": nome, "organizacao": org})


# --- cadastro --------------------------------------------------------------

def test_cadastro_devolve_link_em_modo_dev(cliente):
    c, _ = cliente
    r = _cadastrar(c)
    assert r.status_code == 200
    assert r.json().get("modo_dev") is True
    assert "/verificar?token=" in r.json()["link"]


def test_cadastro_guarda_organizacao_opcional(cliente):
    c, main = cliente
    _cadastrar(c, org="Escritório Vitalis")
    assert main.BD.usuario("ana@exemplo.com")["organizacao"] == "Escritório Vitalis"


def test_cadastro_sem_organizacao_fica_nulo(cliente):
    c, main = cliente
    _cadastrar(c, org="")
    assert main.BD.usuario("ana@exemplo.com")["organizacao"] is None


def test_cadastro_recusa_email_invalido(cliente):
    c, _ = cliente
    r = _cadastrar(c, email="naoehemail")
    assert r.status_code == 400


def test_cadastro_recusa_senha_curta(cliente):
    c, _ = cliente
    r = _cadastrar(c, senha="123")
    assert r.status_code == 400


def test_cadastro_de_email_existente_nao_vaza(cliente):
    """Resposta igual para e-mail novo e já cadastrado — não confirma a conta."""
    c, main = cliente
    _cadastrar(c)
    main.BD.marcar_verificado("ana@exemplo.com")
    a = _cadastrar(c)  # já existe e verificado
    b = _cadastrar(c, email="outra@exemplo.com")
    assert a.status_code == b.status_code == 200
    assert "mensagem" in a.json()


# --- verificação e login ---------------------------------------------------

def test_login_barrado_ate_verificar(cliente):
    c, _ = cliente
    _cadastrar(c)
    r = c.post("/api/login", data={"usuario": "ana@exemplo.com",
                                   "senha": "senha-de-teste-123"})
    assert r.status_code == 403
    assert r.json().get("email_nao_verificado") is True


def test_fluxo_completo_cadastro_verifica_entra(cliente):
    c, _ = cliente
    link = _cadastrar(c).json()["link"]
    token = _token_do_link(link)

    v = c.post("/api/verificar", data={"token": token})
    assert v.status_code == 200

    r = c.post("/api/login", data={"usuario": "ana@exemplo.com",
                                   "senha": "senha-de-teste-123"})
    assert r.status_code == 200
    assert c.get("/api/sessao").json()["usuario"] == "ana@exemplo.com"


def test_verificar_token_invalido(cliente):
    c, _ = cliente
    assert c.post("/api/verificar", data={"token": "lixo"}).status_code == 400


def test_email_e_case_insensitive_no_login(cliente):
    c, _ = cliente
    link = _cadastrar(c, email="Ana@Exemplo.com").json()["link"]
    c.post("/api/verificar", data={"token": _token_do_link(link)})
    r = c.post("/api/login", data={"usuario": "ANA@exemplo.COM",
                                   "senha": "senha-de-teste-123"})
    assert r.status_code == 200


# --- recuperação e redefinição de senha ------------------------------------

def _conta_verificada(c):
    link = _cadastrar(c).json()["link"]
    c.post("/api/verificar", data={"token": _token_do_link(link)})


def test_recuperar_nao_vaza_existencia(cliente):
    c, _ = cliente
    _conta_verificada(c)
    a = c.post("/api/recuperar", data={"email": "ana@exemplo.com"})
    b = c.post("/api/recuperar", data={"email": "ninguem@exemplo.com"})
    assert a.status_code == b.status_code == 200
    assert a.json()["mensagem"] == b.json()["mensagem"]
    # só a conta real recebe link (em modo dev, na resposta)
    assert "link" in a.json() and "link" not in b.json()


def test_recuperar_nao_emite_para_conta_nao_verificada(cliente):
    c, _ = cliente
    _cadastrar(c)  # existe, mas nunca verificou
    r = c.post("/api/recuperar", data={"email": "ana@exemplo.com"})
    assert r.status_code == 200 and "link" not in r.json()


def test_redefinir_troca_a_senha(cliente):
    c, _ = cliente
    _conta_verificada(c)
    link = c.post("/api/recuperar",
                  data={"email": "ana@exemplo.com"}).json()["link"]
    token = _token_do_link(link)

    r = c.post("/api/redefinir", data={"token": token, "senha": "nova-senha-999"})
    assert r.status_code == 200

    assert c.post("/api/login", data={"usuario": "ana@exemplo.com",
                                      "senha": "senha-de-teste-123"}).status_code == 401
    assert c.post("/api/login", data={"usuario": "ana@exemplo.com",
                                      "senha": "nova-senha-999"}).status_code == 200


def test_link_de_reset_e_de_uso_unico(cliente):
    c, _ = cliente
    _conta_verificada(c)
    link = c.post("/api/recuperar",
                  data={"email": "ana@exemplo.com"}).json()["link"]
    token = _token_do_link(link)
    c.post("/api/redefinir", data={"token": token, "senha": "nova-senha-999"})
    # segundo uso do mesmo link falha — a senha (e o nonce) já mudou
    r2 = c.post("/api/redefinir", data={"token": token, "senha": "outra-ainda-888"})
    assert r2.status_code == 400


def test_redefinir_recusa_senha_curta(cliente):
    c, _ = cliente
    _conta_verificada(c)
    link = c.post("/api/recuperar",
                  data={"email": "ana@exemplo.com"}).json()["link"]
    r = c.post("/api/redefinir",
               data={"token": _token_do_link(link), "senha": "123"})
    assert r.status_code == 400


# --- perfil ----------------------------------------------------------------

@pytest.fixture
def logado(cliente):
    c, main = cliente
    _conta_verificada(c)
    c.post("/api/login", data={"usuario": "ana@exemplo.com",
                               "senha": "senha-de-teste-123"})
    return c, main


def test_perfil_exige_sessao(cliente):
    c, _ = cliente
    assert c.get("/api/perfil").status_code == 401
    assert c.put("/api/perfil", data={"nome": "X"}).status_code == 401


def test_perfil_edita_nome_e_organizacao(logado):
    c, _ = logado
    r = c.put("/api/perfil", data={"nome": "Ana Souza",
                                   "organizacao": "APAE BC"})
    assert r.status_code == 200
    p = c.get("/api/perfil").json()
    assert p["nome"] == "Ana Souza"
    assert p["organizacao"] == "APAE BC"


def test_perfil_limpa_organizacao_com_vazio(logado):
    c, _ = logado
    c.put("/api/perfil", data={"nome": "Ana", "organizacao": "APAE"})
    c.put("/api/perfil", data={"nome": "Ana", "organizacao": ""})
    assert c.get("/api/perfil").json()["organizacao"] is None


def test_paginas_de_conta_abrem_sem_sessao(cliente):
    c, _ = cliente
    for rota in ("/cadastrar", "/recuperar", "/redefinir", "/verificar"):
        assert c.get(rota).status_code == 200


# --- troca de senha (logado) -----------------------------------------------

def test_trocar_senha_exige_sessao(cliente):
    c, _ = cliente
    r = c.post("/api/senha", data={"senha_atual": "x", "senha_nova": "novaaa123"})
    assert r.status_code == 401


def test_trocar_senha_confere_a_atual(logado):
    c, _ = logado
    r = c.post("/api/senha", data={"senha_atual": "errada",
                                   "senha_nova": "nova-senha-123"})
    assert r.status_code == 403


def test_trocar_senha_recusa_nova_curta(logado):
    c, _ = logado
    r = c.post("/api/senha", data={"senha_atual": "senha-de-teste-123",
                                   "senha_nova": "123"})
    assert r.status_code == 400


def test_trocar_senha_funciona_e_mantem_verificacao(logado):
    c, main = logado
    r = c.post("/api/senha", data={"senha_atual": "senha-de-teste-123",
                                   "senha_nova": "nova-senha-123"})
    assert r.status_code == 200
    # a conta segue verificada — troca de senha não derruba o e-mail
    assert main.BD.usuario("ana@exemplo.com")["email_verificado"] is True
    # senha antiga não entra mais, nova entra
    c.post("/api/sair")
    assert c.post("/api/login", data={"usuario": "ana@exemplo.com",
                                      "senha": "senha-de-teste-123"}).status_code == 401
    assert c.post("/api/login", data={"usuario": "ana@exemplo.com",
                                      "senha": "nova-senha-123"}).status_code == 200


# --- recuperação sem e-mail configurado -------------------------------------

def test_sem_smtp_e_fora_do_modo_dev_o_link_de_redefinicao_nao_vaza(cliente, monkeypatch):
    """Sem isso, quem soubesse o e-mail de alguém trocava a senha dessa pessoa."""
    c, main = cliente
    from app import contas
    main.BD.criar_usuario("ana@exemplo.com", contas.criar_hash("senha-de-teste-123"),
                          verificado=True)
    monkeypatch.delenv("AXIS_MODO_DEV", raising=False)
    r = c.post("/api/recuperar", data={"email": "ana@exemplo.com"})
    assert r.status_code == 200
    assert "link" not in r.json()
    assert c.get("/api/sessao").json()["recuperacao_disponivel"] is False


def test_em_modo_dev_a_recuperacao_mostra_o_link(cliente, monkeypatch):
    c, main = cliente
    from app import contas
    main.BD.criar_usuario("ana@exemplo.com", contas.criar_hash("senha-de-teste-123"),
                          verificado=True)
    monkeypatch.setenv("AXIS_MODO_DEV", "1")
    assert "link" in c.post("/api/recuperar", data={"email": "ana@exemplo.com"}).json()
    assert c.get("/api/sessao").json()["recuperacao_disponivel"] is True


def test_cadastro_com_email_ja_confirmado_avisa_o_dono_por_email(cliente, monkeypatch):
    """Antes nada era enviado e a pessoa esperava um e-mail que não vinha."""
    c, main = cliente
    from app import contas, email_envio
    main.BD.criar_usuario("ana@exemplo.com", contas.criar_hash("senha-de-teste-123"),
                          verificado=True)
    enviados = []
    monkeypatch.setattr(email_envio, "enviar",
                        lambda destino, assunto, texto, html=None: enviados.append((destino, assunto)) or True)
    r = c.post("/api/cadastrar", data={"email": "ana@exemplo.com", "senha": "outra-senha-123"})
    assert r.status_code == 200
    assert "link" not in r.json()                     # resposta igual à de conta nova
    assert enviados and enviados[0][0] == "ana@exemplo.com"
    assert "já tem uma conta" in enviados[0][1]
    # e a senha antiga continua valendo
    assert main.BD.hash_do_usuario("ana@exemplo.com")
    assert c.post("/api/login", data={"usuario": "ana@exemplo.com",
                                      "senha": "senha-de-teste-123"}).status_code == 200
