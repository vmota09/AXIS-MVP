"""
Contraste de LRV medido na foto (VIS01).

Dois riscos, e o segundo é o grave:

1. o número sair errado;
2. o número sair errado E o laudo atestar contraste que não existe.

O (2) é o falso "conforme" da regra nº5, e é fácil de acontecer aqui: basta
uma foto de calçada ao sol estourando o branco do concreto. Por isso metade
destes testes não é sobre a fórmula — é sobre a amostra ruim ser recusada.

Os valores esperados vêm da fórmula, não de captura de tela: preto puro é LRV
0 e branco puro é LRV 100 por definição (ITU-R BT.709 sobre sRGB).
"""

import io
import pathlib

import pytest
from PIL import Image

from app import contraste, nbr9050

# Cores de campo, não extremos de laboratório: o amarelo do piso tátil de
# alerta e o cinza do concreto. Extremos puros são rejeitados como saturados,
# que é justamente o comportamento testado mais abaixo.
TATIL_AMARELO = (255, 204, 0)
CONCRETO = (150, 150, 145)

ESQUERDA = (0.25, 0.5)
DIREITA = (0.75, 0.5)


def imagem(cor_esquerda, cor_direita, tmp_path, nome="piso.png"):
    """Metade esquerda de uma cor, metade direita de outra."""
    img = Image.new("RGB", (200, 100), cor_esquerda)
    img.paste(Image.new("RGB", (100, 100), cor_direita), (100, 0))
    caminho = tmp_path / nome
    img.save(caminho)
    return caminho


def bytes_de(cor_esquerda, cor_direita):
    img = Image.new("RGB", (200, 100), cor_esquerda)
    img.paste(Image.new("RGB", (100, 100), cor_direita), (100, 0))
    b = io.BytesIO(); img.save(b, format="PNG"); return b.getvalue()


# ---------------------------------------------------------------------------
# 1. A fórmula
# ---------------------------------------------------------------------------

def test_preto_contra_branco_da_exatamente_cem(tmp_path):
    # O valor é o da definição. (A amostra é recusada por saturação — ver
    # test_amostra_estourada_e_recusada; aqui só se confere a aritmética.)
    m = contraste.medir(imagem((0, 0, 0), (255, 255, 255), tmp_path),
                        ESQUERDA, DIREITA)
    assert m["valor"] == 100.0
    assert m["componentes"]["piso_tatil"] == 0.0
    assert m["componentes"]["piso_adjacente"] == 100.0


def test_amarelo_tatil_contra_concreto(tmp_path):
    m = contraste.medir(imagem(TATIL_AMARELO, CONCRETO, tmp_path),
                        ESQUERDA, DIREITA)
    assert m["confiavel"], m["alertas"]
    assert m["valor"] == 34.1


def test_a_ordem_das_amostras_nao_muda_a_diferenca(tmp_path):
    foto = imagem(TATIL_AMARELO, CONCRETO, tmp_path)
    a = contraste.medir(foto, ESQUERDA, DIREITA)["valor"]
    b = contraste.medir(foto, DIREITA, ESQUERDA)["valor"]
    assert a == b


def test_mesma_cor_dos_dois_lados_da_zero(tmp_path):
    # Piso tátil sem contraste é o caso que a NBR 16537 reprova. Tem que dar
    # zero cravado, não um resíduo vindo de ruído de amostragem.
    m = contraste.medir(imagem(CONCRETO, CONCRETO, tmp_path), ESQUERDA, DIREITA)
    assert m["valor"] == 0.0
    assert m["confiavel"]


def test_e_deterministico(tmp_path):
    foto = imagem(TATIL_AMARELO, CONCRETO, tmp_path)
    valores = {contraste.medir(foto, ESQUERDA, DIREITA)["valor"] for _ in range(5)}
    assert len(valores) == 1


def test_amostra_na_borda_nao_estoura(tmp_path):
    m = contraste.medir(imagem(TATIL_AMARELO, CONCRETO, tmp_path),
                        (0.0, 0.0), (1.0, 1.0))
    assert m["valor"] == 34.1


@pytest.mark.parametrize("ponto", [(-0.1, 0.5), (1.5, 0.5), (0.5, 2.0)])
def test_ponto_fora_da_imagem_e_recusado(ponto, tmp_path):
    with pytest.raises(ValueError):
        contraste.medir(imagem(TATIL_AMARELO, CONCRETO, tmp_path),
                        ponto, DIREITA)


def test_foto_de_celular_deitada_e_endireitada(tmp_path):
    # Mesma armadilha de EXIF do módulo de anonimização: o navegador exibe a
    # foto girada, então o toque vem nas coordenadas da imagem em pé. Amostrar
    # o buffer deitado mediria o lugar errado sem reclamar de nada.
    base = Image.new("RGB", (200, 100), TATIL_AMARELO)
    base.paste(Image.new("RGB", (100, 100), CONCRETO), (100, 0))
    exif = Image.Exif(); exif[274] = 6
    caminho = tmp_path / "deitada.jpg"
    base.rotate(90, expand=True).save(caminho, exif=exif, quality=95)

    m = contraste.medir(caminho, ESQUERDA, DIREITA)
    assert m["valor"] == pytest.approx(34.1, abs=1.0)


# ---------------------------------------------------------------------------
# 2. As travas de qualidade — o que impede o falso "conforme"
# ---------------------------------------------------------------------------

def test_o_teto_de_dispersao_vem_da_norma_e_nao_esta_escrito_aqui():
    # Regra nº1: o limite normativo é consultado, nunca reescrito.
    assert contraste.dispersao_maxima() == (
        nbr9050.CONTRASTE_LRV.minimo * contraste.FRACAO_DISPERSAO_MAX)


def test_amostra_estourada_e_recusada(tmp_path):
    # Concreto ao sol do meio-dia: o sensor satura e a cor some.
    m = contraste.medir(imagem((255, 255, 255), CONCRETO, tmp_path),
                        ESQUERDA, DIREITA)
    assert not m["confiavel"]
    assert any("estourada" in a for a in m["alertas"])


def test_amostra_no_preto_e_recusada(tmp_path):
    m = contraste.medir(imagem((0, 0, 0), CONCRETO, tmp_path),
                        ESQUERDA, DIREITA)
    assert not m["confiavel"]


def test_amostra_sobre_duas_superficies_e_recusada(tmp_path):
    # Janela em cima da junta entre piso tátil e piso comum: mede os dois e
    # devolve uma média que não é nem um nem outro.
    img = Image.new("RGB", (200, 100), CONCRETO)
    for x in range(0, 100, 4):                      # listras de alto contraste
        img.paste(Image.new("RGB", (2, 100), (20, 20, 20)), (x, 0))
    caminho = tmp_path / "junta.png"; img.save(caminho)

    m = contraste.medir(caminho, ESQUERDA, DIREITA)
    assert not m["confiavel"]
    assert any("varia" in a for a in m["alertas"])


def test_sombra_uniforme_nao_vira_criterio_sem_confirmacao(tmp_path):
    """O falso "conforme" mais perigoso deste módulo, na versão que sobrou.

    Foto medida é luminância = refletância × iluminação. Sombra sobre UMA das
    amostras infla a diferença: um piso de 27,6 pontos (não conforme) mede
    52,8 e passaria como conforme.

    Sombra uniforme é indistinguível de piso escuro só pelos pixels, então o
    módulo não decide: marca a medida como pendente de confirmação. O valor
    inflado existe no laudo, mas não alimenta o índice enquanto ninguém
    responder sob que luz estavam as duas superfícies.
    """
    SOMBRA = (26, 25, 24)          # concreto na sombra de um poste
    m = contraste.medir(imagem(TATIL_AMARELO, SOMBRA, tmp_path),
                        ESQUERDA, DIREITA)
    assert m["exige_confirmacao_de_luz"]
    assert any("mesma luz" in r for r in m["ressalvas"])
    assert m["valor"] > nbr9050.CONTRASTE_LRV.minimo   # o valor inflado
    from app import main
    assert not main._lrv_vale_como_criterio(m, {})                    # sem resposta
    assert not main._lrv_vale_como_criterio(m, {"lrv_mesma_luz": False})


def test_sombra_dura_e_irregular_continua_recusada(tmp_path):
    """Escura E irregular é borda de sombra: recusa direta, sem pergunta."""
    im = Image.new("RGB", (400, 400), (200, 198, 195))
    px = im.load()
    # meia janela na sombra, meia no sol: é isto que uma borda de sombra faz
    for y in range(400):
        for x in range(400):
            if x < 120 or (x > 60 and y > 200):
                px[x, y] = (22, 21, 20)
    caminho = tmp_path / "borda.png"
    im.save(caminho)
    m = contraste.medir(caminho, ESQUERDA, DIREITA)
    assert not m["confiavel"]


def test_piso_escuro_uniforme_e_medido_e_so_pede_confirmacao(tmp_path):
    """O caso que a rodada 01 com fotos reais do IFC mostrou estar quebrado.

    Piso tátil grafite em ambiente interno mede LRV abaixo de 10 e é uniforme.
    Antes era recusado como "sombra" e o critério ficava não avaliado nos dois
    casos mais fáceis do conjunto. Agora ele é medido — e espera uma resposta.
    """
    m = contraste.medir(imagem((30, 30, 32), (200, 198, 195), tmp_path),
                        ESQUERDA, DIREITA)
    assert m["confiavel"]                      # a amostra em si está boa
    assert m["exige_confirmacao_de_luz"]       # mas depende de um fato humano
    assert not m["alertas"]

    from app import main
    assert main._lrv_vale_como_criterio(m, {"lrv_mesma_luz": True})


def test_a_janela_e_maior_que_o_passo_da_textura(tmp_path):
    # Piso tátil é feito de calotas. Janela menor que o espaçamento entre elas
    # cai inteira num topo claro ou numa fresta escura, e a mesma faixa passa
    # a dar leituras diferentes conforme onde se toca.
    assert contraste.JANELA_REL >= 0.08


def test_dois_toques_no_mesmo_lugar_sao_recusados(tmp_path):
    m = contraste.medir(imagem(TATIL_AMARELO, CONCRETO, tmp_path),
                        (0.5, 0.5), (0.505, 0.5))
    assert not m["confiavel"]
    assert any("mesmo ponto" in a for a in m["alertas"])


def test_resultado_no_limiar_e_sinalizado(tmp_path):
    # Diferença colada no exigido pela norma, com amostras que variam: o laudo
    # precisa avisar em vez de cravar "conforme".
    m = contraste.medir(imagem(TATIL_AMARELO, CONCRETO, tmp_path),
                        ESQUERDA, DIREITA)
    distancia = abs(m["valor"] - nbr9050.CONTRASTE_LRV.minimo)
    assert m["no_limiar"] == (distancia <= m["incerteza_minima"])


def test_declara_origem_incerteza_e_ressalva(tmp_path):
    m = contraste.medir(imagem(TATIL_AMARELO, CONCRETO, tmp_path),
                        ESQUERDA, DIREITA)
    assert "colorimetria" in m["origem"]
    assert m["ressalva"] and "não foi aferida" in m["ressalva"]
    assert m["parametro"] == "VIS01" and m["unidade"] == "pontos de LRV"
    assert set(m["dispersao"]) == {"piso_tatil", "piso_adjacente"}


# ---------------------------------------------------------------------------
# 3. A entrada do payload — à prova de navegador
# ---------------------------------------------------------------------------

def test_extrai_do_payload(tmp_path):
    m = contraste.das_medicoes(
        {"lrv_amostras": {"foto": 0, "tatil": ESQUERDA, "adjacente": DIREITA}},
        [imagem(TATIL_AMARELO, CONCRETO, tmp_path)])
    assert m["valor"] == 34.1


def test_mede_a_partir_de_bytes_igual_ao_caminho(tmp_path):
    """`medir` aceita bytes porque o original nunca vai para o disco."""
    caminho = imagem(TATIL_AMARELO, CONCRETO, tmp_path)
    por_caminho = contraste.medir(caminho, ESQUERDA, DIREITA)
    por_bytes = contraste.medir(pathlib.Path(caminho).read_bytes(),
                                ESQUERDA, DIREITA)
    assert por_bytes["valor"] == por_caminho["valor"]
    assert por_bytes["dispersao"] == por_caminho["dispersao"]


def test_borrao_da_anonimizacao_nao_pode_mudar_a_medida(tmp_path):
    """O defeito que a rodada 01 com fotos reais do IFC revelou.

    O anonimizador é um Haar cascade e o padrão de calotas do piso tátil
    dispara a cascata de rosto: 13 regiões falsas em 7 fotos de chão. O
    mosaico cai sobre o piso medido e HOMOGENEÍZA os pixels — numa das fotos a
    dispersão caiu de 23,0 para 7,6 e uma amostra que a trava recusaria
    corretamente passou a ser aceita. Anonimização fabricando confiança é
    falso "conforme" pela porta dos fundos (regra nº5).

    Este teste trava a separação: mede-se o original, grava-se o borrado.
    """
    from app import anonimizar

    # Piso adjacente propositalmente heterogêneo: dispersão alta o bastante
    # para a amostra ser recusada. É essa recusa que o borrão apagaria.
    im = Image.new("RGB", (400, 400), TATIL_AMARELO)
    px = im.load()
    for y in range(400):
        for x in range(200, 400):
            px[x, y] = (230, 228, 225) if (x // 7 + y // 7) % 2 else (70, 68, 66)
    caminho = tmp_path / "manchado.png"
    im.save(caminho)
    bruto = caminho.read_bytes()

    original = contraste.medir(bruto, ESQUERDA, DIREITA)
    assert not original["confiavel"], "cenário inválido: amostra deveria ser recusada"

    borrado, _ = anonimizar.anonimizar(bruto, "manchado.png")
    depois = contraste.medir(borrado, ESQUERDA, DIREITA)

    # Se o borrão tiver mexido na região amostrada, a dispersão cai e a
    # recusa vira aceitação. Medir o original é o que impede isso.
    if depois["dispersao"] != original["dispersao"]:
        assert not depois["confiavel"] or original["confiavel"], (
            "o borrão transformou amostra ruim em amostra boa — a medição "
            "precisa acontecer sobre o original, nunca sobre o arquivo salvo")


def test_sem_pedido_devolve_none(tmp_path):
    assert contraste.das_medicoes(
        {}, [imagem(TATIL_AMARELO, CONCRETO, tmp_path)]) is None


@pytest.mark.parametrize("pedido", [
    {"foto": 9, "tatil": ESQUERDA, "adjacente": DIREITA},   # índice inexistente
    # Negativo daria a volta na lista: mediria a última foto e o laudo diria
    # que mediu a primeira. Atribuição errada em silêncio é pior que recusa.
    {"foto": -1, "tatil": ESQUERDA, "adjacente": DIREITA},
    {"foto": 0, "tatil": ESQUERDA},                          # falta uma amostra
    {"foto": 0, "tatil": "aqui", "adjacente": DIREITA},      # tipo errado
    {"foto": 0, "tatil": (5, 5), "adjacente": DIREITA},      # fora da imagem
    "isto não é um dicionário",
])
def test_pedido_torto_vira_none_e_nao_excecao(pedido, tmp_path):
    # Regra nº3: entrada inválida vira "não avaliado". Payload torto do
    # navegador não pode derrubar a auditoria inteira.
    foto = imagem(TATIL_AMARELO, CONCRETO, tmp_path)
    assert contraste.das_medicoes({"lrv_amostras": pedido}, [foto]) is None


# ---------------------------------------------------------------------------
# 4. No endpoint
# ---------------------------------------------------------------------------

def _auditar(tmp_path, monkeypatch, medicoes, foto):
    import asyncio, json
    from fastapi import UploadFile
    from app import anonimizar, main

    class BancoFalso:
        motor = "sqlite"
        def salvar(self, *a): pass

    monkeypatch.setattr(main, "UPLOADS", tmp_path)
    monkeypatch.setattr(main, "LAUDOS", tmp_path)
    monkeypatch.setattr(main, "BD", BancoFalso())
    monkeypatch.setattr(main.vision, "detectar", lambda c: {"erro": "off"})
    monkeypatch.setattr(anonimizar, "detectar_regioes", lambda img: [])

    enviadas = [
        UploadFile(file=io.BytesIO(bytes_de(CONCRETO, CONCRETO)), filename="a.png"),
        UploadFile(file=io.BytesIO(foto), filename="solo.png")]
    r = asyncio.run(main.auditar(payload=json.dumps(medicoes), fotos=enviadas))
    return json.loads(bytes(r.body))


def criterio(resposta, codigo):
    return next(r for r in resposta["resultados"] if r["codigo"] == codigo)


AMOSTRAS = {"foto": 1, "tatil": ESQUERDA, "adjacente": DIREITA}


def test_o_criterio_deixa_de_ser_nao_avaliado(tmp_path, monkeypatch):
    # Antes desta etapa VIS01 era inalcançável: não havia nem campo para
    # digitar o contraste.
    boa = bytes_de(TATIL_AMARELO, CONCRETO)
    sem = _auditar(tmp_path, monkeypatch, {"local": "X"}, boa)
    assert criterio(sem, "VIS01")["status"] == "nao_avaliado"

    com = _auditar(tmp_path, monkeypatch,
                   {"local": "X", "lrv_amostras": AMOSTRAS}, boa)
    assert criterio(com, "VIS01")["status"] == "conforme"
    assert criterio(com, "VIS01")["valor_medido"] == 34.1


def test_amostra_ruim_nao_alimenta_o_criterio(tmp_path, monkeypatch):
    """A trava da regra nº5: foto estourada não vira laudo.

    Sem esta trava, o branco saturado contra o concreto daria ~70 pontos e o
    laudo cravaria "conforme" num piso que pode não ter contraste nenhum.
    """
    r = _auditar(tmp_path, monkeypatch, {"local": "X", "lrv_amostras": AMOSTRAS},
                 bytes_de((255, 255, 255), CONCRETO))
    assert criterio(r, "VIS01")["status"] == "nao_avaliado"
    medida = r["medidas_da_imagem"][0]
    assert medida["usada"] is False
    assert medida["alertas"]
    # O laudo precisa explicar, senão o auditor acha que esqueceu de tocar.
    assert "descartada" in r["laudo_html"]
    assert "não avaliado" in r["laudo_html"]


def test_o_laudo_declara_de_onde_veio_o_numero(tmp_path, monkeypatch):
    r = _auditar(tmp_path, monkeypatch, {"local": "X", "lrv_amostras": AMOSTRAS},
                 bytes_de(TATIL_AMARELO, CONCRETO))
    assert r["medidas_da_imagem"][0]["usada"] is True
    assert "Medidas calculadas a partir da imagem" in r["laudo_html"]
    assert "colorimetria" in r["laudo_html"]
    assert "usada no laudo" in r["laudo_html"]


def test_valor_digitado_vence_o_da_foto(tmp_path, monkeypatch):
    # Se o auditor mediu com instrumento, o instrumento manda — e o laudo não
    # pode declarar que aquele número veio da imagem.
    r = _auditar(tmp_path, monkeypatch,
                 {"local": "X", "contraste_lrv_pontos": 42.0,
                  "lrv_amostras": AMOSTRAS},
                 bytes_de(TATIL_AMARELO, CONCRETO))
    assert criterio(r, "VIS01")["valor_medido"] == 42.0
    assert r["medidas_da_imagem"][0]["usada"] is False


def test_sem_amostras_o_laudo_nao_ganha_bloco(tmp_path, monkeypatch):
    r = _auditar(tmp_path, monkeypatch, {"local": "X"},
                 bytes_de(TATIL_AMARELO, CONCRETO))
    assert "medidas_da_imagem" not in r
    assert "Medidas calculadas a partir da imagem" not in r["laudo_html"]
