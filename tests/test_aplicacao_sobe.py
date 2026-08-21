"""
A aplicação sobe sem DATABASE_URL?

Os testes de `test_banco.py` cobrem a camada de dados isoladamente. Este aqui
cobre a pergunta que interessa no deploy: importar `app.main` num processo
limpo funciona, e o resultado é SQLite com a tabela criada.

Roda em subprocesso de propósito. `app.main` faz trabalho no import — cria
pastas, abre o banco — e é exatamente esse trabalho que se quer testar. Num
mesmo processo, o `sys.modules` guardaria a primeira importação e o segundo
cenário testaria o estado do primeiro.
"""

import json
import os
import sqlite3
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent

# Tudo o que a aplicação precisa reportar sobre si mesma logo após subir.
SONDA = textwrap.dedent("""
    import json
    from app.main import app, BD, saude, listar, versao_em_execucao

    print("__AXIS__" + json.dumps({
        "motor": BD.motor,
        "saude": saude(),
        "banco_reportado": versao_em_execucao()["banco"],
        "historico": listar(),
        "rotas": sorted({r.path for r in app.routes}),
    }, default=str))
""")


def subir(tmp_path, **variaveis):
    """Sobe a aplicação num processo novo e devolve (relatorio, stderr)."""
    ambiente = {k: v for k, v in os.environ.items() if k != "DATABASE_URL"}
    ambiente["AXIS_DADOS"] = str(tmp_path / "dados")
    ambiente.update(variaveis)

    processo = subprocess.run(
        [sys.executable, "-c", SONDA], cwd=RAIZ, env=ambiente,
        capture_output=True, text=True, timeout=120)

    assert processo.returncode == 0, (
        f"a aplicação não subiu:\n{processo.stderr}")
    marca = [l for l in processo.stdout.splitlines() if l.startswith("__AXIS__")]
    assert marca, f"sonda não imprimiu nada:\n{processo.stdout}\n{processo.stderr}"
    return json.loads(marca[0].removeprefix("__AXIS__")), processo.stderr


# ---------------------------------------------------------------------------
# 1. Sem DATABASE_URL — o caminho padrão, local e no Render free
# ---------------------------------------------------------------------------

def test_sobe_sem_database_url(tmp_path):
    relatorio, _ = subir(tmp_path)
    assert relatorio["motor"] == "sqlite"
    assert relatorio["saude"]["status"] == "ok"
    assert relatorio["banco_reportado"] == "sqlite"


def test_sem_database_url_nao_reclama_no_log(tmp_path):
    # O aviso de fallback só deve aparecer quando alguém PEDIU Postgres e ele
    # falhou. Sem a variável, rodar em SQLite é o comportamento esperado.
    _, erros = subir(tmp_path)
    assert "AVISO" not in erros


def test_cria_o_arquivo_e_a_tabela_na_inicializacao(tmp_path):
    subir(tmp_path)
    arquivo = tmp_path / "dados" / "axis.db"
    assert arquivo.exists()

    with sqlite3.connect(arquivo) as con:
        tabelas = {t[0] for t in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        colunas = {c[1] for c in con.execute(
            "PRAGMA table_info(auditorias)").fetchall()}
    assert "auditorias" in tabelas
    assert {"id", "criado_em", "local", "auditor", "responsavel", "indice",
            "classificacao", "medicoes_json", "resultado_json"} == colunas


def test_banco_novo_responde_historico_vazio(tmp_path):
    relatorio, _ = subir(tmp_path)
    assert relatorio["historico"] == {"total": 0, "banco": "sqlite",
                                      "auditorias": []}


def test_todos_os_endpoints_registrados(tmp_path):
    relatorio, _ = subir(tmp_path)
    assert {"/api/saude", "/api/versao", "/api/auditar", "/api/auditorias",
            "/api/exportar/tudo", "/laudo/{id_}"} <= set(relatorio["rotas"])


def test_subir_duas_vezes_reaproveita_o_banco(tmp_path):
    # CREATE TABLE IF NOT EXISTS: o segundo boot não pode quebrar nem zerar
    # o que já estava lá.
    subir(tmp_path)
    relatorio, erros = subir(tmp_path)
    assert relatorio["motor"] == "sqlite"
    assert "AVISO" not in erros


# ---------------------------------------------------------------------------
# 2. Com DATABASE_URL — a aplicação continua subindo, dê no que der
# ---------------------------------------------------------------------------

def test_sobe_mesmo_com_database_url_quebrada(tmp_path):
    relatorio, erros = subir(
        tmp_path,
        DATABASE_URL="postgresql://ninguem@127.0.0.1:1/nada?connect_timeout=1")
    # Um Postgres fora do ar não pode impedir o auditor de trabalhar.
    assert relatorio["motor"] == "sqlite"
    assert relatorio["saude"]["status"] == "ok"
    assert "AVISO" in erros and "DATABASE_URL" in erros


@pytest.mark.skipif(not os.getenv("AXIS_TESTE_POSTGRES"),
                    reason="defina AXIS_TESTE_POSTGRES para testar o Postgres")
def test_sobe_em_postgres_quando_a_url_funciona(tmp_path):
    relatorio, erros = subir(tmp_path,
                             DATABASE_URL=os.environ["AXIS_TESTE_POSTGRES"])
    assert relatorio["motor"] == "postgres"
    assert relatorio["banco_reportado"] == "postgres"
    assert "AVISO" not in erros
