"""
Fotos dentro do laudo (RF04 — item do curto prazo).

POR QUE O LAUDO PRECISA DELAS
-----------------------------
O laudo é pré-diagnóstico que um profissional habilitado revisa e assina. Sem
a foto, ele assina uma tabela de números sem poder conferir o que foi
auditado — e a ressalva de "confirmar em campo" vira letra morta, porque não
há o que conferir à distância. Com a foto, o laudo passa a se auditar: quem
recebe vê o local, vê o piso, e vê onde as amostras foram tiradas.

SÓ AGORA FICOU SEGURO
---------------------
Este item esperava a anonimização. As fotos vêm de `dados/uploads/`, que já é
a versão com rosto e placa borrados — o original nunca tocou o disco (ver
`app/anonimizar.py`). Embutir foto no laudo antes disso seria distribuir
imagem de pedestre sem consentimento dentro de um documento que circula.

POR QUE EMBUTIDO, E REDUZIDO
----------------------------
Embutido porque o HTML volta na resposta da API e abre no celular do auditor
sem servidor e sem rede — `src="/uploads/..."` viraria imagem quebrada
justamente no documento que ele mostra ao cliente.

Reduzido porque esse HTML inteiro trafega em cada auditoria. Três fotos de
1280 px em base64 passam de 1 MB; a 700 px de largura o laudo continua
legível impresso em A4 e o peso cai para algo que o celular do auditor
carrega no 4G da rua.
"""

import base64
import io
from pathlib import Path

# Largura no laudo. A 700 px uma foto ocupa metade da largura útil de um A4 a
# ~180 dpi — nítida impressa, sem virar arquivo de megabytes.
LARGURA_MAX = 700
QUALIDADE = 72

# Mesmos papéis da tela de captura, na mesma ordem. Se mudar lá, muda aqui.
ROTULOS = ("Fachada e acesso", "Piso e soleira", "Porta e entrada")

# Cores das marcas de amostragem — as mesmas da tela, para o auditor
# reconhecer no laudo o que ele tocou no celular.
COR_TATIL = (34, 211, 238)
COR_ADJACENTE = (251, 191, 36)


def _marcar(imagem, marcas):
    """Desenha as marcas de amostragem sobre a foto.

    Vai gravado no pixel, não em HTML sobreposto: o laudo vira PDF e é
    impresso, e marca de CSS não sobrevive a nenhum dos dois.
    """
    from PIL import ImageDraw, ImageFont

    desenho = ImageDraw.Draw(imagem)
    largura, altura = imagem.size
    raio = max(6, int(min(largura, altura) * 0.022))

    # A fonte precisa acompanhar o tamanho da imagem: a padrão do Pillow tem
    # ~11 px fixos e vira poeira ilegível numa foto de 700 px de largura.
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
        # Contorno preto por baixo do texto: sem ele o rótulo branco some
        # sobre piso claro, que é a foto mais comum.
        desenho.text((x + raio + 8, y - tam // 2), rotulo, font=rotulo_fonte,
                     fill=(255, 255, 255), stroke_width=max(2, tam // 8),
                     stroke_fill=(0, 0, 0))
    return imagem


def _embutir(caminho: Path, marcas: list) -> str | None:
    """Uma foto reduzida como `data:` URI. `None` se não der para ler.

    Nunca levanta exceção: laudo sem foto ainda é laudo, e nada aqui pode
    impedir a emissão de um documento que o auditor já pagou para produzir.
    """
    try:
        from PIL import Image, ImageOps

        with Image.open(caminho) as arquivo:
            # Mesma armadilha de sempre: foto de celular em retrato guarda os
            # pixels deitados. Sem endireitar, o laudo sai com a foto de lado.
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
    """As duas amostras do contraste, se elas forem desta foto.

    Marcar onde a medida foi tirada é o que torna o número auditável: a
    Doutrina da imagem pede que dois auditores com a mesma foto cheguem ao
    mesmo valor, e sem ver os pontos ninguém consegue refazer a conta.
    """
    if not medida or medida.get("foto") != indice_foto:
        return []
    return [
        (medida["tatil"], COR_TATIL, "piso tátil"),
        (medida["adjacente"], COR_ADJACENTE, "piso adjacente"),
    ]


def preparar(caminhos: list, amostras_lrv: dict | None = None) -> list[dict]:
    """Fotos prontas para o laudo: rótulo, imagem embutida e legenda.

    `amostras_lrv` é o dicionário `lrv_amostras` do payload, para desenhar
    onde o contraste foi medido. Fotos ilegíveis simplesmente não entram.
    """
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
