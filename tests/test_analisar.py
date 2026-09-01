"""
Fluxo de duas etapas: analisar as fotos antes de perguntar qualquer coisa.

A regra nº7 diz que cada campo manual a menos é ganho comercial direto. O
formulário fazia o oposto: pedia tipo de maçaneta e SIA, que são exatamente os
dois campos que a foto responde — e, por `setdefault`, o digitado ainda vencia
a imagem. Estes testes travam a inversão.
"""

import io
import json

import pytest
from PIL import Image

from app import anonimizar, rascunho


def foto(cor=(180, 170, 160), tamanho=(320, 240)):
    b = io.BytesIO()
    Image.new("RGB", tamanho, cor).save(b, format="PNG")
    return b.getvalue()


def piso():
    """Faixa clara em cima, escura embaixo — contraste alto e legível."""
    img = Image.new("RGB", (400, 200), (247, 197, 42))
    img.paste(Image.new("RGB", (400, 100), (156, 154, 148)), (0, 100))
    b = io.BytesIO(); img.save(b, format="PNG"); return b.getvalue()


@pytest.fixture
def app_isolado(tmp_path, monkeypatch):
    """A aplicação com disco temporário, sem banco e sem rede."""
    from app import main

    class BancoFalso:
        motor = "sqlite"
        def salvar(self, *a): pass

    monkeypatch.setattr(main, "UPLOADS", tmp_path)
    monkeypatch.setattr(main, "LAUDOS", tmp_path)
    monkeypatch.setattr(main, "BD", BancoFalso())
    monkeypatch.setattr(anonimizar, "detectar_regioes", lambda img: [])
    monkeypatch.setattr(main.vision, "detectar", lambda c: {
        "tem_rampa": True, "tem_degrau_entrada": False, "tem_corrimao": False,
        "tem_piso_tatil_alerta": True, "tem_sia": True,
        "macaneta_tipo": "alavanca", "confianca": "alta",
        "qualidade_imagem": "boa"})
    return main, tmp_path


def envia(main, rota, **kwargs):
    import asyncio
    return json.loads(bytes(asyncio.run(getattr(main, rota)(**kwargs)).body))


def upload(dados, nome="f.png"):
    from fastapi import UploadFile
    return UploadFile(file=io.BytesIO(dados), filename=nome)


AMOSTRAS = json.dumps({"foto": 1, "tatil": [0.5, 0.25], "adjacente": [0.5, 0.75]})


# ---------------------------------------------------------------------------
# 1. A análise responde antes de perguntar
# ---------------------------------------------------------------------------

def test_a_foto_responde_macaneta_e_sia(app_isolado):
    main, _ = app_isolado
    r = envia(main, "analisar", fotos=[upload(foto())], lrv_amostras="")
    assert r["preenchido_pela_foto"]["macaneta_tipo"] == "alavanca"
    assert r["preenchido_pela_foto"]["sia_presente"] is True
    assert r["rascunho"]


def test_a_foto_responde_o_contraste(app_isolado):
    main, _ = app_isolado
    r = envia(main, "analisar",
              fotos=[upload(foto()), upload(piso(), "solo.png")],
              lrv_amostras=AMOSTRAS)
    # Valor determinístico das duas cores do fixture — não é chute:
    # amarelo tátil encardido contra concreto dá 27,6 pontos.
    assert r["preenchido_pela_foto"]["contraste_lrv_pontos"] == 27.6


def test_amostra_ruim_nao_e_dada_como_respondida(app_isolado):
    """Regra nº5 na etapa de análise: amostra reprovada não vira resposta.

    E o auditor precisa saber disso agora, com o piso na frente dele — não ao
    abrir o laudo em casa.
    """
    main, _ = app_isolado
    estourado = Image.new("RGB", (400, 200), (255, 255, 255))
    estourado.paste(Image.new("RGB", (400, 100), (156, 154, 148)), (0, 100))
    b = io.BytesIO(); estourado.save(b, format="PNG")

    r = envia(main, "analisar",
              fotos=[upload(foto()), upload(b.getvalue(), "solo.png")],
              lrv_amostras=AMOSTRAS)
    assert "contraste_lrv_pontos" not in r["preenchido_pela_foto"]
    assert any("estourada" in a for a in r["avisos"])


def test_sem_foto_recusa(app_isolado):
    main, _ = app_isolado
    import asyncio
    resposta = asyncio.run(main.analisar(fotos=[], lrv_amostras=""))
    assert resposta.status_code == 400


def test_analisar_nao_cria_auditoria(app_isolado):
    """Rascunho é material bruto: não entra no banco nem vira laudo."""
    main, pasta = app_isolado
    r = envia(main, "analisar", fotos=[upload(foto())], lrv_amostras="")
    assert not list(pasta.glob("*.html"))
    assert (pasta / f"{r['rascunho']}_rascunho.json").exists()


# ---------------------------------------------------------------------------
# 2. O laudo reaproveita o rascunho
# ---------------------------------------------------------------------------

def test_o_laudo_usa_o_que_a_foto_respondeu(app_isolado):
    main, _ = app_isolado
    a = envia(main, "analisar", fotos=[upload(foto())], lrv_amostras="")
    b = envia(main, "auditar", payload=json.dumps({"local": "X"}),
              fotos=[], rascunho_id=a["rascunho"])
    por03 = next(r for r in b["resultados"] if r["codigo"] == "POR03")
    assert por03["valor_medido"] == "alavanca"


def test_o_laudo_com_rascunho_nao_chama_a_visao_de_novo(app_isolado, monkeypatch):
    # A segunda chamada ao Gemini custaria quota e o 4G do auditor pelo mesmo
    # resultado. É o que torna o fluxo de duas etapas barato.
    main, _ = app_isolado
    a = envia(main, "analisar", fotos=[upload(foto())], lrv_amostras="")

    def nao_deveria(*args, **kwargs):
        raise AssertionError("a visão foi chamada de novo com rascunho")

    monkeypatch.setattr(main.vision, "detectar", nao_deveria)
    b = envia(main, "auditar", payload=json.dumps({"local": "X"}),
              fotos=[], rascunho_id=a["rascunho"])
    assert b["id"]


def test_correcao_do_auditor_vence_a_foto(app_isolado):
    """A imagem propõe, a pessoa decide."""
    main, _ = app_isolado
    a = envia(main, "analisar", fotos=[upload(foto())], lrv_amostras="")
    b = envia(main, "auditar", rascunho_id=a["rascunho"], fotos=[],
              payload=json.dumps({"local": "X", "macaneta_tipo": "bola"}))
    por03 = next(r for r in b["resultados"] if r["codigo"] == "POR03")
    assert por03["valor_medido"] == "bola"


def test_as_fotos_do_rascunho_entram_no_laudo(app_isolado):
    main, _ = app_isolado
    a = envia(main, "analisar", fotos=[upload(foto())], lrv_amostras="")
    b = envia(main, "auditar", payload=json.dumps({"local": "X"}),
              fotos=[], rascunho_id=a["rascunho"])
    assert len(b["fotos"]) == 1


def test_sem_rascunho_o_caminho_antigo_continua(app_isolado):
    # Integrações que só conhecem /api/auditar não podem quebrar.
    main, _ = app_isolado
    b = envia(main, "auditar", payload=json.dumps({"local": "X"}),
              fotos=[upload(foto())], rascunho_id="")
    por03 = next(r for r in b["resultados"] if r["codigo"] == "POR03")
    assert por03["valor_medido"] == "alavanca"


# ---------------------------------------------------------------------------
# 3. O id do rascunho vem da rede
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("id_", ["../../etc/passwd", "a/b", "", None, 123, "x" * 200])
def test_id_torto_nao_vira_caminho_de_arquivo(id_, tmp_path):
    assert rascunho.carregar(tmp_path, id_) is None


def test_rascunho_inexistente_nao_derruba_o_laudo(app_isolado):
    # Disco efêmero reiniciou entre as duas chamadas: o laudo ainda sai, com o
    # que o auditor digitou.
    main, _ = app_isolado
    b = envia(main, "auditar", payload=json.dumps({"local": "X"}),
              fotos=[], rascunho_id="naoexiste123")
    assert b["id"]
