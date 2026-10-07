"""Limite de tentativas nas rotas abertas."""

import pytest
from fastapi.testclient import TestClient

from app import limite


class Relogio:
    def __init__(self):
        self.agora = 0.0

    def __call__(self):
        return self.agora


# --- o limitador em si -----------------------------------------------------

def test_permite_ate_o_maximo_e_recusa_o_seguinte():
    l = limite.Limitador(Relogio())
    assert all(l.permitir("k", 3, 60) for _ in range(3))
    assert l.permitir("k", 3, 60) is False


def test_janela_desliza():
    relogio = Relogio()
    l = limite.Limitador(relogio)
    for _ in range(3):
        l.permitir("k", 3, 60)
    relogio.agora = 61
    assert l.permitir("k", 3, 60) is True


def test_recusa_nao_conta_como_tentativa():
    """Senão quem insiste fica bloqueado para sempre, inclusive o dono."""
    relogio = Relogio()
    l = limite.Limitador(relogio)
    for _ in range(3):
        l.permitir("k", 3, 60)
    for _ in range(50):
        l.permitir("k", 3, 60)
    relogio.agora = 61
    assert l.permitir("k", 3, 60) is True


def test_chaves_sao_independentes():
    l = limite.Limitador(Relogio())
    for _ in range(3):
        l.permitir("a", 3, 60)
    assert l.permitir("b", 3, 60) is True


# --- IP atrás de proxy -----------------------------------------------------

class _Req:
    def __init__(self, xff=None, host="10.0.0.1"):
        self.headers = {"x-forwarded-for": xff} if xff else {}
        self.client = type("C", (), {"host": host})()


def test_ip_vem_do_fim_do_x_forwarded_for():
    """O começo da lista é o que o cliente mandou e pode ser forjado."""
    assert limite.ip_do_cliente(_Req("1.1.1.1, 200.1.2.3")) == "200.1.2.3"


def test_sem_proxy_usa_o_ip_da_conexao():
    assert limite.ip_do_cliente(_Req()) == "10.0.0.1"


# --- nas rotas -------------------------------------------------------------

@pytest.fixture
def cliente(tmp_path, monkeypatch):
    monkeypatch.setenv("AXIS_DADOS", str(tmp_path))
    monkeypatch.setenv("AXIS_SEGREDO", "segredo-de-teste")
    for v in ("AXIS_SMTP_HOST", "AXIS_URL_BASE"):
        monkeypatch.delenv(v, raising=False)
    import importlib

    from app import main
    importlib.reload(main)
    return TestClient(main.app), main


def test_login_bloqueia_forca_bruta_numa_conta(cliente):
    c, main = cliente
    maximo, _ = main.LIMITES["login_email"]
    for _ in range(maximo):
        r = c.post("/api/login", data={"usuario": "ana@exemplo.com",
                                       "senha": "errada-123"})
        assert r.status_code == 401
    r = c.post("/api/login", data={"usuario": "ana@exemplo.com",
                                   "senha": "errada-123"})
    assert r.status_code == 429


def test_cadastro_em_massa_e_barrado(cliente):
    c, main = cliente
    maximo, _ = main.LIMITES["cadastro_ip"]
    for i in range(maximo):
        assert c.post("/api/cadastrar", data={
            "email": f"x{i}@exemplo.com", "senha": "senha-123456"}).status_code == 200
    assert c.post("/api/cadastrar", data={
        "email": "outro@exemplo.com", "senha": "senha-123456"}).status_code == 429


def test_recuperar_por_email_recusa_em_silencio(cliente):
    """Um 429 por e-mail revelaria que aquela conta existe."""
    c, main = cliente
    from app import contas
    main.BD.criar_usuario("ana@exemplo.com", contas.criar_hash("senha-123456"),
                          verificado=True)
    maximo, _ = main.LIMITES["recuperar_email"]
    respostas = [c.post("/api/recuperar", data={"email": "ana@exemplo.com"})
                 for _ in range(maximo + 1)]
    assert all(r.status_code == 200 for r in respostas)
    assert "link" in respostas[0].json()          # modo dev: link devolvido
    assert "link" not in respostas[-1].json()     # passou do limite: nada sai
