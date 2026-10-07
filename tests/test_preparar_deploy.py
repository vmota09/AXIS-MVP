"""Arranque do contêiner publicado (`ferramentas/preparar_deploy.py`)."""

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ferramentas"))


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    monkeypatch.setenv("AXIS_DADOS", str(tmp_path))
    monkeypatch.setenv("AXIS_SEGREDO", "segredo-de-teste")
    monkeypatch.setenv("AXIS_USUARIO_INICIAL", "dono@exemplo.com")
    monkeypatch.setenv("AXIS_SENHA_INICIAL", "senha-inicial-123")
    from app import main
    importlib.reload(main)
    import preparar_deploy
    return preparar_deploy, main


def test_conta_inicial_nasce_verificada(ambiente):
    preparar_deploy, main = ambiente
    assert preparar_deploy.main() == 0
    assert main.BD.usuario("dono@exemplo.com")["email_verificado"] is True


def test_conta_inicial_consegue_entrar(ambiente):
    from fastapi.testclient import TestClient
    preparar_deploy, main = ambiente
    preparar_deploy.main()
    r = TestClient(main.app).post("/api/login", data={
        "usuario": "dono@exemplo.com", "senha": "senha-inicial-123"})
    assert r.status_code == 200


def test_sem_segredo_nao_sobe(ambiente, monkeypatch):
    preparar_deploy, _ = ambiente
    monkeypatch.setenv("AXIS_SEGREDO", "")
    assert preparar_deploy.main() == 1


def test_avisa_quando_o_email_esta_em_modo_dev(ambiente, monkeypatch, capsys):
    preparar_deploy, _ = ambiente
    monkeypatch.delenv("AXIS_SMTP_HOST", raising=False)
    preparar_deploy.main()
    assert "MODO DEV" in capsys.readouterr().err
