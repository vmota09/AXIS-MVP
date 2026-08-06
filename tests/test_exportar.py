"""
Testes da exportação completa.

O que estes testes protegem: no disco efêmero, o .zip é a única cópia dos
laudos que o usuário controla. Se ele sair incompleto ou ilegível no Excel, a
perda só aparece quando já não há como recuperar.
"""

import csv
import io
import json
import zipfile

import pytest

from app import exportar, rules


def auditoria(id_="a1b2c3", local="Padaria do Zé", inclinacao=6.0,
              criado_em="2026-08-06T14:30:00"):
    medicoes = {"local": local, "auditor": "Marcos",
                "rampa_inclinacao_pct": inclinacao,
                "rampa_largura_m": 1.5, "macaneta_tipo": "bola"}
    resultado = rules.auditar(medicoes)
    return {"id": id_, "criado_em": criado_em, "local": local,
            "auditor": "Marcos", "indice": resultado["indice_conformidade"],
            "classificacao": resultado["classificacao"],
            "medicoes": medicoes, "resultado": resultado}


@pytest.fixture
def pacote():
    return zipfile.ZipFile(io.BytesIO(exportar.gerar_zip([auditoria()])))


def ler_csv(pacote, nome):
    texto = pacote.read(nome).decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(texto), delimiter=";"))


# ---------------------------------------------------------------------------
# 1. Estrutura do pacote
# ---------------------------------------------------------------------------

def test_contem_os_arquivos_esperados(pacote):
    nomes = set(pacote.namelist())
    assert {"LEIA-ME.txt", "auditorias.csv", "calibracao.csv",
            "auditorias.json"} <= nomes
    assert "laudos/a1b2c3.html" in nomes
    assert "laudos/a1b2c3.json" in nomes


def test_zip_valido_mesmo_sem_nenhuma_auditoria():
    # Banco vazio depois de um restart: exportar tem que devolver um pacote
    # legível, com os cabeçalhos, e não um arquivo corrompido.
    pacote = zipfile.ZipFile(io.BytesIO(exportar.gerar_zip([])))
    assert pacote.testzip() is None
    assert ler_csv(pacote, "auditorias.csv") == []
    assert json.loads(pacote.read("auditorias.json")) == []
    assert "AXIS" in pacote.read("LEIA-ME.txt").decode("utf-8")


def test_nome_do_arquivo_tem_data():
    nome = exportar.nome_arquivo("2026-08-06T14:30:00")
    assert nome == "axis_export_2026-08-06.zip"


# ---------------------------------------------------------------------------
# 2. O laudo dentro do pacote é autocontido
# ---------------------------------------------------------------------------

def test_html_e_regenerado_a_partir_do_banco(pacote):
    html = pacote.read("laudos/a1b2c3.html").decode("utf-8")
    assert "<!doctype html>" in html
    assert "Padaria do Zé" in html
    # Autocontido: nada de <link>, <script> ou <img> apontando para fora — o
    # arquivo precisa abrir no celular do cliente, offline, daqui a um ano.
    assert "<style>" in html
    assert "<link" not in html and "<script" not in html


def test_json_do_laudo_e_o_resultado_completo(pacote):
    dados = json.loads(pacote.read("laudos/a1b2c3.json"))
    assert dados["local"] == "Padaria do Zé"
    assert dados["resultados"]


def test_backup_json_permite_restaurar(pacote):
    dados = json.loads(pacote.read("auditorias.json"))
    assert len(dados) == 1
    assert dados[0]["id"] == "a1b2c3"
    assert dados[0]["medicoes"]["rampa_inclinacao_pct"] == 6.0
    assert dados[0]["resultado"]["resultados"]


# ---------------------------------------------------------------------------
# 3. CSV que abre no Excel brasileiro
# ---------------------------------------------------------------------------

def test_csv_tem_bom_utf8(pacote):
    # Sem o BOM, o Excel em português abre "Zé" como "ZÃ©".
    assert pacote.read("auditorias.csv").startswith(b"\xef\xbb\xbf")
    assert pacote.read("calibracao.csv").startswith(b"\xef\xbb\xbf")


def test_csv_usa_ponto_e_virgula_e_virgula_decimal(pacote):
    texto = pacote.read("auditorias.csv").decode("utf-8-sig")
    assert ";" in texto.splitlines()[0]
    linha = ler_csv(pacote, "auditorias.csv")[0]
    assert "." not in linha["indice_conformidade"]
    assert "," in linha["indice_conformidade"] or linha["indice_conformidade"].isdigit()


def test_auditorias_csv_uma_linha_por_auditoria(pacote):
    linhas = ler_csv(pacote, "auditorias.csv")
    assert len(linhas) == 1
    assert linhas[0]["id"] == "a1b2c3"
    assert linhas[0]["local"] == "Padaria do Zé"
    assert linhas[0]["auditor"] == "Marcos"


# ---------------------------------------------------------------------------
# 4. Tabela de calibração — AXIS × trena
# ---------------------------------------------------------------------------

def test_calibracao_tem_uma_linha_por_medida_numerica(pacote):
    linhas = ler_csv(pacote, "calibracao.csv")
    codigos = {l["codigo"] for l in linhas}
    # A inclinação da rampa é o alvo principal da calibração: é a única medida
    # que vem de sensor, e não de trena.
    assert any(l["valor_axis"] == "6" for l in linhas)
    assert len(codigos) == len(linhas) == 2  # inclinação + largura da rampa


def test_calibracao_ignora_criterios_sem_medicao(pacote):
    linhas = ler_csv(pacote, "calibracao.csv")
    assert all(l["valor_axis"] not in ("", None) for l in linhas)
    # Categóricos (maçaneta "bola") não entram: não há o que calibrar.
    assert all(l["valor_axis"].replace(",", "").replace("-", "").isdigit()
               for l in linhas)


def test_calibracao_tem_colunas_vazias_para_a_trena(pacote):
    linha = ler_csv(pacote, "calibracao.csv")[0]
    # É a planilha que o auditor preenche em campo. Estas colunas existem
    # justamente para ficarem em branco na exportação.
    assert linha["valor_referencia"] == ""
    assert linha["diferenca"] == ""
    assert linha["instrumento"] == ""


def test_calibracao_carrega_o_contexto_da_medida(pacote):
    linha = ler_csv(pacote, "calibracao.csv")[0]
    assert linha["auditoria_id"] == "a1b2c3"
    assert linha["local"] == "Padaria do Zé"
    assert linha["unidade"]
    assert linha["item_norma"]
    assert linha["status"] in ("conforme", "nao_conforme")


def test_varias_auditorias_no_mesmo_pacote():
    dados = [auditoria(id_="a1", local="Um"), auditoria(id_="a2", local="Dois")]
    pacote = zipfile.ZipFile(io.BytesIO(exportar.gerar_zip(dados)))
    assert len(ler_csv(pacote, "auditorias.csv")) == 2
    assert {"laudos/a1.html", "laudos/a2.html"} <= set(pacote.namelist())
    assert {l["auditoria_id"] for l in ler_csv(pacote, "calibracao.csv")} == {"a1", "a2"}
