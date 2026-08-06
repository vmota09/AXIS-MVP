"""
Camada de visão — v0 com modelo de linguagem visual (VLM).

POR QUE ASSIM, E NÃO COM MODELO TREINADO
----------------------------------------
Treinar um detector exige dataset rotulado, o que leva semanas antes de haver
qualquer coisa demonstrável. Um VLM responde hoje, de graça, e é bom o
suficiente para responder "existe rampa? existe corrimão? existe piso tátil?".

Esta camada é DESCARTÁVEL POR PROJETO. No mês 3, quando o dataset próprio
estiver rotulado, você troca `detectar()` por uma chamada ao RF-DETR treinado
e nada mais no sistema muda. A assinatura da função é o contrato.

LIMITE DELIBERADO
-----------------
O VLM só responde PRESENÇA e CATEGORIA. Ele nunca estima medida numérica.
Medida vem do inclinômetro do celular, da trena ou do cálculo de LRV.
Isso mantém o número — a parte que vira laudo — fora do alcance de alucinação.

CUSTO
-----
Gemini 2.5 Flash-Lite: 1.000 requisições/dia no free tier, sem cartão.
Chave gratuita em https://aistudio.google.com/apikey
"""

import base64
import json
import os
from pathlib import Path

MODELO = os.getenv("AXIS_VLM_MODELO", "gemini-2.5-flash-lite")
ENDPOINT = ("https://generativelanguage.googleapis.com/v1beta/models/"
            "{modelo}:generateContent")

# Esquema fechado. O modelo só pode responder dentro disto — sem texto livre,
# sem número inventado. Campos desconhecidos devem voltar como null.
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
        "confianca":            {"type": "string",
                                 "enum": ["alta", "media", "baixa"]},
        "observacao":           {"type": "string"},
    },
    "required": ["tem_rampa", "tem_degrau_entrada", "tem_corrimao",
                 "tem_piso_tatil_alerta", "tem_sia", "confianca"],
}

PROMPT = """Você é um auditor técnico de acessibilidade analisando a fachada e
a entrada de um estabelecimento comercial brasileiro.

Sua ÚNICA tarefa é identificar a PRESENÇA ou AUSÊNCIA de elementos visíveis.

REGRAS ABSOLUTAS:
1. NUNCA estime medidas, dimensões, ângulos ou inclinações. Você não mede nada.
2. Se um elemento não for claramente visível, responda false — não suponha.
3. Se a imagem estiver escura, cortada ou ambígua, marque confianca = "baixa".
4. Responda apenas no esquema JSON solicitado.

DEFINIÇÕES:
- rampa: superfície inclinada contínua que vence desnível, não um degrau.
- degrau_entrada: qualquer degrau ou soleira elevada entre a calçada e a porta.
- piso_tatil_alerta: piso com relevo de pontos/bolinhas, sinaliza perigo.
- piso_tatil_direcional: piso com relevo de linhas/barras paralelas, indica caminho.
- sia: Símbolo Internacional de Acesso, a figura da pessoa em cadeira de rodas.
- obstaculos_na_calcada: postes, lixeiras, mesas, placas ou degraus na faixa de
  circulação da calçada."""


def _mime(caminho: Path) -> str:
    return {"png": "image/png", "webp": "image/webp"}.get(
        caminho.suffix.lower().lstrip("."), "image/jpeg")


def detectar(caminhos_imagens: list[str | Path],
             api_key: str | None = None) -> dict:
    """Analisa 1 a 3 imagens e devolve o dicionário de presença de elementos.

    Retorna sempre um dicionário. Em caso de falha, devolve `{"erro": ...}` —
    o sistema nunca deve quebrar por causa da camada de visão, porque o motor
    de regras funciona sem ela (todo campo ausente vira "não avaliado").
    """
    import urllib.request
    import urllib.error

    api_key = api_key or os.getenv("GEMINI_API_KEY")
    if not api_key:
        return {"erro": "GEMINI_API_KEY não configurada. "
                        "Pegue a chave grátis em https://aistudio.google.com/apikey"}

    partes = [{"text": PROMPT}]
    for caminho in caminhos_imagens[:3]:
        caminho = Path(caminho)
        partes.append({"inline_data": {
            "mime_type": _mime(caminho),
            "data": base64.b64encode(caminho.read_bytes()).decode(),
        }})

    corpo = json.dumps({
        "contents": [{"parts": partes}],
        "generationConfig": {
            "temperature": 0,                       # determinismo máximo
            "responseMimeType": "application/json",
            "responseSchema": ESQUEMA,
        },
    }).encode()

    req = urllib.request.Request(
        ENDPOINT.format(modelo=MODELO),
        data=corpo,
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
    )

    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            dados = json.loads(resp.read())
        texto = dados["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(texto)
    except urllib.error.HTTPError as e:
        return {"erro": f"HTTP {e.code}: {e.read().decode()[:300]}"}
    except Exception as e:  # noqa: BLE001
        return {"erro": f"{type(e).__name__}: {e}"}


def para_medicoes(deteccao: dict) -> dict:
    """Traduz a saída do VLM para as chaves que o motor de regras entende.

    Note o que NÃO é traduzido: nenhuma medida numérica. O VLM só ajuda a
    decidir quais critérios se aplicam e a preencher campos categóricos.
    """
    if "erro" in deteccao:
        return {}

    medicoes = {}

    if deteccao.get("macaneta_tipo") not in (None, "indeterminado"):
        medicoes["macaneta_tipo"] = deteccao["macaneta_tipo"]

    if deteccao.get("tem_sia") is not None:
        medicoes["sia_presente"] = bool(deteccao["tem_sia"])

    # Ausência de rampa somada a degrau na entrada é a barreira mais grave.
    # O motor trata isso pelo desnível medido; aqui só sinalizamos ao operador.
    medicoes["_flags_visao"] = {
        "tem_rampa": deteccao.get("tem_rampa"),
        "tem_degrau_entrada": deteccao.get("tem_degrau_entrada"),
        "tem_corrimao": deteccao.get("tem_corrimao"),
        "tem_piso_tatil_alerta": deteccao.get("tem_piso_tatil_alerta"),
        "obstaculos_na_calcada": deteccao.get("obstaculos_na_calcada"),
        "confianca": deteccao.get("confianca"),
    }
    return medicoes
