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
import shutil
import sqlite3
import sys
import uuid
from contextlib import closing
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles

from . import rules, report, versao, vision

BASE = Path(__file__).resolve().parent.parent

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


# ---------------------------------------------------------------------------
# Banco: SQLite é um arquivo. Suficiente para o MVP inteiro.
# ---------------------------------------------------------------------------

def init_db():
    with closing(sqlite3.connect(BANCO)) as con:
        con.execute("""CREATE TABLE IF NOT EXISTS auditorias (
            id TEXT PRIMARY KEY,
            criado_em TEXT NOT NULL,
            local TEXT,
            auditor TEXT,
            indice REAL,
            classificacao TEXT,
            medicoes_json TEXT,
            resultado_json TEXT
        )""")
        con.commit()


init_db()


def salvar_auditoria(id_: str, medicoes: dict, resultado: dict):
    with closing(sqlite3.connect(BANCO)) as con:
        con.execute(
            "INSERT INTO auditorias VALUES (?,?,?,?,?,?,?,?)",
            (id_, datetime.now().isoformat(timespec="seconds"),
             resultado["local"], resultado.get("auditor"),
             resultado["indice_conformidade"], resultado["classificacao"],
             json.dumps(medicoes, ensure_ascii=False),
             json.dumps(resultado, ensure_ascii=False)))
        con.commit()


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
    return dados


@app.post("/api/auditar")
async def auditar(
    payload: str = Form(...),
    fotos: list[UploadFile] = File(default=[]),
):
    """Recebe medições (JSON) + fotos. Devolve o laudo completo.

    O campo `payload` é o JSON de medições que o app monta:
    inclinação lida pelo sensor, medidas digitadas e metadados.
    """
    medicoes = json.loads(payload)
    id_ = uuid.uuid4().hex[:12]

    # 1. Salva fotos
    caminhos = []
    for i, foto in enumerate(fotos[:3]):
        destino = UPLOADS / f"{id_}_{i}{Path(foto.filename or '.jpg').suffix}"
        with destino.open("wb") as f:
            shutil.copyfileobj(foto.file, f)
        caminhos.append(destino)

    # 2. Camada de visão (opcional — o sistema funciona sem ela)
    flags_visao = None
    if caminhos:
        deteccao = vision.detectar(caminhos)
        extra = vision.para_medicoes(deteccao)
        flags_visao = extra.pop("_flags_visao", None)
        for chave, valor in extra.items():
            medicoes.setdefault(chave, valor)

    # 3. Motor de regras — determinístico, é ele que produz o laudo
    resultado = rules.auditar(medicoes)
    resultado["id"] = id_
    if flags_visao:
        resultado["deteccao_visual"] = flags_visao

    # 4. Persiste e gera arquivos
    salvar_auditoria(id_, medicoes, resultado)
    report.salvar_html(resultado, LAUDOS / f"{id_}.html")
    report.salvar_json(resultado, LAUDOS / f"{id_}.json")

    return JSONResponse(resultado)


@app.get("/api/auditorias")
def listar():
    with closing(sqlite3.connect(BANCO)) as con:
        con.row_factory = sqlite3.Row
        linhas = con.execute(
            "SELECT id, criado_em, local, indice, classificacao "
            "FROM auditorias ORDER BY criado_em DESC LIMIT 100").fetchall()
    return [dict(l) for l in linhas]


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
