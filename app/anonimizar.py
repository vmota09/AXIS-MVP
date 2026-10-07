"""Borra rosto e placa antes de a foto ir ao disco (RNF05 / LGPD).

Haar cascade do OpenCV, travado em <5 (o 5 removeu as cascatas). Nunca
bloqueia a auditoria: se falhar, a foto passa e um AVISO vai ao log.
"""

import io
import sys
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps

CASCATAS = (
    "haarcascade_frontalface_default.xml",
    "haarcascade_profileface.xml",
    "haarcascade_russian_plate_number.xml",
)

MINIMO_PX = 24

MARGEM = 0.25

BLOCOS = 6       # mosaico antes do desfoque: só gaussiano é reversível demais

_classificadores_cache = None


def _aviso(mensagem: str) -> None:
    """Mesmo canal de aviso do resto do sistema (stderr aparece no log do host)."""
    print(f"AVISO: anonimização — {mensagem}", file=sys.stderr, flush=True)


def _classificadores():
    """Carrega as cascatas uma vez."""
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
    """Onde há rosto ou placa."""
    import numpy as np

    classificadores = _classificadores()
    if not classificadores:
        return []

    import cv2

    cinza = cv2.cvtColor(np.asarray(imagem.convert("RGB")), cv2.COLOR_RGB2GRAY)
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
    """Destrói o conteúdo das caixas."""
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
    """Borra rosto e placa."""
    relatorio = {"regioes": 0, "aplicada": False, "erro": None}
    rotulo = origem or "foto"

    try:
        imagem = Image.open(io.BytesIO(dados))
        imagem.load()
        formato = imagem.format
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
        return dados, relatorio

    try:
        if imagem.mode not in ("RGB", "L"):
            imagem = imagem.convert("RGB")
        borrada = borrar_regioes(imagem, regioes)
        buffer = io.BytesIO()
        borrada.save(buffer, format=formato or "JPEG", quality=95)
    except Exception as e:  # noqa: BLE001
        relatorio["erro"] = f"{type(e).__name__}: {e}"
        _aviso(f"{rotulo}: falha ao gravar a versão borrada "
               f"({relatorio['erro']}) — salva como veio, PODE CONTER "
               "ROSTO OU PLACA")
        return dados, relatorio

    relatorio["aplicada"] = True
    return buffer.getvalue(), relatorio
