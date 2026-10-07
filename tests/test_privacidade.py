"""Termos e privacidade"""

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def cliente(tmp_path, monkeypatch):
    monkeypatch.setenv("AXIS_DADOS", str(tmp_path))
    monkeypatch.setenv("AXIS_SEGREDO", "segredo-de-teste")
    import importlib

    from app import main
    importlib.reload(main)
    return TestClient(main.app)


def test_abre_sem_login(cliente, monkeypatch):
    monkeypatch.setenv("AXIS_CONTATO", "contato@exemplo.com")
    r = cliente.get("/privacidade")
    assert r.status_code == 200
    assert "contato@exemplo.com" in r.text
    assert "{{CONTATO}}" not in r.text


def test_sem_contato_a_falta_aparece(cliente, monkeypatch):
    monkeypatch.delenv("AXIS_CONTATO", raising=False)
    assert "contato ainda não definido" in cliente.get("/privacidade").text


def test_contato_e_escapado(cliente, monkeypatch):
    monkeypatch.setenv("AXIS_CONTATO", "<script>x</script>")
    assert "<script>x</script>" not in cliente.get("/privacidade").text


def test_sessao_informa_modo_dev(cliente, monkeypatch):
    monkeypatch.delenv("AXIS_SMTP_HOST", raising=False)
    assert cliente.get("/api/sessao").json()["email_modo_dev"] is True
