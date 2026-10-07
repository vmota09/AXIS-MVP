"""Fotos dentro do laudo."""

import base64
import io

import pytest
from PIL import Image

from app import evidencia, report


def foto(tmp_path, nome="f.jpg", tamanho=(1280, 960), cor=(180, 170, 160)):
    caminho = tmp_path / nome
    Image.new("RGB", tamanho, cor).save(caminho, quality=90)
    return caminho


def peso_kb(uri):
    return len(base64.b64decode(uri.split(",", 1)[1])) / 1024


# 1. A foto entra, reduzida e autocontida

def test_embute_como_data_uri(tmp_path):
    fotos = evidencia.preparar([foto(tmp_path)])
    assert len(fotos) == 1
    assert fotos[0]["uri"].startswith("data:image/jpeg;base64,")


def test_reduz_a_largura(tmp_path):
    uri = evidencia.preparar([foto(tmp_path)])[0]["uri"]
    img = Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1])))
    assert img.width == evidencia.LARGURA_MAX


def test_nao_amplia_foto_pequena(tmp_path):
    # Ampliar não acrescenta informação, só peso.
    uri = evidencia.preparar([foto(tmp_path, tamanho=(320, 240))])[0]["uri"]
    img = Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1])))
    assert img.width == 320


def test_tres_fotos_cabem_no_orcamento(tmp_path):
    fotos = [foto(tmp_path, f"{i}.jpg", cor=(40*i+60, 120, 200-30*i)) for i in range(3)]
    total = sum(peso_kb(f["uri"]) for f in evidencia.preparar(fotos))
    assert total < 400, f"registro fotográfico ficou com {total:.0f} KB"


def test_rotula_cada_foto_pelo_papel(tmp_path):
    fotos = evidencia.preparar([foto(tmp_path, f"{i}.jpg") for i in range(3)])
    assert [f["rotulo"] for f in fotos] == list(evidencia.ROTULOS)


def test_foto_de_celular_deitada_entra_em_pe(tmp_path):
    caminho = tmp_path / "retrato.jpg"
    exif = Image.Exif(); exif[274] = 6
    Image.new("RGB", (400, 300), (200, 190, 180)).rotate(90, expand=True).save(
        caminho, exif=exif, quality=90)

    uri = evidencia.preparar([caminho])[0]["uri"]
    img = Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1])))
    assert img.width > img.height, "a foto entrou deitada no laudo"


# 2. Nada aqui pode impedir o laudo de sair

def test_foto_corrompida_e_simplesmente_pulada(tmp_path):
    ruim = tmp_path / "ruim.jpg"
    ruim.write_bytes(b"isto nao e uma imagem")
    fotos = evidencia.preparar([ruim, foto(tmp_path, "boa.jpg")])
    assert len(fotos) == 1


def test_arquivo_ausente_nao_estoura(tmp_path):
    assert evidencia.preparar([tmp_path / "nao_existe.jpg"]) == []


def test_sem_fotos_o_laudo_nao_ganha_secao():
    assert report.bloco_fotos([]) == ""
    assert report.bloco_fotos(None) == ""


# 3. As marcas de amostragem — é o que torna o LRV auditável

AMOSTRAS = {"foto": 1, "tatil": [0.3, 0.5], "adjacente": [0.7, 0.5]}


def test_marca_onde_o_contraste_foi_medido(tmp_path):
    fotos = evidencia.preparar(
        [foto(tmp_path, "a.jpg"), foto(tmp_path, "b.jpg")], AMOSTRAS)
    assert fotos[0]["tem_marcas"] is False
    assert fotos[1]["tem_marcas"] is True


def test_a_marca_altera_os_pixels(tmp_path):
    # Marca desenhada no pixel, não em CSS: o laudo vira PDF e é impresso.
    caminhos = [foto(tmp_path, "a.jpg"), foto(tmp_path, "b.jpg")]
    sem = evidencia.preparar(caminhos)[1]["uri"]
    com = evidencia.preparar(caminhos, AMOSTRAS)[1]["uri"]
    assert sem != com


def test_amostras_de_outra_foto_nao_marcam_esta(tmp_path):
    fotos = evidencia.preparar([foto(tmp_path)], {**AMOSTRAS, "foto": 2})
    assert fotos[0]["tem_marcas"] is False


def test_o_laudo_declara_a_anonimizacao(tmp_path):
    html = report.bloco_fotos(evidencia.preparar([foto(tmp_path)]))
    assert "borrados" in html
    assert "não é infalível" in html
