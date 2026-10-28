"""Envio de e-mail por SMTP (Gmail, a partir do Render)."""

import smtplib

import pytest

from app import email_envio


class ServidorFalso:
    """Imita smtplib.SMTP / SMTP_SSL e registra o que aconteceu."""
    enviados = []
    tentativas = []
    falhar_em = set()       # portas que derrubam a conexão
    senha_recebida = None

    def __init__(self, host, porta, context=None, timeout=None):
        ServidorFalso.tentativas.append(porta)
        if porta in ServidorFalso.falhar_em:
            raise smtplib.SMTPServerDisconnected("Connection unexpectedly closed")

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def ehlo(self):
        pass

    def starttls(self, context=None):
        pass

    def login(self, usuario, senha):
        ServidorFalso.senha_recebida = senha

    def send_message(self, msg):
        ServidorFalso.enviados.append(msg)


@pytest.fixture
def smtp(monkeypatch):
    ServidorFalso.enviados, ServidorFalso.tentativas = [], []
    ServidorFalso.falhar_em = set()
    monkeypatch.setattr(smtplib, "SMTP", ServidorFalso)
    monkeypatch.setattr(smtplib, "SMTP_SSL", ServidorFalso)
    monkeypatch.setenv("AXIS_SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setenv("AXIS_SMTP_USUARIO", "axis@gmail.com")
    monkeypatch.setenv("AXIS_SMTP_SENHA", "abcd efgh ijkl mnop")
    monkeypatch.delenv("AXIS_SMTP_PORTA", raising=False)
    return ServidorFalso


def test_remetente_com_nome_nao_vira_endereco_duplicado(smtp, monkeypatch):
    """`AXIS <x@gmail.com>` virava `AXIS <AXIS <x@gmail.com>>`, endereço inválido."""
    monkeypatch.setenv("AXIS_SMTP_DE", "AXIS <axis@gmail.com>")
    assert email_envio.enviar("ana@exemplo.com", "oi", "texto")
    assert smtp.enviados[0]["From"] == "AXIS <axis@gmail.com>"


def test_remetente_so_com_endereco(smtp, monkeypatch):
    monkeypatch.setenv("AXIS_SMTP_DE", "axis@gmail.com")
    email_envio.enviar("ana@exemplo.com", "oi", "texto")
    assert smtp.enviados[0]["From"] == "AXIS <axis@gmail.com>"


def test_senha_de_app_colada_com_espacos(smtp):
    email_envio.enviar("ana@exemplo.com", "oi", "texto")
    assert smtp.senha_recebida == "abcdefghijklmnop"


def test_se_a_587_cair_tenta_a_465(smtp):
    smtp.falhar_em = {587}
    assert email_envio.enviar("ana@exemplo.com", "oi", "texto") is True
    assert smtp.tentativas == [587, 465]


def test_se_as_duas_caem_o_fluxo_segue_sem_excecao(smtp, capsys):
    smtp.falhar_em = {587, 465}
    assert email_envio.enviar("ana@exemplo.com", "oi", "texto") is False
    assert "AVISO" in capsys.readouterr().err


def test_envio_bem_sucedido_deixa_rastro_no_log(smtp, capsys):
    """Sem isso, "nenhum log" não distinguia e-mail enviado de pedido ignorado."""
    email_envio.enviar("vitoria@gmail.com", "oi", "texto")
    err = capsys.readouterr().err
    assert "E-mail enviado para vi***@gmail.com" in err
    assert "vitoria@gmail.com" not in err


def test_diagnostico_mostra_onde_quebra_sem_expor_senha(smtp):
    smtp.falhar_em = {587}
    r = email_envio.diagnosticar()
    assert r["portas"][587]["ok"] is False
    assert "SMTPServerDisconnected" in r["portas"][587]["erro"]
    assert r["portas"][465] == {"ok": True, "etapas": ["conectou com TLS", "login ok"]}
    assert r["senha_tamanho"] == 16
    assert "abcd" not in str(r)
