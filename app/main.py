"""
API do AXIS.

Um único serviço: serve o app de celular (PWA) e expõe os endpoints.
Não separe em microsserviços — equipe de duas pessoas não sustenta isso.

Rodar local:   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
Abrir no PC:   http://localhost:8000
Abrir no celular: http://SEU_IP_LOCAL:8000  (mesmo Wi-Fi)
"""

import json
import os
import sys
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse, Response
from fastapi.staticfiles import StaticFiles

from . import (anonimizar, banco, config, contraste, evidencia, exportar,
               rascunho, rules, report, versao, vision)

BASE = Path(__file__).resolve().parent.parent

# Carrega o `.env` ANTES de qualquer leitura de variável de ambiente — abaixo
# `_resolver_dados()` já consulta AXIS_DADOS. Em produção o arquivo não existe
# e as variáveis vêm do painel do serviço; ver `app/config.py`.
config.carregar_env(BASE / ".env")

# Diretório de dados configurável. Necessário porque alguns ambientes de
# hospedagem (e alguns sistemas de arquivos de rede) não permitem escrita de
# SQLite na pasta da aplicação. No Hugging Face Spaces o disco do contêiner é
# efêmero: só sobrevive a reinício o que estiver num volume montado. Monte o
# volume e defina AXIS_DADOS=/data para manter os laudos entre rebuilds.


def _preparar_pastas(raiz: Path) -> Path:
    """Cria as pastas de dados e confirma que dá para escrever nelas.

    A sonda de escrita existe porque `mkdir(exist_ok=True)` passa sem erro num
    volume montado somente-leitura — a falha só apareceria na hora de salvar o
    laudo, com o auditor em campo e a foto já tirada.
    """
    for pasta in (raiz, raiz / "uploads", raiz / "laudos"):
        pasta.mkdir(parents=True, exist_ok=True)
    sonda = raiz / ".escrita"
    sonda.write_text("ok", encoding="utf-8")
    sonda.unlink()
    return raiz


def _resolver_dados() -> Path:
    """Onde gravar. Cai para a pasta local se AXIS_DADOS não for gravável.

    Derrubar o serviço porque o volume veio errado seria trocar um problema de
    persistência por um de disponibilidade. O aviso vai para o stderr, que no
    Spaces aparece na aba Logs.
    """
    reserva = BASE / "dados"
    configurada = Path(os.getenv("AXIS_DADOS") or reserva)
    try:
        return _preparar_pastas(configurada)
    except OSError as e:
        if configurada == reserva:
            raise
        print(f"AVISO: AXIS_DADOS={configurada} não é gravável ({e}). "
              f"Usando {reserva} — os laudos NÃO sobrevivem a um reinício.",
              file=sys.stderr, flush=True)
        return _preparar_pastas(reserva)


DADOS = _resolver_dados()
UPLOADS = DADOS / "uploads"
LAUDOS = DADOS / "laudos"
BANCO = DADOS / "axis.db"

app = FastAPI(title="AXIS", version="0.1.0")

# SQLite por padrão; Postgres se DATABASE_URL existir. Ver `app/banco.py`.
BD = banco.abrir(BANCO)


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/saude")
def saude():
    return {"status": "ok", "versao": app.version}


@app.get("/api/versao")
def versao_em_execucao():
    """Qual commit está publicado. Ver `app/versao.py` para as fontes.

    Informa também onde os laudos estão sendo gravados. Se `dados` for
    diferente de `axis_dados`, o volume pedido não era gravável e o sistema
    caiu para o disco efêmero — nesse caso os laudos somem no próximo rebuild.
    """
    dados = versao.atual(app.version)
    dados["dados"] = str(DADOS)
    dados["axis_dados"] = os.getenv("AXIS_DADOS")
    dados["banco"] = BD.motor
    # Estado da camada de visão, sem expor a chave. Existe para responder em
    # campo a "o Gemini está ligado neste deploy?" sem abrir o log do servidor.
    dados["visao"] = config.estado_visao()
    return dados


async def _processar_fotos(id_: str, fotos: list) -> tuple[list, dict]:
    """Anonimiza, salva e analisa as fotos. Devolve (caminhos, achados).

    Isolado porque agora dois endpoints precisam disso: `/api/analisar`, que
    só olha as fotos, e `/api/auditar`, quando o auditor manda as fotos junto
    sem ter passado pela análise.
    """
    caminhos = []
    for i, foto in enumerate(fotos[:3]):
        destino = UPLOADS / f"{id_}_{i}{Path(foto.filename or '.jpg').suffix}"
        # A ordem importa (RNF05/LGPD): o original nunca toca o disco. Como a
        # camada de visão lê desses caminhos, é a versão borrada que sobe para
        # o Gemini. Ver `app/anonimizar.py`.
        seguro, _ = anonimizar.anonimizar(await foto.read(), destino.name)
        destino.write_bytes(seguro)
        caminhos.append(destino)

    achados = {"deteccao": None, "medicoes": {}, "flags": None}
    if caminhos:
        deteccao = vision.detectar(caminhos)
        extra = vision.para_medicoes(deteccao)
        achados["flags"] = extra.pop("_flags_visao", None)
        achados["medicoes"] = extra
        achados["deteccao"] = deteccao
    return caminhos, achados


@app.post("/api/analisar")
async def analisar(fotos: list[UploadFile] = File(default=[]),
                   lrv_amostras: str = Form(default="")):
    """Etapa 1: só as fotos. Devolve o que a imagem respondeu.

    Existe para o app poder perguntar ao auditor SÓ o que a foto não respondeu
    (regra nº7). Não cria auditoria, não grava no banco e não vira laudo — é
    material bruto até alguém pedir o documento.
    """
    if not fotos:
        return JSONResponse({"erro": "envie ao menos uma foto"}, status_code=400)

    id_ = uuid.uuid4().hex[:12]
    caminhos, achados = await _processar_fotos(id_, fotos)

    amostras = None
    if lrv_amostras:
        try:
            amostras = json.loads(lrv_amostras)
        except ValueError:
            amostras = None

    medida_lrv = None
    if amostras:
        medida_lrv = contraste.das_medicoes({"lrv_amostras": amostras}, caminhos)
        if medida_lrv and medida_lrv["confiavel"]:
            achados["medicoes"]["contraste_lrv_pontos"] = medida_lrv["valor"]

    rascunho.salvar(UPLOADS, id_, {
        "caminhos": [str(c) for c in caminhos],
        "medicoes": achados["medicoes"],
        "flags": achados["flags"],
        "deteccao": achados["deteccao"],
        "lrv_amostras": amostras,
        "medida_lrv": medida_lrv,
    })

    return JSONResponse({
        "rascunho": id_,
        **rascunho.resumir(achados["medicoes"], achados["flags"], medida_lrv),
    })


@app.post("/api/auditar")
async def auditar(
    payload: str = Form(...),
    fotos: list[UploadFile] = File(default=[]),
    rascunho_id: str = Form(default="", alias="rascunho"),
):
    """Recebe medições (JSON) e devolve o laudo completo.

    Dois caminhos de entrada:

    - com `rascunho`: o app já chamou `/api/analisar`, as fotos estão salvas e
      a visão já rodou. Nada é reprocessado — em especial, o Gemini não é
      chamado de novo, que é o que torna o fluxo de duas etapas barato.
    - sem `rascunho`: as fotos vêm aqui mesmo. É o caminho antigo, mantido
      porque o app pode gerar laudo sem passar pela análise (sem rede, com
      pressa, ou integrações que só conhecem este endpoint).
    """
    medicoes = json.loads(payload)
    id_ = uuid.uuid4().hex[:12]

    guardado = rascunho.carregar(UPLOADS, rascunho_id) if rascunho_id else None

    if guardado:
        caminhos = [Path(c) for c in guardado.get("caminhos", [])]
        flags_visao = guardado.get("flags")
        medida_lrv = guardado.get("medida_lrv")
        # setdefault: o que o auditor corrigiu na tela vence o que a foto
        # respondeu. A imagem propõe, a pessoa decide.
        for chave, valor in (guardado.get("medicoes") or {}).items():
            medicoes.setdefault(chave, valor)
        medicoes.setdefault("lrv_amostras", guardado.get("lrv_amostras"))
    else:
        caminhos, achados = await _processar_fotos(id_, fotos)
        flags_visao = achados["flags"]
        for chave, valor in achados["medicoes"].items():
            medicoes.setdefault(chave, valor)

        # Contraste de LRV medido na própria foto (VIS01). Colorimetria
        # determinística, não modelo — ver `app/contraste.py`. Só alimenta o
        # critério se a amostra passou nas travas de qualidade: amostra
        # estourada de sol produz número plausível e errado, e se ele passar
        # do limite o laudo atesta contraste inexistente (regra nº5).
        medida_lrv = contraste.das_medicoes(medicoes, caminhos) if caminhos else None
        if medida_lrv and medida_lrv["confiavel"]:
            medicoes.setdefault("contraste_lrv_pontos", medida_lrv["valor"])

    # Motor de regras — determinístico, é ele que produz o laudo
    resultado = rules.auditar(medicoes)
    resultado["id"] = id_
    if flags_visao:
        resultado["deteccao_visual"] = flags_visao
    # A Doutrina da imagem exige que medida vinda de foto declare origem e
    # ressalva no laudo. O bloco aparece mesmo quando a amostra foi reprovada:
    # o auditor precisa saber que a foto não serviu, senão lê "não avaliado" e
    # acha que esqueceu de tocar na tela.
    if medida_lrv:
        usada = (medida_lrv["confiavel"]
                 and medicoes.get("contraste_lrv_pontos") == medida_lrv["valor"])
        resultado["medidas_da_imagem"] = [{**medida_lrv, "usada": usada}]

    # Evidência fotográfica no laudo. Vem de UPLOADS, que já é a versão
    # anonimizada — este item esperava a anonimização justamente para não
    # distribuir rosto de pedestre dentro de um documento que circula.
    if caminhos:
        fotos_laudo = evidencia.preparar(caminhos, medicoes.get("lrv_amostras"))
        if fotos_laudo:
            resultado["fotos"] = fotos_laudo

    # Persiste e gera arquivos
    BD.salvar(id_, medicoes, resultado)
    html = report.gerar_html(resultado)
    (LAUDOS / f"{id_}.html").write_text(html, encoding="utf-8")
    report.salvar_json(resultado, LAUDOS / f"{id_}.json")

    # O HTML volta junto na resposta para o app poder oferecer o download na
    # hora. Em disco efêmero, essa cópia no celular do auditor pode ser a
    # única que sobra — ela não depende deste servidor continuar de pé.
    return JSONResponse({**resultado, "laudo_html": html})


@app.get("/api/auditorias")
def listar():
    """Histórico. `total` em zero significa banco vazio — depois de um restart
    em disco efêmero, é assim que a perda aparece para o app."""
    return {"total": BD.contar(), "banco": BD.motor, "auditorias": BD.listar()}


@app.get("/api/exportar/tudo")
def exportar_tudo():
    """Baixa tudo o que há no banco em um .zip: laudos, backup JSON e a
    planilha de calibração. É a saída de emergência contra o disco efêmero."""
    pacote = exportar.gerar_zip(BD.todas())
    nome = exportar.nome_arquivo()
    return Response(
        content=pacote, media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{nome}"'})


@app.get("/laudo/{id_}", response_class=HTMLResponse)
def ver_laudo(id_: str):
    caminho = LAUDOS / f"{id_}.html"
    if not caminho.exists():
        return HTMLResponse("<h1>Laudo não encontrado</h1>", status_code=404)
    return HTMLResponse(caminho.read_text(encoding="utf-8"))


@app.get("/laudo/{id_}/json")
def laudo_json(id_: str):
    caminho = LAUDOS / f"{id_}.json"
    if not caminho.exists():
        return JSONResponse({"erro": "não encontrado"}, status_code=404)
    return JSONResponse(json.loads(caminho.read_text(encoding="utf-8")))


@app.get("/laudo/{id_}/pdf")
def laudo_pdf(id_: str):
    """PDF sob demanda. Se WeasyPrint não estiver instalado, avisa em vez de
    quebrar — o HTML continua disponível e o navegador imprime em PDF."""
    origem = LAUDOS / f"{id_}.json"
    if not origem.exists():
        return JSONResponse({"erro": "não encontrado"}, status_code=404)
    destino = LAUDOS / f"{id_}.pdf"
    try:
        if not destino.exists():
            report.salvar_pdf(json.loads(origem.read_text(encoding="utf-8")), destino)
        return FileResponse(destino, media_type="application/pdf",
                            filename=f"laudo_axis_{id_}.pdf")
    except RuntimeError as e:
        return JSONResponse({"erro": str(e),
                             "alternativa": f"/laudo/{id_} e imprimir como PDF"},
                            status_code=501)


# PWA — deve ficar por último para não capturar as rotas de API
app.mount("/", StaticFiles(directory=BASE / "static", html=True), name="static")
