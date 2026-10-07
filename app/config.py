"""Configuração por variável de ambiente, com leitura opcional de um `.env`."""

import os
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


def carregar_env(caminho: Path | str | None = None) -> list[str]:
    """Lê um arquivo `.env` e exporta o que ainda não estiver no ambiente."""
    arquivo = Path(caminho) if caminho else BASE / ".env"
    if not arquivo.is_file():
        return []

    definidas = []
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#"):
            continue
        if linha.startswith("export "):          # tolera o formato de shell
            linha = linha[len("export "):].lstrip()
        if "=" not in linha:
            continue
        nome, _, valor = linha.partition("=")
        nome = nome.strip()
        valor = valor.strip().strip('"').strip("'")
        if not nome or nome in os.environ:       # ambiente vence o arquivo
            continue
        os.environ[nome] = valor
        definidas.append(nome)
    return definidas


def chave_gemini() -> str | None:
    """A chave da API do Gemini, ou None se não estiver configurada."""
    return os.getenv("GEMINI_API_KEY") or None


def estado_visao() -> dict:
    """Diagnóstico da camada de visão, seguro para expor em endpoint público."""
    return {
        "configurada": chave_gemini() is not None,
        "modelo": os.getenv("AXIS_VLM_MODELO", "gemini-3.5-flash-lite"),
    }
