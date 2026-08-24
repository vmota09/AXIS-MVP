"""Leitura do `.env` e diagnóstico da camada de visão."""

import os

import pytest

from app import config


@pytest.fixture
def ambiente_limpo(monkeypatch):
    """Isola as variáveis que os testes mexem, para não vazar entre eles."""
    for nome in ("GEMINI_API_KEY", "AXIS_VLM_MODELO", "AXIS_TESTE_X"):
        monkeypatch.delenv(nome, raising=False)
    return monkeypatch


def test_arquivo_ausente_nao_e_erro(tmp_path):
    assert config.carregar_env(tmp_path / "nao_existe.env") == []


def test_le_pares_simples(tmp_path, ambiente_limpo):
    env = tmp_path / ".env"
    env.write_text("AXIS_TESTE_X=valor\n", encoding="utf-8")
    assert config.carregar_env(env) == ["AXIS_TESTE_X"]
    assert os.environ["AXIS_TESTE_X"] == "valor"


def test_ignora_comentario_linha_vazia_e_lixo(tmp_path, ambiente_limpo):
    env = tmp_path / ".env"
    env.write_text("# comentário\n\nsem_igual\nAXIS_TESTE_X=ok\n", encoding="utf-8")
    assert config.carregar_env(env) == ["AXIS_TESTE_X"]


def test_tolera_export_e_aspas(tmp_path, ambiente_limpo):
    env = tmp_path / ".env"
    env.write_text('export AXIS_TESTE_X="com aspas"\n', encoding="utf-8")
    config.carregar_env(env)
    assert os.environ["AXIS_TESTE_X"] == "com aspas"


def test_ambiente_vence_o_arquivo(tmp_path, ambiente_limpo):
    """Regra crítica: em produção a chave vem do painel do serviço, e um
    `.env` esquecido na imagem não pode sequestrar a configuração."""
    ambiente_limpo.setenv("AXIS_TESTE_X", "do ambiente")
    env = tmp_path / ".env"
    env.write_text("AXIS_TESTE_X=do arquivo\n", encoding="utf-8")
    assert config.carregar_env(env) == []
    assert os.environ["AXIS_TESTE_X"] == "do ambiente"


def test_chave_gemini_ausente(ambiente_limpo):
    assert config.chave_gemini() is None


def test_chave_gemini_vazia_conta_como_ausente(ambiente_limpo):
    """`GEMINI_API_KEY=` no .env não pode passar por chave configurada."""
    ambiente_limpo.setenv("GEMINI_API_KEY", "")
    assert config.chave_gemini() is None


def test_estado_visao_nunca_devolve_a_chave(ambiente_limpo):
    """`/api/versao` é público. Nenhum pedaço da credencial pode sair ali."""
    ambiente_limpo.setenv("GEMINI_API_KEY", "chave-secreta-de-teste-123")
    estado = config.estado_visao()
    assert estado["configurada"] is True
    assert "chave-secreta-de-teste-123" not in str(estado)
    assert not any("chave" in str(v).lower() for v in estado.values()
                   if isinstance(v, str) and "secreta" in str(v))


def test_estado_visao_reporta_modelo_padrao(ambiente_limpo):
    assert estado_modelo() == "gemini-3.5-flash-lite"


def estado_modelo() -> str:
    return config.estado_visao()["modelo"]
