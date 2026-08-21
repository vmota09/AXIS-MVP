"""
Testes da camada de persistência.

O que estes testes protegem: em disco efêmero (Render free), o banco é a
primeira coisa que se perde. A escolha entre SQLite e Postgres precisa ser
previsível, e uma DATABASE_URL quebrada não pode derrubar a auditoria em campo.

O caminho Postgres real só roda se AXIS_TESTE_POSTGRES apontar para um banco
de verdade — a equipe não precisa de Postgres instalado para rodar `pytest`.
"""

import json
import os

import pytest

from app import banco, rules


# A ausência de DATABASE_URL é garantida pelo conftest.py, para a suíte toda.


@pytest.fixture
def bd(tmp_path):
    return banco.abrir(tmp_path / "axis.db")


def auditoria(local="Padaria do Zé", inclinacao=6.0):
    medicoes = {"local": local, "rampa_inclinacao_pct": inclinacao,
                "porta_vao_livre_m": 0.9}
    return medicoes, rules.auditar(medicoes)


# ---------------------------------------------------------------------------
# 1. Escolha do motor: DATABASE_URL manda
# ---------------------------------------------------------------------------

def test_sem_database_url_usa_sqlite(bd):
    assert bd.motor == "sqlite"


def test_database_url_vazia_e_ignorada(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", "   ")
    assert banco.abrir(tmp_path / "axis.db").motor == "sqlite"


def test_postgres_inacessivel_cai_para_sqlite(monkeypatch, tmp_path, capsys):
    # Porta fechada de propósito: simula o Postgres gratuito fora do ar.
    monkeypatch.setenv("DATABASE_URL",
                       "postgresql://ninguem@127.0.0.1:1/nada?connect_timeout=1")
    bd = banco.abrir(tmp_path / "axis.db")
    assert bd.motor == "sqlite"
    assert "AVISO" in capsys.readouterr().err
    # E continua gravando: perder o histórico é ruim, perder a auditoria do
    # dia é pior.
    medicoes, resultado = auditoria()
    bd.salvar("abc", medicoes, resultado)
    assert bd.contar() == 1


@pytest.mark.parametrize("bruta,esperada", [
    # Vários provedores gratuitos ainda emitem o esquema antigo "postgres://".
    ("postgres://u:s@h/db", "postgresql://u:s@h/db"),
    ("postgresql://u:s@h/db", "postgresql://u:s@h/db"),
    ("POSTGRES://u:s@h/db", "postgresql://u:s@h/db"),
    # A string do Neon vem com parâmetros na query. Mexer neles quebraria o
    # TLS, que o Neon exige — a URL tem que passar intacta do "?" em diante.
    ("postgresql://u:s@ep-x-pooler.sa-east-1.aws.neon.tech/neondb"
     "?sslmode=require&channel_binding=require",
     "postgresql://u:s@ep-x-pooler.sa-east-1.aws.neon.tech/neondb"
     "?sslmode=require&channel_binding=require"),
    ("  postgres://u:s@h/db?sslmode=require  ",
     "postgresql://u:s@h/db?sslmode=require"),
])
def test_normaliza_esquema_da_url(bruta, esperada):
    assert banco._normalizar_url(bruta) == esperada


# ---------------------------------------------------------------------------
# 2. Ida e volta dos dados
# ---------------------------------------------------------------------------

def test_banco_novo_esta_vazio(bd):
    assert bd.contar() == 0
    assert bd.listar() == []
    assert bd.todas() == []


def test_salvar_e_listar(bd):
    medicoes, resultado = auditoria()
    bd.salvar("id1", medicoes, resultado)

    linhas = bd.listar()
    assert len(linhas) == 1
    assert linhas[0]["id"] == "id1"
    assert linhas[0]["local"] == "Padaria do Zé"
    assert linhas[0]["classificacao"] == resultado["classificacao"]
    assert linhas[0]["indice"] == pytest.approx(resultado["indice_conformidade"])


def test_todas_devolve_o_conteudo_completo(bd):
    medicoes, resultado = auditoria()
    bd.salvar("id1", medicoes, resultado)

    completa = bd.todas()[0]
    # É daqui que sai o backup: sem os dicionários inteiros não dá para
    # regenerar o laudo depois de um restart.
    assert completa["medicoes"] == medicoes
    assert completa["resultado"]["resultados"] == resultado["resultados"]
    assert completa["criado_em"]


def test_acentuacao_sobrevive(bd):
    medicoes, resultado = auditoria(local="Açaí & Cia — Ilhéus")
    bd.salvar("id1", medicoes, resultado)
    assert bd.todas()[0]["local"] == "Açaí & Cia — Ilhéus"


def test_listagem_mais_recente_primeiro(bd):
    for i in range(3):
        medicoes, resultado = auditoria(local=f"Local {i}")
        bd.salvar(f"id{i}", medicoes, resultado,
                  criado_em=f"2026-08-0{i + 1}T10:00:00")
    assert [l["local"] for l in bd.listar()] == ["Local 2", "Local 1", "Local 0"]


def test_limite_da_listagem(bd):
    for i in range(5):
        medicoes, resultado = auditoria()
        bd.salvar(f"id{i}", medicoes, resultado)
    assert len(bd.listar(limite=2)) == 2
    assert bd.contar() == 5


def test_dados_persistem_entre_conexoes(tmp_path):
    caminho = tmp_path / "axis.db"
    medicoes, resultado = auditoria()
    banco.abrir(caminho).salvar("id1", medicoes, resultado)
    # Reabrir simula o processo reiniciando com o mesmo disco.
    assert banco.abrir(caminho).contar() == 1


def test_id_repetido_atualiza_em_vez_de_quebrar(bd):
    medicoes, resultado = auditoria(local="Antes")
    bd.salvar("id1", medicoes, resultado)
    medicoes, resultado = auditoria(local="Depois")
    bd.salvar("id1", medicoes, resultado)
    assert bd.contar() == 1
    assert bd.listar()[0]["local"] == "Depois"


def test_json_gravado_e_valido(bd, tmp_path):
    medicoes, resultado = auditoria()
    bd.salvar("id1", medicoes, resultado)
    json.dumps(bd.todas())  # tem que continuar serializável ao sair do banco


# ---------------------------------------------------------------------------
# 3. Postgres de verdade (opcional)
#    AXIS_TESTE_POSTGRES=postgresql://... pytest
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not os.getenv("AXIS_TESTE_POSTGRES"),
                    reason="defina AXIS_TESTE_POSTGRES para testar o Postgres")
def test_postgres_ida_e_volta(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", os.environ["AXIS_TESTE_POSTGRES"])
    bd = banco.abrir(tmp_path / "nao_deve_ser_usado.db")
    assert bd.motor == "postgres"

    bd.limpar()
    medicoes, resultado = auditoria(local="Café do Porto — açaí")
    bd.salvar("pg1", medicoes, resultado)

    assert bd.contar() == 1
    assert bd.listar()[0]["local"] == "Café do Porto — açaí"
    assert bd.listar()[0]["indice"] == pytest.approx(resultado["indice_conformidade"])
    completa = bd.todas()[0]
    assert completa["medicoes"] == medicoes
    assert completa["resultado"]["resultados"] == resultado["resultados"]

    bd.salvar("pg1", *auditoria(local="Atualizado"))
    assert bd.contar() == 1
    assert bd.listar()[0]["local"] == "Atualizado"


# ---------------------------------------------------------------------------
# Migração — bancos criados antes da responsabilidade técnica
# ---------------------------------------------------------------------------

def test_banco_antigo_ganha_a_coluna_de_responsavel(tmp_path):
    """O banco que já está no celular do auditor é o banco antigo.

    Sem a migração, abrir a versão nova sobre um arquivo existente quebraria
    no primeiro INSERT — em campo, com a foto já tirada.
    """
    import sqlite3
    arquivo = tmp_path / "antigo.db"
    with sqlite3.connect(arquivo) as con:
        con.execute("""CREATE TABLE auditorias (
            id TEXT PRIMARY KEY, criado_em TEXT NOT NULL, local TEXT,
            auditor TEXT, indice REAL, classificacao TEXT,
            medicoes_json TEXT, resultado_json TEXT)""")

    bd = banco.Banco("sqlite", caminho=arquivo).iniciar()

    with sqlite3.connect(arquivo) as con:
        colunas = {c[1] for c in con.execute(
            "PRAGMA table_info(auditorias)").fetchall()}
    assert "responsavel" in colunas

    # e continua sendo possível gravar e ler
    bd.salvar("abc123", {"local": "X"}, {
        "local": "X", "auditor": None, "indice_conformidade": 50.0,
        "classificacao": "PARCIALMENTE CONFORME",
        "responsavel_tecnico": {"completo": False},
    })
    assert bd.contar() == 1


def test_responsavel_completo_vai_para_a_coluna(tmp_path):
    bd = banco.Banco("sqlite", caminho=tmp_path / "novo.db").iniciar()
    bd.salvar("def456", {}, {
        "local": "Y", "auditor": "Coleta", "indice_conformidade": 80.0,
        "classificacao": "CONFORME",
        "responsavel_tecnico": {
            "completo": True, "nome": "Marcos Vitalis", "conselho": "CAU",
            "registro": "A123456-7", "documento": "RRT",
            "numero_documento": "RRT-987654",
        },
    })
    registro = bd.listar()[0]
    assert "Marcos Vitalis" in registro["responsavel"]
    assert "RRT-987654" in registro["responsavel"]


def test_responsavel_incompleto_nao_vira_texto_no_banco(tmp_path):
    """Meia declaração não pode aparecer na listagem como se houvesse RT."""
    bd = banco.Banco("sqlite", caminho=tmp_path / "novo2.db").iniciar()
    bd.salvar("ghi789", {}, {
        "local": "Z", "auditor": None, "indice_conformidade": 10.0,
        "classificacao": "NÃO CONFORME",
        "responsavel_tecnico": {"completo": False, "nome": "Fulano"},
    })
    assert bd.listar()[0]["responsavel"] == ""
