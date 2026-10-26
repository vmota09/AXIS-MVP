"""Camada de visão (Gemini via urllib). Descartável: trocar o modelo só mexe em `detectar()`."""

import base64
import json
import os
import sys
from pathlib import Path

MODELO = os.getenv("AXIS_VLM_MODELO", "gemini-3.5-flash-lite")

# Uma repetição só: no plano gratuito a resposta oscila de 8 s a mais de 1 min,
# e o auditor em campo não pode ficar minutos esperando. Pior caso ~85 s.
ESPERAS = (3,)

TIMEOUT = int(os.getenv("AXIS_VLM_TIMEOUT", "40"))

LADO_MAXIMO_ENVIO = 1536

CODIGOS_TRANSITORIOS = (429, 500, 502, 503, 504)
ENDPOINT = ("https://generativelanguage.googleapis.com/v1beta/models/"
            "{modelo}:generateContent")

# Só booleano e enum: o modelo nunca devolve número (regra nº4).
# `observacao` é texto livre e nunca chega ao laudo.
ESQUEMA = {
    "type": "object",
    "properties": {
        "tem_rampa":            {"type": "boolean"},
        "tem_degrau_entrada":   {"type": "boolean"},
        "tem_corrimao":         {"type": "boolean"},
        "tem_piso_tatil_alerta": {"type": "boolean"},
        "tem_piso_tatil_direcional": {"type": "boolean"},
        "tem_sia":              {"type": "boolean"},
        "macaneta_tipo":        {"type": "string",
                                 "enum": ["alavanca", "bola", "barra",
                                          "automatica", "indeterminado"]},
        "obstaculos_na_calcada": {"type": "boolean"},
        "corrimao_ambos_lados": {"type": "boolean"},
        # Piso tátil existir não basta: gasto ou soltando perde a função.
        "piso_tatil_estado":    {"type": "string",
                                 "enum": ["bom", "desgastado", "quebrado",
                                          "ausente", "indeterminado"]},
        "qualidade_imagem":     {"type": "string",
                                 "enum": ["boa", "escura", "estourada",
                                          "desfocada", "distante", "cortada"]},
        "confianca":            {"type": "string",
                                 "enum": ["alta", "media", "baixa"]},
        "observacao":           {"type": "string"},
    },
    "required": ["tem_rampa", "tem_degrau_entrada", "tem_corrimao",
                 "tem_piso_tatil_alerta", "tem_sia", "confianca",
                 "qualidade_imagem"],
}

PAPEL_DA_FOTO = (
    "FOTO 1 — fachada inteira: calçada, entrada e o conjunto do acesso.",
    "FOTO 2 — detalhe do piso: piso tátil, soleira e a superfície do chão.",
    "FOTO 3 — porta e entrada: folha da porta, maçaneta, vão e sinalização.",
)

PROMPT = """Você é um auditor técnico de acessibilidade analisando a fachada e
a entrada de um estabelecimento comercial brasileiro.

Sua ÚNICA tarefa é identificar a PRESENÇA ou AUSÊNCIA de elementos visíveis.

REGRAS ABSOLUTAS:
1. NUNCA estime medidas, dimensões, ângulos ou inclinações. Você não mede nada.
2. Se um elemento não for claramente visível, responda false — não suponha.
3. Se a imagem estiver escura, cortada ou ambígua, marque confianca = "baixa".
4. Responda apenas no esquema JSON solicitado.

DEFINIÇÕES:
- rampa: superfície inclinada CONTÍNUA que liga dois níveis e permite subir
  em cadeira de rodas. NÃO são rampa, e devem responder false:
  · meio-fio, mesmo com a guia rebaixada só parcialmente;
  · soleira ou faixa antiderrapante colada sobre piso plano;
  · caimento de drenagem ou piso levemente inclinado sem função de acesso.
  Se houver desnível entre dois pisos e NENHUMA superfície inclinada ligando
  os dois, responda false — a ausência de rampa é a informação útil ali.
- degrau_entrada: qualquer degrau ou soleira elevada entre a calçada e a porta.
- piso_tatil_alerta: piso com relevo de pontos/bolinhas, sinaliza perigo.
- piso_tatil_direcional: piso com relevo de linhas/barras paralelas, indica caminho.
- sia: Símbolo Internacional de Acesso, a figura da pessoa em cadeira de rodas.
- obstaculos_na_calcada: postes, lixeiras, mesas, placas ou degraus na faixa de
  circulação da calçada.
- corrimao_ambos_lados: só true se houver corrimão nos DOIS lados da rampa ou
  escada. Um lado só é false.
- piso_tatil_estado: "bom" íntegro e fixo; "desgastado" relevo achatado ou cor
  apagada; "quebrado" solto, faltando peças ou trincado; "ausente" não existe.
- qualidade_imagem: julgue a FOTO, não o local. "distante" quando o elemento
  aparece pequeno demais para julgar; "cortada" quando falta parte da cena.

As imagens vêm numeradas e cada uma tem um papel. Procure cada elemento na
foto onde ele deve aparecer, e não conclua "não existe" só porque ele não
está na foto errada."""


def _preparar_envio(caminho: Path) -> tuple[bytes, str]:
    """Bytes da imagem prontos para subir, encolhidos se forem grandes demais."""
    bruto = caminho.read_bytes()
    try:
        import io

        from PIL import Image, ImageOps

        with Image.open(io.BytesIO(bruto)) as arquivo:
            imagem = ImageOps.exif_transpose(arquivo).convert("RGB")
        if max(imagem.size) <= LADO_MAXIMO_ENVIO:
            return bruto, _mime(caminho)

        imagem.thumbnail((LADO_MAXIMO_ENVIO, LADO_MAXIMO_ENVIO), Image.LANCZOS)
        buffer = io.BytesIO()
        imagem.save(buffer, format="JPEG", quality=85, optimize=True)
        reduzida = buffer.getvalue()

        # PNG pequeno pode crescer ao virar JPEG; só troca se ficou menor.
        if len(reduzida) >= len(bruto):
            return bruto, _mime(caminho)
        return reduzida, "image/jpeg"
    except Exception as e:  # noqa: BLE001
        print(f"AVISO: não deu para reduzir {caminho.name} antes de enviar "
              f"({type(e).__name__}) — enviando como está", file=sys.stderr)
        return bruto, _mime(caminho)


def _mime(caminho: Path) -> str:
    return {"png": "image/png", "webp": "image/webp"}.get(
        caminho.suffix.lower().lstrip("."), "image/jpeg")


def detectar(caminhos_imagens: list[str | Path],
             api_key: str | None = None) -> dict:
    """Analisa 1 a 3 imagens e devolve o dicionário de presença de elementos."""
    import urllib.request
    import urllib.error

    api_key = api_key or os.getenv("GEMINI_API_KEY")
    if not api_key:
        return {"erro": "GEMINI_API_KEY não configurada. "
                        "Pegue a chave grátis em https://aistudio.google.com/apikey"}

    partes = [{"text": PROMPT}]
    for i, caminho in enumerate(caminhos_imagens[:3]):
        caminho = Path(caminho)
        partes.append({"text": PAPEL_DA_FOTO[i]})
        dados_imagem, mime = _preparar_envio(caminho)
        partes.append({"inline_data": {
            "mime_type": mime,
            "data": base64.b64encode(dados_imagem).decode(),
        }})

    corpo = json.dumps({
        "contents": [{"parts": partes}],
        "generationConfig": {
            "temperature": 0,
            "responseMimeType": "application/json",
            "responseSchema": ESQUEMA,
        },
    }).encode()

    req = urllib.request.Request(
        ENDPOINT.format(modelo=MODELO),
        data=corpo,
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
    )

    import time

    ultimo = None
    for numero, espera in enumerate((*ESPERAS, None), start=1):
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                dados = json.loads(resp.read())
            texto = dados["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(texto)
        except urllib.error.HTTPError as e:
            corpo_erro = e.read().decode()[:300]
            ultimo = {"erro": f"HTTP {e.code}: {corpo_erro}"}
            if e.code not in CODIGOS_TRANSITORIOS:
                return ultimo
            sugerido = e.headers.get("Retry-After") if e.headers else None
            if sugerido and sugerido.isdigit():
                espera = min(int(sugerido), 30) if espera is not None else None
        except Exception as e:  # noqa: BLE001
            ultimo = {"erro": f"{type(e).__name__}: {e}"}

        if espera is None:
            break
        print(f"AVISO: camada de visão falhou ({ultimo['erro'][:80]}) — "
              f"tentativa {numero} de {len(ESPERAS) + 1}, repetindo em "
              f"{espera}s", file=sys.stderr, flush=True)
        time.sleep(espera)

    return ultimo


def para_medicoes(deteccao: dict) -> dict:
    """Traduz a saída do VLM para as chaves que o motor de regras entende."""
    if "erro" in deteccao:
        return {}

    medicoes = {}

    confiavel = deteccao.get("confianca") != "baixa"

    if confiavel and deteccao.get("macaneta_tipo") not in (None, "indeterminado"):
        medicoes["macaneta_tipo"] = deteccao["macaneta_tipo"]

    if confiavel and deteccao.get("tem_sia") is not None:
        medicoes["sia_presente"] = bool(deteccao["tem_sia"])

    medicoes["_flags_visao"] = {
        "tem_rampa": deteccao.get("tem_rampa"),
        "tem_degrau_entrada": deteccao.get("tem_degrau_entrada"),
        "tem_corrimao": deteccao.get("tem_corrimao"),
        "corrimao_ambos_lados": deteccao.get("corrimao_ambos_lados"),
        "tem_piso_tatil_alerta": deteccao.get("tem_piso_tatil_alerta"),
        # Vinha sendo calculado pelo modelo e descartado aqui dentro.
        "tem_piso_tatil_direcional": deteccao.get("tem_piso_tatil_direcional"),
        "piso_tatil_estado": deteccao.get("piso_tatil_estado"),
        "obstaculos_na_calcada": deteccao.get("obstaculos_na_calcada"),
        "qualidade_imagem": deteccao.get("qualidade_imagem"),
        "confianca": deteccao.get("confianca"),
        "usada_em_criterio": confiavel,
    }
    return medicoes
