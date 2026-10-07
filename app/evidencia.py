"""Fotos dentro do laudo (RF04 — item do curto prazo)."""

import base64
import io
from pathlib import Path

LARGURA_MAX = 700
QUALIDADE = 72

# Mesmos papéis da tela de captura, na mesma ordem. Se mudar lá, muda aqui.
ROTULOS = ("Fachada e acesso", "Piso e soleira", "Porta e entrada")

COR_TATIL = (34, 211, 238)
COR_ADJACENTE = (251, 191, 36)


def _marcar(imagem, marcas):
    """Desenha as marcas de amostragem sobre a foto."""
    from PIL import ImageDraw, ImageFont

    desenho = ImageDraw.Draw(imagem)
    largura, altura = imagem.size
    raio = max(6, int(min(largura, altura) * 0.022))

    tam = max(11, int(min(largura, altura) * 0.038))
    try:
        rotulo_fonte = ImageFont.truetype("DejaVuSans-Bold.ttf", tam)
    except OSError:
        try:
            rotulo_fonte = ImageFont.truetype(
                "/System/Library/Fonts/Supplemental/Arial Bold.ttf", tam)
        except OSError:
            rotulo_fonte = ImageFont.load_default()

    for ponto, cor, rotulo in marcas:
        x, y = int(ponto[0] * largura), int(ponto[1] * altura)
        # Halo branco por baixo: sobre foto escura um círculo colorido some.
        desenho.ellipse([x-raio-3, y-raio-3, x+raio+3, y+raio+3],
                        outline=(255, 255, 255), width=3)
        desenho.ellipse([x-raio, y-raio, x+raio, y+raio], outline=cor, width=3)
        desenho.line([(x-raio//2, y), (x+raio//2, y)], fill=cor, width=2)
        desenho.line([(x, y-raio//2), (x, y+raio//2)], fill=cor, width=2)
        desenho.text((x + raio + 8, y - tam // 2), rotulo, font=rotulo_fonte,
                     fill=(255, 255, 255), stroke_width=max(2, tam // 8),
                     stroke_fill=(0, 0, 0))
    return imagem


def _embutir(caminho: Path, marcas: list) -> str | None:
    """Uma foto reduzida como `data:` URI."""
    try:
        from PIL import Image, ImageOps

        with Image.open(caminho) as arquivo:
            imagem = ImageOps.exif_transpose(arquivo).convert("RGB")

        if imagem.width > LARGURA_MAX:
            altura = round(imagem.height * LARGURA_MAX / imagem.width)
            imagem = imagem.resize((LARGURA_MAX, altura), Image.LANCZOS)

        if marcas:
            imagem = _marcar(imagem, marcas)

        buffer = io.BytesIO()
        imagem.save(buffer, format="JPEG", quality=QUALIDADE, optimize=True)
        return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()
    except Exception:  # noqa: BLE001
        return None


def _marcas_de_lrv(medida: dict | None, indice_foto: int) -> list:
    """As duas amostras do contraste, se elas forem desta foto."""
    if not medida or medida.get("foto") != indice_foto:
        return []
    return [
        (medida["tatil"], COR_TATIL, "piso tátil"),
        (medida["adjacente"], COR_ADJACENTE, "piso adjacente"),
    ]


def preparar(caminhos: list, amostras_lrv: dict | None = None) -> list[dict]:
    """Fotos prontas para o laudo."""
    prontas = []
    for i, caminho in enumerate(caminhos[:3]):
        uri = _embutir(Path(caminho), _marcas_de_lrv(amostras_lrv, i))
        if uri:
            prontas.append({
                "rotulo": ROTULOS[i] if i < len(ROTULOS) else f"Foto {i+1}",
                "uri": uri,
                "tem_marcas": bool(_marcas_de_lrv(amostras_lrv, i)),
            })
    return prontas
