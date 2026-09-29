"""
Login mínimo: senha, sessão assinada e a porta que bloqueia o resto.
"""

import time

import pytest

from app import contas


@pytest.fixture(autouse=True)
def segredo_fixo(monkeypatch):
    monkeypatch.setenv("AXIS_SEGREDO", "segredo-de-teste")


# --- senha -----------------------------------------------------------------

def test_hash_nao_contem_a_senha():
    guardado = contas.criar_hash("abacaxi-com-hortela")
    assert "abacaxi" not in guardado
    assert guardado.startswith("scrypt$")


def test_senha_confere():
    guardado = contas.criar_hash("abacaxi-com-hortela")
    assert contas.senha_confere("abacaxi-com-hortela", guardado)
    assert not contas.senha_confere("abacaxi-com-hortelã", guardado)
    assert not contas.senha_confere("", guardado)


def test_mesma_senha_gera_hashes_diferentes():
    """Sal por usuário: dois usuários com a mesma senha não se denunciam."""
    assert contas.criar_hash("mesma-senha") != contas.criar_hash("mesma-senha")


@pytest.mark.parametrize("guardado", ["", "lixo", "scrypt$1$2", None,
                                      "md5$1$8$1$aa$bb"])
def test_hash_estragado_nao_estoura(guardado):
    assert contas.senha_confere("x", guardado) is False


# --- sessão ----------------------------------------------------------------

def test_ida_e_volta_da_sessao():
    assert contas.usuario_da_sessao(contas.criar_sessao("vitoria")) == "vitoria"


def test_cookie_adulterado_e_recusado():
    cookie = contas.criar_sessao("vitoria")
    corpo, assinatura = cookie.rsplit(".", 1)
    assert contas.usuario_da_sessao(corpo + ".AAAA" + assinatura[4:]) is None


def test_cookie_de_outro_segredo_e_recusado(monkeypatch):
    cookie = contas.criar_sessao("vitoria")
    monkeypatch.setenv("AXIS_SEGREDO", "outro-segredo")
    assert contas.usuario_da_sessao(cookie) is None


def test_sessao_vencida_e_recusada(monkeypatch):
    monkeypatch.setattr(contas, "DURACAO_SESSAO", -1)
    assert contas.usuario_da_sessao(contas.criar_sessao("vitoria")) is None


@pytest.mark.parametrize("cookie", [None, "", "semponto", "a.b", "...",
                                    "x" * 500])
def test_cookie_estragado_e_visitante_deslogado_nao_erro(cookie):
    assert contas.usuario_da_sessao(cookie) is None
