"""API do AXIS."""

import hashlib
import json
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, File, Form, Request, Response, UploadFile
from fastapi.responses import (HTMLResponse, JSONResponse, FileResponse,
                               RedirectResponse, Response)
from fastapi.staticfiles import StaticFiles

from . import (anonimizar, banco, config, contas, contraste, email_envio,
               evidencia, exportar, limite, rascunho, report, responsavel,
               rules, saneamento, versao, vision)

BASE = Path(__file__).resolve().parent.parent

LIMITE_FOTO_BYTES = 25 * 1024 * 1024

# A suíte define AXIS_SEM_ENV para o `.env` local não alterar os testes.
if not os.getenv("AXIS_SEM_ENV"):
    config.carregar_env(BASE / ".env")


def _preparar_pastas(raiz: Path) -> Path:
    """Cria as pastas de dados e confirma que dá para escrever nelas."""
    for pasta in (raiz, raiz / "uploads", raiz / "laudos"):
        pasta.mkdir(parents=True, exist_ok=True)
    sonda = raiz / ".escrita"
    sonda.write_text("ok", encoding="utf-8")
    sonda.unlink()
    return raiz


def _resolver_dados() -> Path:
    """Pasta de dados. Se AXIS_DADOS não for gravável, cai para a local com aviso."""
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

LIMITADOR = limite.Limitador()
MINUTO = 60.0

LIMITES = {
    "login_ip": (20, 15 * MINUTO),
    "login_email": (10, 15 * MINUTO),
    "cadastro_ip": (5, 60 * MINUTO),
    "recuperar_ip": (5, 60 * MINUTO),
    "recuperar_email": (3, 60 * MINUTO),
    "token_ip": (20, 15 * MINUTO),      # verificar e redefinir
}


def _dentro_do_limite(tipo: str, valor: str) -> bool:
    maximo, janela = LIMITES[tipo]
    return LIMITADOR.permitir(f"{tipo}:{valor}", maximo, janela)


def _muitas_tentativas() -> JSONResponse:
    return JSONResponse(
        {"erro": "muitas tentativas seguidas. Aguarde alguns minutos e tente "
                 "de novo."}, status_code=429)


# Rotas sem login. Todo o resto exige sessão, então rota nova nasce fechada.
ABERTAS = {
    "/api/saude", "/api/login", "/api/sessao", "/login", "/login.html",
    "/api/cadastrar", "/cadastrar", "/cadastrar.html",
    "/api/verificar", "/verificar", "/verificar.html",
    "/api/recuperar", "/recuperar", "/recuperar.html",
    "/api/redefinir", "/redefinir", "/redefinir.html",
    "/privacidade",
}
PREFIXOS_ABERTOS = ("/icons/", "/manifest.webmanifest", "/favicon.ico", "/auth.css",
                    "/senha.js")


@app.middleware("http")
async def exigir_sessao(request: Request, chamar):
    """Bloqueia quem não está logado."""
    caminho = request.url.path
    aberta = (caminho in ABERTAS
              or caminho.startswith(PREFIXOS_ABERTOS)
              or request.method == "OPTIONS")
    if aberta or contas.usuario_da_sessao(request.cookies.get(contas.COOKIE)):
        return await chamar(request)

    if caminho.startswith("/api/") or caminho.startswith("/laudo/"):
        return JSONResponse({"erro": "sessão expirada ou ausente"},
                            status_code=401)
    return RedirectResponse("/login", status_code=303)


def _usuario(request: Request | None) -> str:
    """E-mail de quem está logado, ou "" (nunca None, que no banco significa "sem filtro")."""
    if request is None:      # chamada direta da função, fora do HTTP (testes)
        return ""
    return contas.usuario_da_sessao(request.cookies.get(contas.COOKIE)) or ""


@app.get("/login", response_class=HTMLResponse)
def tela_de_login():
    """Rota explícita porque o `StaticFiles` está montado na raiz e só serviria `/login.html`."""
    arquivo = BASE / "static" / "login.html"
    if not arquivo.is_file():
        return HTMLResponse("<h1>AXIS</h1><p>Tela de login ausente.</p>",
                            status_code=500)
    return HTMLResponse(arquivo.read_text(encoding="utf-8"))


@app.post("/api/login")
async def entrar(request: Request, usuario: str = Form(...),
                 senha: str = Form(...)):
    """Confere a senha e devolve o cookie de sessão."""
    email = contas.normalizar_email(usuario) or usuario.strip().lower()
    if not (_dentro_do_limite("login_ip", limite.ip_do_cliente(request))
            and _dentro_do_limite("login_email", email)):
        return _muitas_tentativas()
    guardado = BD.hash_do_usuario(email)
    if not guardado or not contas.senha_confere(senha, guardado):
        return JSONResponse({"erro": "e-mail ou senha incorretos"},
                            status_code=401)

    perfil = BD.usuario(email)
    if perfil and not perfil["email_verificado"]:
        return JSONResponse(
            {"erro": "e-mail ainda não verificado",
             "email_nao_verificado": True},
            status_code=403)

    resposta = JSONResponse({"usuario": email})
    resposta.set_cookie(
        contas.COOKIE, contas.criar_sessao(email),
        max_age=contas.DURACAO_SESSAO,
        httponly=True,          # JavaScript da página não lê o cookie
        samesite="lax",         # não viaja em requisição de outro site
        secure=bool(os.getenv("AXIS_COOKIE_SEGURO")),
    )
    return resposta


@app.post("/api/sair")
def sair():
    resposta = JSONResponse({"ok": True})
    resposta.delete_cookie(contas.COOKIE)
    return resposta


@app.get("/api/sessao")
def sessao(request: Request):
    """Quem está logado. A tela usa isto para decidir o que mostrar."""
    email = contas.usuario_da_sessao(request.cookies.get(contas.COOKIE))
    perfil = BD.usuario(email) if email else None
    return {"usuario": email, "autenticado": email is not None,
            "perfil": perfil, "ha_usuarios": BD.contar_usuarios() > 0,
            "email_modo_dev": not email_envio.smtp_configurado(),
            "recuperacao_disponivel": _recuperacao_disponivel()}


def _pagina(nome: str) -> HTMLResponse:
    """Serve um HTML de `static/` por uma rota sem extensão."""
    arquivo = BASE / "static" / f"{nome}.html"
    if not arquivo.is_file():
        return HTMLResponse(f"<h1>AXIS</h1><p>Página {nome} ausente.</p>",
                            status_code=500)
    return HTMLResponse(arquivo.read_text(encoding="utf-8"))


@app.get("/cadastrar", response_class=HTMLResponse)
def tela_cadastro():
    return _pagina("cadastrar")


@app.get("/verificar", response_class=HTMLResponse)
def tela_verificar():
    return _pagina("verificar")


@app.get("/recuperar", response_class=HTMLResponse)
def tela_recuperar():
    return _pagina("recuperar")


@app.get("/redefinir", response_class=HTMLResponse)
def tela_redefinir():
    return _pagina("redefinir")


@app.get("/privacidade", response_class=HTMLResponse)
def tela_privacidade():
    """Termos de uso e política de privacidade."""
    resposta = _pagina("privacidade")
    contato = (os.getenv("AXIS_CONTATO") or "").strip()
    texto = resposta.body.decode("utf-8").replace(
        "{{CONTATO}}",
        report.esc(contato) if contato else "(contato ainda não definido)")
    return HTMLResponse(texto, status_code=resposta.status_code)


def _modo_dev() -> bool:
    return os.getenv("AXIS_MODO_DEV", "").strip() == "1"


def _recuperacao_disponivel() -> bool:
    return email_envio.smtp_configurado() or _modo_dev()


def _link_dev(token_link: str, enviado: bool, sensivel: bool = False) -> dict:
    """Sem SMTP, devolve o link na resposta para dar para testar.

    Link `sensivel` (redefinição de senha) só aparece com AXIS_MODO_DEV=1: na
    tela de quem pediu, ele deixaria qualquer um trocar a senha de qualquer
    conta sabendo só o e-mail.
    """
    if enviado or email_envio.smtp_configurado():
        return {}
    if sensivel and not _modo_dev():
        return {}
    return {"modo_dev": True, "link": token_link}


@app.post("/api/cadastrar")
async def cadastrar(request: Request,
                    email: str = Form(...), senha: str = Form(...),
                    nome: str = Form(default=""),
                    organizacao: str = Form(default=""),
                    local_atuacao: str = Form(default="")):
    """Cria uma conta e dispara o e-mail de verificação."""
    if not _dentro_do_limite("cadastro_ip", limite.ip_do_cliente(request)):
        return _muitas_tentativas()
    endereco = contas.normalizar_email(email)
    if not endereco:
        return JSONResponse({"erro": "informe um e-mail válido"},
                            status_code=400)
    if len(senha) < contas.MINIMO_SENHA:
        return JSONResponse(
            {"erro": f"a senha precisa ter ao menos {contas.MINIMO_SENHA} "
                     f"caracteres"}, status_code=400)

    nome_limpo = " ".join(nome.split())[:120] or None
    org_limpa = " ".join(organizacao.split())[:120] or None
    local_limpo = " ".join(local_atuacao.split())[:120] or None

    existente = BD.usuario(endereco)
    resposta_padrao = {
        "ok": True,
        "mensagem": "Se o e-mail for válido, enviamos um link de confirmação. "
                    "Verifique sua caixa de entrada.",
    }

    # Mesma resposta para conta já ativa: não revela quem tem cadastro.
    if existente and existente["email_verificado"]:
        # Avisa o dono por e-mail em vez de silêncio; a resposta na tela é a mesma.
        print(f"Cadastro com e-mail já confirmado ({email_envio.mascarar(endereco)}): "
              f"aviso enviado ao dono.", file=sys.stderr, flush=True)
        base = email_envio.url_base()
        email_envio.enviar_conta_existente(endereco, f"{base}/login", f"{base}/recuperar")
        return JSONResponse(resposta_padrao)

    BD.criar_usuario(endereco, contas.criar_hash(senha),
                     nome=nome_limpo, organizacao=org_limpa,
                     local_atuacao=local_limpo, verificado=False)
    token = contas.token_verificacao(endereco)
    link = email_envio.montar_link("/verificar", token)
    enviado = email_envio.enviar_verificacao(endereco, link)
    return JSONResponse({**resposta_padrao, **_link_dev(link, enviado)})


@app.post("/api/verificar")
async def verificar(request: Request, token: str = Form(...)):
    """Confirma o e-mail a partir do token do link. Torna a conta utilizável."""
    if not _dentro_do_limite("token_ip", limite.ip_do_cliente(request)):
        return _muitas_tentativas()
    endereco = contas.email_de_verificacao(token)
    if not endereco:
        return JSONResponse(
            {"erro": "link de verificação inválido ou expirado. Faça o "
                     "cadastro novamente para receber um novo link."},
            status_code=400)
    if not BD.usuario(endereco):
        return JSONResponse({"erro": "conta não encontrada"}, status_code=404)
    BD.marcar_verificado(endereco)
    return JSONResponse({"ok": True, "usuario": endereco,
                         "mensagem": "E-mail verificado. Você já pode entrar."})


def _log_recuperacao(endereco: str, motivo: str) -> None:
    """Só no log do servidor: a resposta ao cliente é sempre a mesma."""
    print(f"Recuperação de senha para {email_envio.mascarar(endereco)}: {motivo}",
          file=sys.stderr, flush=True)


@app.post("/api/recuperar")
async def recuperar(request: Request, email: str = Form(...)):
    """Dispara o e-mail de redefinição de senha."""
    endereco = contas.normalizar_email(email)
    resposta_padrao = {
        "ok": True,
        "mensagem": "Se houver uma conta com este e-mail, enviamos um link "
                    "para redefinir a senha.",
    }
    if not _dentro_do_limite("recuperar_ip", limite.ip_do_cliente(request)):
        return _muitas_tentativas()
    if not endereco:
        return JSONResponse(resposta_padrao)
    # Recusa silenciosa: um 429 aqui revelaria que a conta existe.
    if not _dentro_do_limite("recuperar_email", endereco):
        _log_recuperacao(endereco, "limite de pedidos por hora atingido, nada enviado")
        return JSONResponse(resposta_padrao)

    guardado = BD.hash_do_usuario(endereco)
    perfil = BD.usuario(endereco)
    if not guardado or not perfil or not perfil["email_verificado"]:
        _log_recuperacao(endereco, "sem conta confirmada com este e-mail, nada enviado")
        return JSONResponse(resposta_padrao)

    token = contas.token_redefinicao(endereco, guardado)
    link = email_envio.montar_link("/redefinir", token)
    enviado = email_envio.enviar_redefinicao(endereco, link)
    return JSONResponse({**resposta_padrao, **_link_dev(link, enviado, sensivel=True)})


@app.post("/api/redefinir")
async def redefinir(request: Request, token: str = Form(...),
                    senha: str = Form(...)):
    """Grava a nova senha a partir do token de redefinição."""
    if not _dentro_do_limite("token_ip", limite.ip_do_cliente(request)):
        return _muitas_tentativas()
    if len(senha) < contas.MINIMO_SENHA:
        return JSONResponse(
            {"erro": f"a senha precisa ter ao menos {contas.MINIMO_SENHA} "
                     f"caracteres"}, status_code=400)
    dados = contas._ler_token(token, "redefinir")  # noqa: SLF001
    endereco = dados["e"] if dados else None
    if not endereco:
        return JSONResponse(
            {"erro": "link de redefinição inválido ou expirado. Peça um novo "
                     "em 'Esqueci minha senha'."}, status_code=400)

    guardado = BD.hash_do_usuario(endereco)
    if not guardado or not contas.email_de_redefinicao(token, guardado):
        return JSONResponse(
            {"erro": "este link já foi usado ou expirou. Peça um novo em "
                     "'Esqueci minha senha'."}, status_code=400)

    BD.criar_usuario(endereco, contas.criar_hash(senha))
    return JSONResponse({"ok": True,
                         "mensagem": "Senha redefinida. Você já pode entrar."})


@app.get("/api/perfil")
def ver_perfil(request: Request):
    """Dados da própria conta. Exige sessão (não está em ABERTAS)."""
    email = contas.usuario_da_sessao(request.cookies.get(contas.COOKIE))
    perfil = BD.usuario(email) if email else None
    if not perfil:
        return JSONResponse({"erro": "sessão expirada ou ausente"},
                            status_code=401)
    return perfil


@app.put("/api/perfil")
async def editar_perfil(request: Request, nome: str = Form(default=""),
                        organizacao: str = Form(default=""),
                        local_atuacao: str = Form(default="")):
    """Edita nome, organização e local de atuação da própria conta."""
    email = contas.usuario_da_sessao(request.cookies.get(contas.COOKIE))
    if not email or not BD.usuario(email):
        return JSONResponse({"erro": "sessão expirada ou ausente"},
                            status_code=401)
    BD.atualizar_perfil(email, nome=" ".join(nome.split())[:120],
                        organizacao=" ".join(organizacao.split())[:120],
                        local_atuacao=" ".join(local_atuacao.split())[:120])
    return JSONResponse({"ok": True, "perfil": BD.usuario(email)})


@app.post("/api/senha")
async def trocar_senha(request: Request, senha_atual: str = Form(...),
                       senha_nova: str = Form(...)):
    """Troca a senha do próprio usuário logado."""
    email = contas.usuario_da_sessao(request.cookies.get(contas.COOKIE))
    guardado = BD.hash_do_usuario(email) if email else None
    if not email or not guardado:
        return JSONResponse({"erro": "sessão expirada ou ausente"},
                            status_code=401)
    if not contas.senha_confere(senha_atual, guardado):
        return JSONResponse({"erro": "senha atual incorreta"}, status_code=403)
    if len(senha_nova) < contas.MINIMO_SENHA:
        return JSONResponse(
            {"erro": f"a nova senha precisa ter ao menos {contas.MINIMO_SENHA} "
                     f"caracteres"}, status_code=400)
    BD.criar_usuario(email, contas.criar_hash(senha_nova))
    return JSONResponse({"ok": True, "mensagem": "Senha alterada."})


@app.get("/api/diagnostico/email")
def diagnostico_email():
    """Exige sessão. Mostra onde a conexão com o servidor de e-mail quebra."""
    return email_envio.diagnosticar()


@app.get("/api/saude")
def saude():
    return {"status": "ok", "versao": app.version}


@app.get("/api/versao")
def versao_em_execucao():
    """Qual commit está publicado."""
    dados = versao.atual(app.version)
    dados["dados"] = str(DADOS)
    dados["axis_dados"] = os.getenv("AXIS_DADOS")
    dados["banco"] = BD.motor
    dados["visao"] = config.estado_visao()
    return dados


def _lrv_vale_como_criterio(medida: dict, medicoes: dict) -> bool:
    """A medida de contraste pode virar critério de conformidade?"""
    if not medida.get("confiavel"):
        return False
    if not medida.get("exige_confirmacao_de_luz"):
        return True
    return medicoes.get("lrv_mesma_luz") is True


def _e_imagem(dados: bytes) -> bool:
    """O arquivo é uma imagem que o sistema consegue abrir?"""
    if not dados or len(dados) > LIMITE_FOTO_BYTES:
        return False
    try:
        import io

        from PIL import Image
        with Image.open(io.BytesIO(dados)) as im:
            im.verify()
        return True
    except Exception:  # noqa: BLE001
        return False


def _extensao(dados: bytes) -> str:
    """Extensão a partir do conteúdo real do arquivo."""
    try:
        import io

        from PIL import Image
        with Image.open(io.BytesIO(dados)) as im:
            return {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp",
                    "HEIF": ".heic"}.get(im.format or "", ".jpg")
    except Exception:  # noqa: BLE001
        return ".jpg"


async def _processar_fotos(id_: str, fotos: list) -> tuple[list, dict, list]:
    """Anonimiza, salva e analisa as fotos.

    Devolve também os bytes originais, só em memória: a medição de contraste
    usa o original porque o borrão do anonimizador altera o pixel medido.
    O original nunca é gravado; disco, laudo e Gemini recebem a versão borrada.
    """
    caminhos, originais = [], []
    for i, foto in enumerate(fotos[:3]):
        bruto = await foto.read()

        if not _e_imagem(bruto):
            print(f"AVISO: {foto.filename!r} não é imagem legível — ignorada",
                  file=sys.stderr, flush=True)
            continue

        destino = UPLOADS / f"{id_}_{i}{_extensao(bruto)}"
        seguro, _ = anonimizar.anonimizar(bruto, destino.name)
        destino.write_bytes(seguro)
        caminhos.append(destino)
        originais.append(bruto)

    achados = {"deteccao": None, "medicoes": {}, "flags": None}
    if caminhos:
        deteccao = vision.detectar(caminhos)
        extra = vision.para_medicoes(deteccao)
        achados["flags"] = extra.pop("_flags_visao", None)
        achados["medicoes"] = extra
        achados["deteccao"] = deteccao
    return caminhos, achados, originais


@app.post("/api/analisar")
async def analisar(request: Request = None,
                   fotos: list[UploadFile] = File(default=[]),
                   lrv_amostras: str = Form(default="")):
    """Etapa 1: só as fotos. Devolve o que a imagem respondeu, sem criar auditoria."""
    if not fotos:
        return JSONResponse({"erro": "envie ao menos uma foto"}, status_code=400)

    id_ = uuid.uuid4().hex[:12]
    caminhos, achados, originais = await _processar_fotos(id_, fotos)

    amostras = None
    if lrv_amostras:
        try:
            amostras = json.loads(lrv_amostras)
        except ValueError:
            amostras = None

    medida_lrv = None
    if amostras:
        medida_lrv = contraste.das_medicoes({"lrv_amostras": amostras}, originais)
        if medida_lrv and _lrv_vale_como_criterio(medida_lrv, {}):
            achados["medicoes"]["contraste_lrv_pontos"] = medida_lrv["valor"]

    rascunho.salvar(UPLOADS, id_, {
        "caminhos": [str(c) for c in caminhos],
        "medicoes": achados["medicoes"],
        "flags": achados["flags"],
        "deteccao": achados["deteccao"],
        "lrv_amostras": amostras,
        "medida_lrv": medida_lrv,
        "dono": _usuario(request),
    })

    return JSONResponse({
        "rascunho": id_,
        **rascunho.resumir(achados["medicoes"], achados["flags"], medida_lrv),
    })


@app.post("/api/auditar")
async def auditar(
    request: Request = None,
    payload: str = Form(...),
    fotos: list[UploadFile] = File(default=[]),
    rascunho_id: str = Form(default="", alias="rascunho"),
):
    """Recebe medições (JSON) e devolve o laudo completo."""
    try:
        medicoes = saneamento.limpar(saneamento.ler_payload(payload))
    except saneamento.PayloadInvalido as e:
        return JSONResponse({"erro": str(e)}, status_code=400)
    id_ = uuid.uuid4().hex[:12]

    dono = _usuario(request)
    guardado = rascunho.carregar(UPLOADS, rascunho_id) if rascunho_id else None
    if guardado and guardado.get("dono") != dono:   # rascunho de outra pessoa
        guardado = None

    if guardado:
        caminhos = [Path(c) for c in guardado.get("caminhos", [])]
        flags_visao = guardado.get("flags")
        medida_lrv = guardado.get("medida_lrv")
        # setdefault: o que o auditor corrigiu na tela vence o que a foto respondeu.
        for chave, valor in (guardado.get("medicoes") or {}).items():
            medicoes.setdefault(chave, valor)
        medicoes.setdefault("lrv_amostras", guardado.get("lrv_amostras"))
        if medida_lrv and _lrv_vale_como_criterio(medida_lrv, medicoes):
            medicoes.setdefault("contraste_lrv_pontos", medida_lrv["valor"])
    else:
        caminhos, achados, originais = await _processar_fotos(id_, fotos)
        flags_visao = achados["flags"]
        for chave, valor in achados["medicoes"].items():
            medicoes.setdefault(chave, valor)

        medida_lrv = contraste.das_medicoes(medicoes, originais) if originais else None
        if medida_lrv and _lrv_vale_como_criterio(medida_lrv, medicoes):
            medicoes.setdefault("contraste_lrv_pontos", medida_lrv["valor"])

    resultado = rules.auditar(medicoes)
    resultado["id"] = id_
    if flags_visao:
        resultado["deteccao_visual"] = flags_visao
    if medida_lrv:
        usada = (_lrv_vale_como_criterio(medida_lrv, medicoes)
                 and medicoes.get("contraste_lrv_pontos") == medida_lrv["valor"])
        resultado["medidas_da_imagem"] = [{**medida_lrv, "usada": usada}]

    if caminhos:
        fotos_laudo = evidencia.preparar(caminhos, medicoes.get("lrv_amostras"))
        if fotos_laudo:
            resultado["fotos"] = fotos_laudo

    BD.salvar(id_, medicoes, resultado, dono=dono)
    html = report.gerar_html(resultado)
    (LAUDOS / f"{id_}.html").write_text(html, encoding="utf-8")
    report.salvar_json(resultado, LAUDOS / f"{id_}.json")

    return JSONResponse({**resultado, "laudo_html": html})


@app.get("/api/auditorias")
def listar(request: Request = None):
    """Histórico do usuário logado."""
    dono = _usuario(request)
    return {"total": BD.contar(dono=dono), "banco": BD.motor,
            "auditorias": BD.listar(dono=dono)}


@app.get("/api/exportar/tudo")
def exportar_tudo(request: Request):
    """Baixa em .zip as auditorias do usuário logado."""
    pacote = exportar.gerar_zip(BD.todas(dono=_usuario(request)))
    nome = exportar.nome_arquivo()
    return Response(
        content=pacote, media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{nome}"'})


def _resultado_do_dono(request: Request, id_: str) -> dict | None:
    """Resultado da auditoria se ela é de quem pediu.

    Lê do banco, não do disco: só o banco sabe o dono, e ele sobrevive ao
    disco efêmero. As fotos vão embutidas no próprio resultado.
    """
    registro = BD.obter(id_, dono=_usuario(request))
    return registro["resultado"] if registro else None


@app.post("/api/laudo/{id_}/assinar")
async def assinar_laudo(request: Request, id_: str,
                        nome: str = Form(default=""), conselho: str = Form(default=""),
                        registro: str = Form(default=""), art_rrt: str = Form(default=""),
                        declaro: str = Form(default="")):
    """Assinatura eletrônica simples pelo responsável técnico.

    Temporária, até haver certificado ICP-Brasil: registra quem revisou, com
    que registro e ART/RRT, quando, pela conta de quem, e a impressão digital
    do conteúdo revisado. O laudo declara que não é assinatura com certificado.
    """
    dono = _usuario(request)
    registro_bd = BD.obter(id_, dono=dono)
    if not registro_bd:
        return JSONResponse({"erro": "laudo não encontrado"}, status_code=404)
    resultado = registro_bd["resultado"]
    if resultado.get("assinatura"):
        return JSONResponse({"erro": "este laudo já foi assinado"}, status_code=409)

    rt = responsavel.normalizar({"resp_nome": nome, "resp_conselho": conselho,
                                 "resp_registro": registro, "resp_art_rrt": art_rrt})
    if not rt["completo"]:
        return JSONResponse({"erro": "falta: " + ", ".join(rt["pendencias"])},
                            status_code=400)
    if declaro.strip().lower() not in ("1", "true", "sim"):
        return JSONResponse({"erro": "é preciso confirmar a declaração de revisão"},
                            status_code=400)

    # A impressão digital é do conteúdo que a pessoa revisou, antes de receber a assinatura.
    sha = hashlib.sha256(json.dumps(
        resultado, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    agora = datetime.now(timezone(timedelta(hours=-3)))   # Brasília, sem horário de verão
    assinatura = {
        "nome": rt["nome"], "conselho": rt["conselho"], "registro": rt["registro"],
        "documento": rt["documento"], "numero_documento": rt["numero_documento"],
        "conta": dono, "em": agora.isoformat(timespec="seconds"),
        "sha256": sha, "codigo": "-".join(sha[i:i + 4] for i in (0, 4, 8)).upper(),
        "tipo": "assinatura eletrônica simples",
    }
    resultado["responsavel_tecnico"] = rt
    resultado["assinatura"] = assinatura

    if not BD.assinar(id_, dono, resultado, responsavel.descricao(rt),
                      assinatura["em"]):
        return JSONResponse({"erro": "este laudo já foi assinado"}, status_code=409)

    (LAUDOS / f"{id_}.html").write_text(report.gerar_html(resultado), encoding="utf-8")
    report.salvar_json(resultado, LAUDOS / f"{id_}.json")
    (LAUDOS / f"{id_}.pdf").unlink(missing_ok=True)    # o PDF em cache é da versão sem assinatura
    return JSONResponse({"ok": True, "assinatura": assinatura})


@app.get("/laudo/{id_}", response_class=HTMLResponse)
def ver_laudo(request: Request, id_: str):
    resultado = _resultado_do_dono(request, id_)
    if resultado is None:
        return HTMLResponse("<h1>Laudo não encontrado</h1>", status_code=404)
    caminho = LAUDOS / f"{id_}.html"
    if caminho.exists():
        return HTMLResponse(caminho.read_text(encoding="utf-8"))
    return HTMLResponse(report.gerar_html(resultado))


@app.get("/laudo/{id_}/json")
def laudo_json(request: Request, id_: str):
    resultado = _resultado_do_dono(request, id_)
    if resultado is None:
        return JSONResponse({"erro": "não encontrado"}, status_code=404)
    return JSONResponse(resultado)


@app.get("/laudo/{id_}/pdf")
def laudo_pdf(request: Request, id_: str):
    """PDF sob demanda."""
    resultado = _resultado_do_dono(request, id_)
    if resultado is None:
        return JSONResponse({"erro": "não encontrado"}, status_code=404)
    destino = LAUDOS / f"{id_}.pdf"
    try:
        if not destino.exists():
            report.salvar_pdf(resultado, destino)
        return FileResponse(destino, media_type="application/pdf",
                            filename=f"laudo_axis_{id_}.pdf")
    except RuntimeError as e:
        return JSONResponse({"erro": str(e),
                             "alternativa": f"/laudo/{id_} e imprimir como PDF"},
                            status_code=501)


# PWA — deve ficar por último para não capturar as rotas de API
app.mount("/", StaticFiles(directory=BASE / "static", html=True), name="static")
