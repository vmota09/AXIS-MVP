"""
Anonimização de rosto e placa nas fotos de auditoria (RNF05 / LGPD).

POR QUE ANTES DE SALVAR, E NÃO DEPOIS
-------------------------------------
Foto de fachada pega pedestre e carro estacionado sem que o auditor perceba.
São dados pessoais de quem nunca consentiu com nada. Anonimizar depois de
gravar não resolve: o original já esteve em disco, já pôde ir para backup e
já pôde ser servido. Por isso a única foto que chega ao disco é a borrada —
e, como `app/vision.py` lê do disco, é também a única que chega ao Gemini.

POR QUE HAAR CASCADE, E NÃO MAIS UM MODELO
------------------------------------------
É detector clássico, roda em CPU em milissegundos, não baixa peso da internet
e vem junto com o OpenCV (Apache 2.0 — compatível com uso comercial fechado,
ao contrário do Ultralytics YOLO). Não estamos reconhecendo ninguém: só
achando onde borrar. Errar para mais (borrar demais) não custa nada aqui.

LIMITE HONESTO — LEIA ANTES DE PROMETER LGPD A CLIENTE
------------------------------------------------------
Haar cascade erra. Perde rosto de perfil forte, de máscara, muito pequeno ou
contra a luz. A cascata de placa que vem no OpenCV foi treinada em placa
russa, que não tem a proporção da placa Mercosul — ela ajuda, não garante.
Isto é redução de risco, não conformidade certificada. Enquanto for assim, a
tela de captura deve seguir orientando o auditor a não fotografar pessoas.

Este módulo não levanta exceção para o chamador. Foto que não pôde ser
analisada é salva como veio, com aviso no stderr: travar a auditoria em campo
por causa da anonimização seria trocar um risco de privacidade por perder o
trabalho inteiro do auditor, que já está na rua com o celular na mão.
"""

import io
import sys
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps

# Rosto de frente, rosto de perfil e placa de veículo. As três cascatas vêm
# empacotadas com o OpenCV; nenhuma é baixada em tempo de execução.
CASCATAS = (
    "haarcascade_frontalface_default.xml",
    "haarcascade_profileface.xml",
    "haarcascade_russian_plate_number.xml",
)

# Menor região considerada, em pixels. Abaixo disso é ruído de textura, não
# rosto — e borrar ruído em foto de calçada tira detalhe que o laudo usa.
MINIMO_PX = 24

# A caixa do Haar corta rente ao rosto e deixa cabelo, queixo e orelha de
# fora. A margem cobre isso; borrar um pouco mais nunca é o erro caro.
MARGEM = 0.25

# Quantos blocos de mosaico no lado maior da região. Menos blocos, menos
# informação sobrevive.
BLOCOS = 6

_classificadores_cache = None


def _aviso(mensagem: str) -> None:
    """Mesmo canal de aviso do resto do sistema (stderr aparece no log do host)."""
    print(f"AVISO: anonimização — {mensagem}", file=sys.stderr, flush=True)


def _classificadores():
    """Carrega as cascatas uma vez. Devolve lista vazia se o OpenCV faltar.

    O import é tardio de propósito: `app.main` importa este módulo no boot, e
    uma instalação de OpenCV quebrada não pode impedir o serviço de subir.
    """
    global _classificadores_cache
    if _classificadores_cache is not None:
        return _classificadores_cache

    try:
        import cv2
    except ImportError:
        _aviso("OpenCV não instalado — as fotos vão para o disco SEM borrar. "
               "Instale com: pip install 'opencv-python-headless<5'")
        _classificadores_cache = []
        return _classificadores_cache

    # O OpenCV 5 removeu o CascadeClassifier e as cascatas empacotadas. Sem
    # aviso explícito, um `pip install` desatento derrubaria a anonimização em
    # silêncio — que é exatamente a falha que não se pode ter aqui.
    if not hasattr(cv2, "CascadeClassifier"):
        _aviso(f"OpenCV {cv2.__version__} não tem CascadeClassifier. "
               "Fixe a versão: pip install 'opencv-python-headless<5'")
        _classificadores_cache = []
        return _classificadores_cache

    carregadas = []
    for nome in CASCATAS:
        caminho = Path(cv2.data.haarcascades) / nome
        classificador = cv2.CascadeClassifier(str(caminho))
        if classificador.empty():
            _aviso(f"cascata {nome} não carregou de {caminho}")
            continue
        carregadas.append(classificador)

    if not carregadas:
        _aviso("nenhuma cascata carregou — as fotos vão para o disco SEM borrar")
    _classificadores_cache = carregadas
    return carregadas


def detectar_regioes(imagem: Image.Image) -> list[tuple[int, int, int, int]]:
    """Onde há rosto ou placa. Devolve caixas (esquerda, topo, direita, base).

    Já com a margem aplicada e recortada aos limites da imagem, pronta para
    `borrar_regioes`. Sem detector disponível, devolve lista vazia.
    """
    import numpy as np

    classificadores = _classificadores()
    if not classificadores:
        return []

    import cv2

    cinza = cv2.cvtColor(np.asarray(imagem.convert("RGB")), cv2.COLOR_RGB2GRAY)
    # Equalizar o histograma é o que faz o Haar sobreviver a foto de fachada
    # contra o sol, que é a condição normal de uma captura de campo.
    cinza = cv2.equalizeHist(cinza)
    largura, altura = imagem.size

    regioes = []
    for classificador in classificadores:
        achados = classificador.detectMultiScale(
            cinza, scaleFactor=1.1, minNeighbors=5,
            minSize=(MINIMO_PX, MINIMO_PX))
        for x, y, w, h in achados:
            folga_x, folga_y = int(w * MARGEM), int(h * MARGEM)
            regioes.append((
                max(0, int(x) - folga_x),
                max(0, int(y) - folga_y),
                min(largura, int(x + w) + folga_x),
                min(altura, int(y + h) + folga_y),
            ))
    return regioes


def borrar_regioes(imagem: Image.Image,
                   regioes: list[tuple[int, int, int, int]]) -> Image.Image:
    """Destrói o conteúdo das caixas. Determinístico e sem volta.

    Mosaico primeiro, desfoque depois. Só desfoque gaussiano é reversível o
    bastante para um rosto continuar reconhecível por quem sabe o que fazer;
    reduzir a região a poucos blocos joga a informação fora de verdade. O
    gaussiano por cima serve só para não deixar a borda quadriculada, que num
    laudo entregue ao cliente parece defeito.
    """
    resultado = imagem.copy()
    for caixa in regioes:
        esquerda, topo, direita, base = caixa
        if direita <= esquerda or base <= topo:
            continue
        recorte = resultado.crop(caixa)
        lado = max(1, max(recorte.size) // BLOCOS)
        mosaico = recorte.resize(
            (max(1, recorte.width // lado), max(1, recorte.height // lado)),
            Image.NEAREST,
        ).resize(recorte.size, Image.NEAREST)
        resultado.paste(mosaico.filter(ImageFilter.GaussianBlur(lado / 2)), caixa)
    return resultado


def anonimizar(dados: bytes, origem: str = "") -> tuple[bytes, dict]:
    """Borra rosto e placa. Devolve (bytes_para_salvar, relatório).

    Nunca levanta exceção: se qualquer etapa falhar, devolve `dados` sem
    tocar — foto original salva é melhor que auditoria perdida — e registra o
    motivo no relatório e no stderr.

    O relatório é `{"regioes": int, "aplicada": bool, "erro": str | None}` e
    existe para o teste e para o log; nada no laudo depende dele.
    """
    relatorio = {"regioes": 0, "aplicada": False, "erro": None}
    rotulo = origem or "foto"

    try:
        imagem = Image.open(io.BytesIO(dados))
        imagem.load()
        # Antes do exif_transpose: ele devolve uma imagem nova, com `format`
        # em None. Ler o formato depois dele salvaria todo PNG como JPEG.
        formato = imagem.format
        # Foto de celular em retrato guarda os pixels deitados mais uma tag
        # EXIF mandando girar. O Haar procura rosto em pé: sem endireitar
        # antes, a detecção falha no caso MAIS comum de campo. Endireitar
        # resolve também a orientação da cópia salva, que sai sem EXIF.
        imagem = ImageOps.exif_transpose(imagem)
    except Exception as e:  # noqa: BLE001
        relatorio["erro"] = f"{type(e).__name__}: {e}"
        _aviso(f"{rotulo} não é imagem legível ({relatorio['erro']}) — "
               "salva como veio")
        return dados, relatorio

    try:
        regioes = detectar_regioes(imagem)
    except Exception as e:  # noqa: BLE001
        relatorio["erro"] = f"{type(e).__name__}: {e}"
        _aviso(f"{rotulo}: detecção falhou ({relatorio['erro']}) — "
               "salva como veio, PODE CONTER ROSTO OU PLACA")
        return dados, relatorio

    relatorio["regioes"] = len(regioes)
    if not regioes:
        # Silêncio de propósito: a maioria das fotos de fachada não tem
        # ninguém, e um aviso por foto afogaria no log os avisos que importam
        # (detector quebrado, OpenCV ausente) — que esses sim são ruidosos.
        return dados, relatorio

    try:
        # Paleta, CMYK e afins não sobrevivem ao desfoque nem ao JPEG. Só as
        # fotos borradas passam por aqui, então a conversão não toca no caso
        # comum de foto sem ninguém.
        if imagem.mode not in ("RGB", "L"):
            imagem = imagem.convert("RGB")
        borrada = borrar_regioes(imagem, regioes)
        buffer = io.BytesIO()
        # Qualidade alta porque a mesma foto alimenta o cálculo de LRV, que lê
        # cor de piso — recompressão agressiva mexeria no número do laudo.
        borrada.save(buffer, format=formato or "JPEG", quality=95)
    except Exception as e:  # noqa: BLE001
        relatorio["erro"] = f"{type(e).__name__}: {e}"
        _aviso(f"{rotulo}: falha ao gravar a versão borrada "
               f"({relatorio['erro']}) — salva como veio, PODE CONTER "
               "ROSTO OU PLACA")
        return dados, relatorio

    relatorio["aplicada"] = True
    return buffer.getvalue(), relatorio
