"""
Identificador por e-mail e tokens assinados de verificação/redefinição.

Mesma doutrina do resto do login: nada é guardado no banco, tudo é assinado
com AXIS_SEGREDO e expira sozinho. Estes testes travam as garantias que a
segurança do fluxo depende — token só vale para a finalidade certa, reset é
de uso único, tudo cai para inválido em vez de estourar.
"""

import pytest

from app import contas


@pytest.fixture(autouse=True)
def segredo_fixo(monkeypatch):
    monkeypatch.setenv("AXIS_SEGREDO", "segredo-de-teste")


# --- e-mail como identificador ---------------------------------------------

@pytest.mark.parametrize("bruto,esperado", [
    ("Ana@Exemplo.COM", "ana@exemplo.com"),
    ("  vitoria@x.com ", "vitoria@x.com"),
    ("nome+tag@sub.dominio.br", "nome+tag@sub.dominio.br"),
])
def test_email_normaliza(bruto, esperado):
    assert contas.normalizar_email(bruto) == esperado


@pytest.mark.parametrize("ruim", [
    "", "  ", "semarroba", "a@b", "a@@b.com", "a b@x.com", None, 123,
    "x@" + "a" * 300 + ".com",
])
def test_email_invalido_vira_none(ruim):
    assert contas.normalizar_email(ruim) is None


# --- token de verificação --------------------------------------------------

def test_verificacao_ida_e_volta():
    t = contas.token_verificacao("ana@x.com")
    assert contas.email_de_verificacao(t) == "ana@x.com"


def test_verificacao_vencida(monkeypatch):
    monkeypatch.setattr(contas, "DURACAO_VERIFICACAO", -1)
    t = contas.token_verificacao("ana@x.com")
    assert contas.email_de_verificacao(t) is None


def test_verificacao_de_outro_segredo(monkeypatch):
    t = contas.token_verificacao("ana@x.com")
    monkeypatch.setenv("AXIS_SEGREDO", "outro")
    assert contas.email_de_verificacao(t) is None


def test_token_de_verificacao_nao_serve_para_reset():
    """Finalidades não se misturam: um link de verificação não redefine senha."""
    t = contas.token_verificacao("ana@x.com")
    assert contas.email_de_redefinicao(t, "qualquer") is None


@pytest.mark.parametrize("lixo", [None, "", "semponto", "a.b", "x" * 400])
def test_token_estragado_nao_estoura(lixo):
    assert contas.email_de_verificacao(lixo) is None


# --- token de redefinição (uso único via nonce da senha) -------------------

def test_reset_ida_e_volta():
    h = contas.criar_hash("senha-atual-123")
    t = contas.token_redefinicao("ana@x.com", h)
    assert contas.email_de_redefinicao(t, h) == "ana@x.com"


def test_reset_de_uso_unico():
    """Trocada a senha, o hash muda e o token de reset emitido antes morre."""
    h1 = contas.criar_hash("senha-atual-123")
    t = contas.token_redefinicao("ana@x.com", h1)
    h2 = contas.criar_hash("senha-nova-456")     # senha redefinida
    assert contas.email_de_redefinicao(t, h2) is None


def test_reset_vencido(monkeypatch):
    h = contas.criar_hash("senha-atual-123")
    monkeypatch.setattr(contas, "DURACAO_REDEFINICAO", -1)
    t = contas.token_redefinicao("ana@x.com", h)
    assert contas.email_de_redefinicao(t, h) is None


def test_token_de_reset_nao_serve_para_verificacao():
    h = contas.criar_hash("senha-atual-123")
    t = contas.token_redefinicao("ana@x.com", h)
    assert contas.email_de_verificacao(t) is None
