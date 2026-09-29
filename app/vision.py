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
Gemini 3.5 Flash-Lite: free tier sem cartão. O 2.5 saiu do ar para contas
novas em ago/2026 — a API responde 404 no modelo, não erro de chave, que é
um jeito confuso de descobrir isso. Trocar de modelo é mexer no contrato da
regra nº4: confira que o novo respeita `responseSchema` antes de subir.
Chave gratuita em https://aistudio.google.com/apikey
"""

import base64
import json
import os
import sys
from pathlib import Path

MODELO = os.getenv("AXIS_VLM_MODELO", "gemini-3.5-flash-lite")

# Espera entre tentativas, em segundos. Repetir na mesma hora não resolve
# sobrecarga do servidor: um 503 "high demand" responde igual dois
# milissegundos depois — foi o que aconteceu no primeiro uso real da bancada,
# com as 7 fotos do IFC falhando em sequência.
#
# Os intervalos crescem porque a fila do outro lado leva segundos para
# esvaziar, e param em 12 porque há alguém em campo segurando o celular: além
# de meio minuto de espera total, é melhor devolver "não avaliado" e deixar a
# pessoa seguir a auditoria do que travar a tela.
ESPERAS = (2, 5, 12)

# Segundos até desistir de uma chamada. Configurável porque rede de campo é
# pior que rede de escritório, e o padrão não pode ser calibrado para a melhor
# das duas.
TIMEOUT = int(os.getenv("AXIS_VLM_TIMEOUT", "90"))

# Maior lado da imagem enviada ao modelo, em pixels.
#
# POR QUE ENCOLHER: o VLM só responde PRESENÇA e CATEGORIA — ele não mede nada
# (regra nº4), então resolução de foto de celular é desperdício puro. Uma foto
# de 1600x900 vira ~500 KB de base64 no corpo da requisição; três delas fazem
# a chamada demorar o suficiente para estourar o timeout em rede ruim, que foi
# o que apareceu no primeiro uso real da bancada. Encolher corta o tempo de
# subida, gasta menos cota do free tier e não muda nenhuma resposta possível.
#
# 1536 é folgado para o que perguntamos: rampa, degrau, corrimão, piso tátil e
# SIA são elementos grandes no quadro. Se algum dia perguntarmos algo fino
# (textura de piso, por exemplo), este número tem que ser reavaliado junto.
#
# ARMADILHA JÁ ENCONTRADA: reduzir nem sempre reduz. Foto que já passou por
# compressão pesada (WhatsApp, por exemplo) fica MAIOR ao ser recomprimida em
# qualidade 85 — nas fotos do IFC, 22% a 29% maior. Por isso a função compara
# os dois tamanhos e envia o menor, em vez de confiar que redimensionar ajuda.
#
# NÃO AFETA MEDIÇÃO: o LRV é medido sobre o arquivo original, em memória, e
# nunca sobre o que é enviado ao modelo. Ver `app/main.py`.
LADO_MAXIMO_ENVIO = 1536

# Códigos que valem repetir. 429 é cota por minuto, 5xx é problema do
# servidor: os dois passam sozinhos. Fora desta lista, repetir só faz o
# auditor esperar em dobro por um erro que não vai mudar — chave inválida
# (401/403) e modelo inexistente (404) são assim.
CODIGOS_TRANSITORIOS = (429, 500, 502, 503, 504)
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
        # A norma exige corrimão dos DOIS lados. "Tem corrimão" sozinho já
        # levou auditoria a passar batido por rampa com corrimão de um lado só.
        "corrimao_ambos_lados": {"type": "boolean"},
        # Piso tátil existir não basta: gasto ou soltando perde a função.
        "piso_tatil_estado":    {"type": "string",
                                 "enum": ["bom", "desgastado", "quebrado",
                                          "ausente", "indeterminado"]},
        # Autoavaliação da foto. Alimenta o aviso de recaptura na tela — é
        # mais barato o auditor refazer em campo do que descobrir no laudo.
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

# O que se espera encontrar em cada foto. Mandar as três imagens sem dizer o
# que é cada uma faz o modelo procurar piso tátil na foto da porta e maçaneta
# na foto do chão — e responder "não tem" para as duas.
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
    """Bytes da imagem prontos para subir, encolhidos se forem grandes demais.

    Falha para o lado seguro: qualquer problema ao reduzir devolve o arquivo
    como está. Perder a análise porque o redimensionamento não deu certo seria
    trocar um problema pequeno por um grande.
    """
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

        # Só troca se realmente ficou menor. Ver a armadilha documentada acima.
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
    for i, caminho in enumerate(caminhos_imagens[:3]):
        caminho = Path(caminho)
        # O rótulo vai ANTES da imagem: é assim que o modelo associa um ao
        # outro. Depois da imagem, ele já processou sem contexto.
        partes.append({"text": PAPEL_DA_FOTO[i]})
        dados_imagem, mime = _preparar_envio(caminho)
        partes.append({"inline_data": {
            "mime_type": mime,
            "data": base64.b64encode(dados_imagem).decode(),
        }})

    corpo = json.dumps({
        "contents": [{"parts": partes}],
        "generationConfig": {
            # Reduz a variação, mas NÃO dá determinismo: medido em quatro
            # rodadas sobre as mesmas 14 fotos, uma delas alternou a resposta
            # em todas as quatro. Ver "Aferição da camada de visão".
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

    # Repete só em falha transitória, e ESPERANDO entre as tentativas — ver
    # ESPERAS. Erro permanente devolve na primeira, sem prender ninguém.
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
            # O servidor às vezes diz quanto esperar. Quando diz, ele sabe
            # melhor que a nossa tabela — mas com teto, para não virar refém.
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
    """Traduz a saída do VLM para as chaves que o motor de regras entende.

    Note o que NÃO é traduzido: nenhuma medida numérica. O VLM só ajuda a
    decidir quais critérios se aplicam e a preencher campos categóricos.
    """
    if "erro" in deteccao:
        return {}

    medicoes = {}

    # Confiança baixa NÃO alimenta critério. O modelo dizendo "não vi SIA"
    # numa foto que ele mesmo classificou como ruim vira uma não conformidade
    # que talvez não exista — e o auditor não tem como saber que aquilo veio
    # de um palpite. Os sinais continuam aparecendo como indicação no laudo.
    confiavel = deteccao.get("confianca") != "baixa"

    if confiavel and deteccao.get("macaneta_tipo") not in (None, "indeterminado"):
        medicoes["macaneta_tipo"] = deteccao["macaneta_tipo"]

    if confiavel and deteccao.get("tem_sia") is not None:
        medicoes["sia_presente"] = bool(deteccao["tem_sia"])

    # Ausência de rampa somada a degrau na entrada é a barreira mais grave.
    # O motor trata isso pelo desnível medido; aqui só sinalizamos ao operador.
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
