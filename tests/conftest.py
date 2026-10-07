"""Configuração comum da suíte."""

import pytest


@pytest.fixture(autouse=True)
def suite_sempre_em_sqlite(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)


@pytest.fixture(autouse=True)
def suite_ignora_o_env_local(monkeypatch):
    """O `.env` de quem roda os testes não entra na suíte."""
    monkeypatch.setenv("AXIS_SEM_ENV", "1")
