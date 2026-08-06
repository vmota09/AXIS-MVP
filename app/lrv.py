"""
Cálculo de contraste cromático (LRV) direto da imagem.

Este módulo é o exemplo mais claro de que boa parte do AXIS não precisa de IA.
LRV (Light Reflectance Value) é a luminância relativa da superfície numa escala
de 0 (preto absoluto) a 100 (branco absoluto). É matemática de colorimetria,
determinística e barata.

A NBR 16537 exige diferença mínima de 30 pontos de LRV entre o piso tátil e o
piso adjacente. Sem esse contraste, a sinalização é invisível para quem tem
baixa visão — que no Censo 2022 é o maior grupo: 7,9 milhões de pessoas com
dificuldade de enxergar.

Dependência: apenas Pillow e numpy. Nada de GPU, nada de modelo.
"""

from pathlib import Path

import numpy as np
from PIL import Image


def _srgb_para_linear(canal: np.ndarray) -> np.ndarray:
    """Remove a correção gama do sRGB (IEC 61966-2-1)."""
    return np.where(canal <= 0.04045,
                    canal / 12.92,
                    ((canal + 0.055) / 1.055) ** 2.4)


def lrv_de_rgb(r: float, g: float, b: float) -> float:
    """LRV de uma cor RGB (0–255). Retorna valor de 0 a 100.

    Usa os coeficientes de luminância da recomendação ITU-R BT.709,
    que é o padrão adotado nas normas de acessibilidade visual.
    """
    rgb = np.array([r, g, b], dtype=float) / 255.0
    lin = _srgb_para_linear(rgb)
    y = 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    return float(round(y * 100, 1))


def lrv_de_regiao(imagem: str | Path | Image.Image,
                  caixa: tuple[int, int, int, int] | None = None) -> float:
    """LRV médio de uma região da imagem.

    `caixa` é (esquerda, topo, direita, base) em pixels. Se None, usa a imagem
    inteira. Na integração com o detector, a caixa vem da bounding box.

    Usa a MEDIANA por canal, não a média: mediana resiste a reflexos, sombras
    e pixels saturados, que são comuns em foto de calçada sob sol forte.
    """
    img = Image.open(imagem) if not isinstance(imagem, Image.Image) else imagem
    img = img.convert("RGB")
    if caixa:
        img = img.crop(caixa)

    arr = np.asarray(img, dtype=float).reshape(-1, 3)
    r, g, b = np.median(arr, axis=0)
    return lrv_de_rgb(r, g, b)


def diferenca_lrv(imagem: str | Path | Image.Image,
                  caixa_a: tuple[int, int, int, int],
                  caixa_b: tuple[int, int, int, int]) -> dict:
    """Diferença de LRV entre duas regiões — o valor que a norma exige.

    Uso típico: caixa_a = piso tátil detectado, caixa_b = piso adjacente.
    """
    a = lrv_de_regiao(imagem, caixa_a)
    b = lrv_de_regiao(imagem, caixa_b)
    return {
        "lrv_a": a,
        "lrv_b": b,
        "diferenca": round(abs(a - b), 1),
    }


if __name__ == "__main__":
    # Sanidade: preto e branco puros
    assert lrv_de_rgb(0, 0, 0) == 0.0
    assert lrv_de_rgb(255, 255, 255) == 100.0
    print("preto :", lrv_de_rgb(0, 0, 0))
    print("branco:", lrv_de_rgb(255, 255, 255))
    print("cinza médio :", lrv_de_rgb(128, 128, 128))
    print("amarelo tátil:", lrv_de_rgb(255, 204, 0))
    print("concreto     :", lrv_de_rgb(150, 150, 145))
    print("diferença amarelo/concreto:",
          round(abs(lrv_de_rgb(255, 204, 0) - lrv_de_rgb(150, 150, 145)), 1))
