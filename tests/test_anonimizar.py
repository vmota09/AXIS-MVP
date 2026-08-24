"""
Anonimização de rosto e placa (RNF05 / LGPD).

Duas perguntas importam aqui, e são opostas:

1. Quando o detector acha algo, a foto que chega ao disco está borrada?
2. Quando ele não acha nada — ou quebra — a foto passa mesmo assim?

A segunda é tão importante quanto a primeira: o auditor está na rua, e perder
a captura por causa de uma cascata que não carregou seria pior do que salvar
uma foto de fachada vazia sem borrão.

Na maior parte dos testes o detector é substituído por um duplo, para que a
falha aponte para o nosso código e não para a acurácia do Haar. A cascata de
verdade é exercida à parte, contra um rosto sintético que ela reconhece.
"""

import io
import json
import sys

import pytest
from PIL import Image, ImageDraw, ImageFilter

from app import anonimizar

try:
    import cv2
    TEM_CASCATA = hasattr(cv2, "CascadeClassifier")
except ImportError:
    TEM_CASCATA = False

# O resto da suíte roda sem OpenCV — só os dois testes da cascata real dependem
# dele. Um `importorskip` no topo pularia o arquivo inteiro e esconderia isso.
precisa_cascata = pytest.mark.skipif(
    not TEM_CASCATA,
    reason="requer opencv-python-headless<5 (o OpenCV 5 removeu o Haar)")


def foto(largura=200, altura=200, formato="PNG") -> bytes:
    """Imagem com textura (ruído determinístico), não cor chapada.

    Cor chapada borra para ela mesma: o teste passaria mesmo se o borrão não
    tivesse acontecido.
    """
    img = Image.new("RGB", (largura, altura))
    img.putdata([((x * 37) % 256, (y * 53) % 256, ((x + y) * 29) % 256)
                 for y in range(altura) for x in range(largura)])
    buffer = io.BytesIO()
    img.save(buffer, format=formato)
    return buffer.getvalue()


def pixels(dados: bytes) -> Image.Image:
    return Image.open(io.BytesIO(dados)).convert("RGB")


def rosto_sintetico() -> Image.Image:
    """Rosto desenhado que a cascata frontal do OpenCV reconhece.

    Não é foto de pessoa nenhuma — a suíte não pode depender de imagem de
    rosto real, que seria o dado que este módulo existe para proteger. O
    desfoque final tira a borda dura do desenho, que é o que faz o Haar
    enxergar aqui.
    """
    imagem = Image.new("RGB", (400, 400), (120, 120, 120))
    pincel = ImageDraw.Draw(imagem)
    pincel.ellipse([120, 90, 280, 300], fill=(215, 195, 180))
    pincel.rectangle([146, 148, 184, 156], fill=(60, 45, 40))
    pincel.rectangle([216, 148, 254, 156], fill=(60, 45, 40))
    pincel.ellipse([150, 160, 180, 178], fill=(40, 40, 40))
    pincel.ellipse([220, 160, 250, 178], fill=(40, 40, 40))
    pincel.polygon([(200, 180), (190, 225), (210, 225)], fill=(190, 165, 150))
    pincel.rectangle([175, 250, 225, 262], fill=(90, 50, 50))
    return imagem.filter(ImageFilter.GaussianBlur(1.5))


# ---------------------------------------------------------------------------
# 1. Achou rosto: a foto é alterada ANTES de ir para o disco
# ---------------------------------------------------------------------------

def test_borra_a_regiao_detectada(monkeypatch):
    caixa = (50, 50, 130, 130)
    monkeypatch.setattr(anonimizar, "detectar_regioes", lambda img: [caixa])

    original = foto()
    saida, relatorio = anonimizar.anonimizar(original, "rosto.png")

    assert relatorio == {"regioes": 1, "aplicada": True, "erro": None}
    assert saida != original

    antes, depois = pixels(original), pixels(saida)
    assert antes.crop(caixa).tobytes() != depois.crop(caixa).tobytes()


def test_nao_mexe_no_resto_da_foto(monkeypatch):
    # O laudo mede o que está fora do rosto — piso tátil, rampa, contraste.
    # Anonimizar não pode degradar a evidência técnica.
    caixa = (50, 50, 130, 130)
    monkeypatch.setattr(anonimizar, "detectar_regioes", lambda img: [caixa])

    original = foto()
    saida, _ = anonimizar.anonimizar(original, "rosto.png")

    antes, depois = pixels(original), pixels(saida)
    faixa = (0, 0, 200, 40)  # acima da caixa borrada
    assert antes.crop(faixa).tobytes() == depois.crop(faixa).tobytes()


def test_borra_todas_as_regioes(monkeypatch):
    caixas = [(10, 10, 60, 60), (120, 120, 180, 180)]
    monkeypatch.setattr(anonimizar, "detectar_regioes", lambda img: caixas)

    original = foto()
    saida, relatorio = anonimizar.anonimizar(original, "dois.png")

    assert relatorio["regioes"] == 2
    antes, depois = pixels(original), pixels(saida)
    for caixa in caixas:
        assert antes.crop(caixa).tobytes() != depois.crop(caixa).tobytes()


def test_o_borrao_nao_tem_volta(monkeypatch):
    # Duas fotos diferentes na região borrada precisam colapsar para algo
    # parecido. Se o conteúdo original ainda distinguisse as duas, o "borrão"
    # não teria jogado informação fora.
    caixa = (0, 0, 100, 100)
    monkeypatch.setattr(anonimizar, "detectar_regioes", lambda img: [caixa])

    borrada, _ = anonimizar.anonimizar(foto(), "a.png")
    variacao = pixels(borrada).crop(caixa).getextrema()
    # Poucos blocos e desfoque por cima: a região perde a amplitude de cor
    # que a textura original tinha (0–255 em cada canal).
    assert all(maximo - minimo < 200 for minimo, maximo in variacao)


def test_preserva_o_formato_do_arquivo(monkeypatch):
    monkeypatch.setattr(anonimizar, "detectar_regioes",
                        lambda img: [(10, 10, 90, 90)])

    saida, _ = anonimizar.anonimizar(foto(formato="JPEG"), "f.jpg")
    assert Image.open(io.BytesIO(saida)).format == "JPEG"


# ---------------------------------------------------------------------------
# 2. Não achou nada, ou quebrou: a foto passa mesmo assim
# ---------------------------------------------------------------------------

def test_foto_passa_intacta_quando_nao_ha_deteccao(monkeypatch, capsys):
    monkeypatch.setattr(anonimizar, "detectar_regioes", lambda img: [])

    original = foto()
    saida, relatorio = anonimizar.anonimizar(original, "vazia.png")

    assert saida == original
    assert relatorio == {"regioes": 0, "aplicada": False, "erro": None}
    # Sem aviso: fachada sem ninguém é o caso comum, não um problema. Um aviso
    # por foto afogaria os avisos que importam.
    assert capsys.readouterr().err == ""


def test_detector_quebrado_nao_derruba_o_fluxo(monkeypatch, capsys):
    def explode(img):
        raise RuntimeError("cascata corrompida")

    monkeypatch.setattr(anonimizar, "detectar_regioes", explode)

    original = foto()
    saida, relatorio = anonimizar.anonimizar(original, "quebrada.png")

    assert saida == original
    assert relatorio["aplicada"] is False
    assert "cascata corrompida" in relatorio["erro"]
    assert "AVISO" in capsys.readouterr().err


def test_sem_opencv_avisa_alto_e_deixa_a_foto_passar(monkeypatch, capsys):
    # Simula o deploy que subiu sem o OpenCV. `None` em sys.modules faz o
    # `import cv2` levantar ImportError, que é o caminho real de produção —
    # trocar `_classificadores` por um duplo pularia justamente o aviso.
    monkeypatch.setattr(anonimizar, "_classificadores_cache", None)
    monkeypatch.setitem(sys.modules, "cv2", None)

    original = foto()
    saida, relatorio = anonimizar.anonimizar(original, "sem_cv2.png")

    assert saida == original
    assert relatorio["aplicada"] is False
    # Este aviso não pode calar: sem ele, "nenhuma foto borrada" é
    # indistinguível de "nenhuma foto tinha rosto".
    assert "OpenCV não instalado" in capsys.readouterr().err


def test_arquivo_que_nao_e_imagem_passa(capsys):
    lixo = b"isto nao e uma foto"
    saida, relatorio = anonimizar.anonimizar(lixo, "lixo.jpg")

    assert saida == lixo
    assert relatorio["aplicada"] is False
    assert relatorio["erro"]
    assert "AVISO" in capsys.readouterr().err


def test_falha_ao_gravar_nao_derruba_o_fluxo(monkeypatch, capsys):
    monkeypatch.setattr(anonimizar, "detectar_regioes",
                        lambda img: [(10, 10, 90, 90)])

    def explode(*args, **kwargs):
        raise OSError("disco cheio")

    monkeypatch.setattr(anonimizar, "borrar_regioes", explode)

    original = foto()
    saida, relatorio = anonimizar.anonimizar(original, "gravacao.png")

    assert saida == original
    assert "disco cheio" in relatorio["erro"]
    assert "AVISO" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# 3. Caixas degeneradas — não podem estourar
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("caixa", [(50, 50, 50, 50), (90, 90, 10, 10)])
def test_caixa_vazia_ou_invertida_e_ignorada(caixa):
    imagem = pixels(foto())
    resultado = anonimizar.borrar_regioes(imagem, [caixa])
    assert resultado.tobytes() == imagem.tobytes()


def test_caixa_de_um_pixel_nao_estoura():
    imagem = pixels(foto())
    # Divisão por zero em BLOCOS seria o jeito fácil de quebrar aqui.
    assert anonimizar.borrar_regioes(imagem, [(0, 0, 1, 1)]).size == imagem.size


# ---------------------------------------------------------------------------
# 4. A cascata de verdade — só confirma que carrega e roda
# ---------------------------------------------------------------------------

@precisa_cascata
def test_as_tres_cascatas_carregam():
    # Se este teste cair, a anonimização virou silêncio: `anonimizar` continua
    # devolvendo a foto, só que sem borrão nenhum.
    assert len(anonimizar._classificadores()) == len(anonimizar.CASCATAS)


@precisa_cascata
def test_cascata_real_acha_e_borra_o_rosto():
    """O caminho inteiro sem duplo nenhum: detecta, borra, devolve bytes.

    Se cair depois de uma atualização do OpenCV, foi a cascata que mudou —
    confira antes de mexer no módulo.
    """
    buffer = io.BytesIO()
    rosto_sintetico().save(buffer, format="PNG")
    original = buffer.getvalue()

    saida, relatorio = anonimizar.anonimizar(original, "rosto_sintetico.png")

    assert relatorio["aplicada"] is True
    assert relatorio["regioes"] >= 1
    assert saida != original
    # Os olhos são o que precisa sumir.
    olhos = (150, 155, 250, 180)
    assert pixels(original).crop(olhos).tobytes() != pixels(saida).crop(olhos).tobytes()


@precisa_cascata
def test_detector_real_roda_sem_quebrar():
    regioes = anonimizar.detectar_regioes(pixels(foto()))
    assert isinstance(regioes, list)
    largura, altura = 200, 200
    for esquerda, topo, direita, base in regioes:
        assert 0 <= esquerda < direita <= largura
        assert 0 <= topo < base <= altura


# ---------------------------------------------------------------------------
# 5. No endpoint: o que chega ao disco já está anonimizado
# ---------------------------------------------------------------------------

def test_o_disco_recebe_a_foto_anonimizada(tmp_path, monkeypatch):
    """A prova de que o borrão acontece ANTES do `write_bytes`.

    Também cobre o Gemini sem precisar de rede: `app/vision.py` lê do caminho
    salvo, então a foto que sobe é necessariamente a que está em disco.
    """
    import asyncio

    from fastapi import UploadFile

    from app import main

    class BancoFalso:
        motor = "sqlite"

        def salvar(self, *args):
            pass

    monkeypatch.setattr(main, "UPLOADS", tmp_path)
    monkeypatch.setattr(main, "LAUDOS", tmp_path)
    monkeypatch.setattr(main, "BD", BancoFalso())
    # Sem rede na suíte: a camada de visão é opcional por projeto.
    monkeypatch.setattr(main.vision, "detectar", lambda caminhos: {"erro": "off"})
    monkeypatch.setattr(anonimizar, "detectar_regioes",
                        lambda img: [(20, 20, 120, 120)])

    # Chamada direta em vez de TestClient: o cliente do Starlette exige httpx,
    # que não está no requirements — e o alvo do teste é o endpoint, não o HTTP.
    original = foto()
    enviada = UploadFile(file=io.BytesIO(original), filename="fachada.png")
    resultado = asyncio.run(
        main.auditar(payload=json.dumps({"local": "teste"}), fotos=[enviada]))

    assert resultado.status_code == 200
    salvas = list(tmp_path.glob("*_0.png"))
    assert len(salvas) == 1
    assert salvas[0].read_bytes() != original
    assert pixels(salvas[0].read_bytes()).size == (200, 200)


# ---------------------------------------------------------------------------
# 6. Foto de celular em retrato — o caso mais comum de campo
# ---------------------------------------------------------------------------

def foto_de_celular(imagem: Image.Image) -> bytes:
    """Grava como um celular grava: pixels deitados + EXIF mandando girar.

    Câmera de telefone salva sempre no sentido do sensor e descreve a rotação
    numa tag, em vez de girar os pixels. Quem lê a imagem sem olhar a tag vê
    a cena de lado.
    """
    deitada = imagem.rotate(90, expand=True)
    exif = Image.Exif()
    exif[274] = 6  # Orientation: girar 90° no sentido horário para exibir
    buffer = io.BytesIO()
    deitada.save(buffer, format="JPEG", exif=exif, quality=95)
    return buffer.getvalue()


@precisa_cascata
def test_acha_rosto_em_foto_de_celular_em_retrato():
    """Sem endireitar pela EXIF antes, o Haar não vê rosto nenhum aqui.

    É o caso mais comum de campo — auditor de pé, telefone em retrato — então
    falhar nele seria a anonimização não existir na prática.
    """
    saida, relatorio = anonimizar.anonimizar(
        foto_de_celular(rosto_sintetico()), "retrato.jpg")

    assert relatorio["aplicada"] is True, "rosto deitado passou sem borrar"
    assert relatorio["regioes"] >= 1


def test_a_copia_salva_nao_fica_de_lado(monkeypatch):
    # Endireitar os pixels e não gravar a tag EXIF é o par certo: gravar só
    # uma das duas coisas gira a foto duas vezes ou nenhuma.
    monkeypatch.setattr(anonimizar, "detectar_regioes",
                        lambda img: [(10, 10, 90, 90)])

    original = foto_de_celular(Image.open(io.BytesIO(foto(300, 200, "JPEG"))))
    saida, _ = anonimizar.anonimizar(original, "retrato.jpg")

    salva = Image.open(io.BytesIO(saida))
    assert salva.getexif().get(274) in (None, 1), "sobrou tag de rotação"
    assert salva.size == (300, 200), "pixels não foram endireitados"
