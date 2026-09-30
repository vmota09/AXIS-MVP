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

from fastapi import FastAPI, File, Form, Request, Response, UploadFile
from fastapi.responses import (HTMLResponse, JSONResponse, FileResponse,
                               RedirectResponse, Response)
from fastapi.staticfiles import StaticFiles

from . import (anonimizar, banco, config, contas, contraste, email_envio,
               evidencia, exportar, rascunho, report, rules, saneamento,
               versao, vision)

BASE = Path(__file__).resolve().parent.parent

# Teto por foto. Celular moderno produz 3 a 12 MB; 25 MB dá folga para HEIC
# grande sem deixar o servidor ser entupido por um upload de vídeo renomeado.
LIMITE_FOTO_BYTES = 25 * 1024 * 1024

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
# Porta de entrada
# ---------------------------------------------------------------------------

# Rotas que funcionam sem login. Curta de propósito: tudo que não está aqui
# exige sessão, então esquecer de proteger um endpoint novo falha fechado.
# O cadastro é aberto, então as rotas de criar conta, verificar e-mail e
# recuperar senha entram aqui — elas SÃO a porta, não podem exigir sessão.
ABERTAS = {
    "/api/saude", "/api/login", "/api/sessao", "/login", "/login.html",
    "/api/cadastrar", "/cadastrar", "/cadastrar.html",
    "/api/verificar", "/verificar", "/verificar.html",
    "/api/recuperar", "/recuperar", "/recuperar.html",
    "/api/redefinir", "/redefinir", "/redefinir.html",
}
PREFIXOS_ABERTOS = ("/icons/", "/manifest.webmanifest", "/favicon.ico", "/auth.css")


@app.middleware("http")
async def exigir_sessao(request: Request, chamar):
    """Bloqueia quem não está logado.

    Middleware, e não dependência por rota: dependência se esquece de colocar
    numa rota nova, middleware não. A lista de exceções é explícita e curta.

    Resposta diferente para navegador e para API: quem pediu HTML é mandado
    para a tela de login; quem chamou a API leva 401 com JSON, porque um
    redirecionamento no meio de um `fetch` vira erro incompreensível na tela.
    """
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


@app.get("/login", response_class=HTMLResponse)
def tela_de_login():
    """Rota explícita porque o `StaticFiles` está montado na raiz e só
    serviria `/login.html`. Um endereço sem extensão é o que se digita."""
    arquivo = BASE / "static" / "login.html"
    if not arquivo.is_file():
        return HTMLResponse("<h1>AXIS</h1><p>Tela de login ausente.</p>",
                            status_code=500)
    return HTMLResponse(arquivo.read_text(encoding="utf-8"))


@app.post("/api/login")
async def entrar(response: Response, usuario: str = Form(...),
                 senha: str = Form(...)):
    """Confere a senha e devolve o cookie de sessão.

    Mensagem única para usuário inexistente e senha errada: dizer qual dos
    dois falhou entrega a lista de quem tem conta. O identificador é o e-mail;
    o campo continua chamado `usuario` no formulário por compatibilidade.
    """
    email = contas.normalizar_email(usuario) or usuario.strip().lower()
    guardado = BD.hash_do_usuario(email)
    if not guardado or not contas.senha_confere(senha, guardado):
        return JSONResponse({"erro": "e-mail ou senha incorretos"},
                            status_code=401)

    # E-mail não verificado não entra. É o que dá sentido à verificação: sem
    # esta trava, confirmar o e-mail seria decorativo. Mensagem específica
    # (diferente da de senha errada) porque aqui a conta existe e a senha
    # está certa — esconder isso só confundiria quem esqueceu de confirmar.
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
            "perfil": perfil, "ha_usuarios": BD.contar_usuarios() > 0}


# ---------------------------------------------------------------------------
# Cadastro aberto, verificação de e-mail e recuperação de senha
# ---------------------------------------------------------------------------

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


def _link_dev(token_link: str, enviado: bool) -> dict:
    """Em modo dev (sem SMTP), devolve o link na resposta para poder testar.

    Com SMTP configurado, NUNCA expõe o link — ele foi para o e-mail, e
    devolvê-lo na API anularia a verificação (qualquer um leria o token da
    resposta). Ver `app/email_envio.py`.
    """
    if enviado or email_envio.smtp_configurado():
        return {}
    return {"modo_dev": True, "link": token_link}


@app.post("/api/cadastrar")
async def cadastrar(email: str = Form(...), senha: str = Form(...),
                    nome: str = Form(default=""),
                    organizacao: str = Form(default=""),
                    local_atuacao: str = Form(default="")):
    """Cria uma conta e dispara o e-mail de verificação.

    Cadastro é aberto. `organizacao` e `local_atuacao` são opcionais.
    Resposta é a MESMA para e-mail novo e e-mail já cadastrado — dizer "já
    existe" entrega a lista de quem tem conta. Se já existe e não está
    verificado, reenvia a verificação; se já existe e está verificado, apenas
    responde ok sem tocar na conta.
    """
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

    if existente and existente["email_verificado"]:
        # Conta já ativa: não sobrescreve senha nem perfil, não vaza que
        # existe. Quem esqueceu a senha usa "recuperar", não "cadastrar".
        return JSONResponse(resposta_padrao)

    # Conta nova, ou existente ainda não verificada (reenvio da verificação,
    # com a senha/dados mais recentes que a pessoa acabou de digitar).
    BD.criar_usuario(endereco, contas.criar_hash(senha),
                     nome=nome_limpo, organizacao=org_limpa,
                     local_atuacao=local_limpo, verificado=False)
    token = contas.token_verificacao(endereco)
    link = email_envio.montar_link("/verificar", token)
    enviado = email_envio.enviar_verificacao(endereco, link)
    return JSONResponse({**resposta_padrao, **_link_dev(link, enviado)})


@app.post("/api/verificar")
async def verificar(token: str = Form(...)):
    """Confirma o e-mail a partir do token do link. Torna a conta utilizável."""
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


@app.post("/api/recuperar")
async def recuperar(email: str = Form(...)):
    """Dispara o e-mail de redefinição de senha.

    Resposta idêntica exista ou não a conta — não confirma se o e-mail está
    cadastrado. Só emite token para conta JÁ verificada: mandar reset para uma
    conta nunca confirmada abriria caminho para tomar posse de um e-mail que
    o dono ainda não provou ser seu.
    """
    endereco = contas.normalizar_email(email)
    resposta_padrao = {
        "ok": True,
        "mensagem": "Se houver uma conta com este e-mail, enviamos um link "
                    "para redefinir a senha.",
    }
    if not endereco:
        return JSONResponse(resposta_padrao)

    guardado = BD.hash_do_usuario(endereco)
    perfil = BD.usuario(endereco)
    if not guardado or not perfil or not perfil["email_verificado"]:
        return JSONResponse(resposta_padrao)

    token = contas.token_redefinicao(endereco, guardado)
    link = email_envio.montar_link("/redefinir", token)
    enviado = email_envio.enviar_redefinicao(endereco, link)
    return JSONResponse({**resposta_padrao, **_link_dev(link, enviado)})


@app.post("/api/redefinir")
async def redefinir(token: str = Form(...), senha: str = Form(...)):
    """Grava a nova senha a partir do token de redefinição.

    O token está amarrado à senha atual (nonce): assim que a senha muda, o
    próprio link usado deixa de valer — reset é de uso único sem tabela de
    tokens. Ver `app/contas.py`.
    """
    if len(senha) < contas.MINIMO_SENHA:
        return JSONResponse(
            {"erro": f"a senha precisa ter ao menos {contas.MINIMO_SENHA} "
                     f"caracteres"}, status_code=400)
    # Lê o e-mail do token só para achar a conta e o hash atual; o nonce é
    # validado logo abaixo por `email_de_redefinicao`.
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
    """Edita nome, organização e local de atuação da própria conta.

    NÃO troca e-mail nem senha: e-mail é o identificador (mudá-lo exigiria
    reverificar e migrar o histórico — fica fora deste escopo) e senha tem o
    fluxo próprio de redefinição. String vazia limpa o campo.
    """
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
    """Troca a senha do próprio usuário logado.

    Exige a senha ATUAL — é o que separa "trocar a própria senha" (usuário que
    já provou identidade) de "redefinir senha esquecida" (fluxo por e-mail em
    `/api/recuperar`). Sem conferir a atual, um cookie roubado bastaria para
    trancar o dono para fora da conta.

    Não altera e-mail nem o estado de verificação — `criar_usuario` sem
    `verificado` preserva os dois. Ver `app/banco.py`.
    """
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


def _lrv_vale_como_criterio(medida: dict, medicoes: dict) -> bool:
    """A medida de contraste pode virar critério de conformidade?

    Duas condições, e a segunda é a que fecha o buraco da sombra: amostra
    escura e uniforme é indistinguível de piso claro sob sombra uniforme (ver
    `app/contraste.py`), e nesse caso a medida só vale depois que alguém que
    esteve no local confirmar que as duas superfícies estavam sob a mesma luz.

    Ausência de confirmação é tratada como "não confirmado", nunca como "sim":
    é a regra nº3 aplicada a um fato que ninguém informou.
    """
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

    Devolve (caminhos, achados, originais). `originais` são os bytes como
    chegaram do celular, mantidos APENAS em memória, e existem por causa de um
    defeito medido contra as fotos reais do IFC (rodada 01, set/2026):

    O anonimizador é um Haar cascade, e o padrão repetitivo de calotas do piso
    tátil dispara a cascata de rosto — 13 regiões falsas em 7 fotos de chão,
    sem nenhuma pessoa. O borrão cai sobre o próprio piso que está sendo
    medido, e mosaico HOMOGENEÍZA pixel: numa das fotos a dispersão da amostra
    caiu de 23,0 para 7,6, e uma amostra que a trava de qualidade recusaria
    corretamente passou a ser aceita. A anonimização estava fabricando
    confiança que a foto não tinha — falso "conforme" pela porta dos fundos
    (regra nº5).

    Por isso as duas coisas são separadas de forma explícita:
      - o que vai para o DISCO e para o laudo é sempre a versão borrada;
      - o que alimenta a MEDIÇÃO é o original, em memória, que nunca é gravado.

    Isolado numa função porque dois endpoints precisam disso: `/api/analisar`,
    que só olha as fotos, e `/api/auditar`, quando o auditor manda as fotos
    junto sem ter passado pela análise.
    """
    caminhos, originais = [], []
    for i, foto in enumerate(fotos[:3]):
        bruto = await foto.read()

        # Só imagem legível vai ao disco. Sem esta checagem, qualquer arquivo
        # com nome terminado em .jpg era gravado — sondagem de set/2026 subiu
        # texto puro, arquivo vazio e um .php sem nenhuma reclamação. Não é
        # ameaça imediata (a pasta não é servida pela web), mas guardar
        # arquivo arbitrário enviado por terceiro é dívida que não rende.
        if not _e_imagem(bruto):
            print(f"AVISO: {foto.filename!r} não é imagem legível — ignorada",
                  file=sys.stderr, flush=True)
            continue

        # Extensão derivada do CONTEÚDO, não do nome que o cliente mandou.
        destino = UPLOADS / f"{id_}_{i}{_extensao(bruto)}"
        # A ordem importa (RNF05/LGPD): o original nunca toca o disco. Como a
        # camada de visão lê desses caminhos, é a versão borrada que sobe para
        # o Gemini. Ver `app/anonimizar.py`.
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
    caminhos, achados, originais = await _processar_fotos(id_, fotos)

    amostras = None
    if lrv_amostras:
        try:
            amostras = json.loads(lrv_amostras)
        except ValueError:
            amostras = None

    medida_lrv = None
    if amostras:
        # `originais`, não `caminhos`: medir sobre a foto que o borrão não
        # tocou. Ver a nota em `_processar_fotos`.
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
    try:
        medicoes = saneamento.limpar(saneamento.ler_payload(payload))
    except saneamento.PayloadInvalido as e:
        # 400, nunca 500: o erro é de quem enviou, e a mensagem tem que dizer
        # o que fazer. Ver a doutrina em `app/saneamento.py`.
        return JSONResponse({"erro": str(e)}, status_code=400)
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
        # A confirmação de luz chega agora, no payload, depois que a tela
        # perguntou. É por isso que a medida guardada pelo rascunho só vira
        # critério aqui, e não lá atrás em `/api/analisar`.
        if medida_lrv and _lrv_vale_como_criterio(medida_lrv, medicoes):
            medicoes.setdefault("contraste_lrv_pontos", medida_lrv["valor"])
    else:
        caminhos, achados, originais = await _processar_fotos(id_, fotos)
        flags_visao = achados["flags"]
        for chave, valor in achados["medicoes"].items():
            medicoes.setdefault(chave, valor)

        # Contraste de LRV medido na própria foto (VIS01). Colorimetria
        # determinística, não modelo — ver `app/contraste.py`. Só alimenta o
        # critério se a amostra passou nas travas de qualidade: amostra
        # estourada de sol produz número plausível e errado, e se ele passar
        # do limite o laudo atesta contraste inexistente (regra nº5).
        medida_lrv = contraste.das_medicoes(medicoes, originais) if originais else None
        if medida_lrv and _lrv_vale_como_criterio(medida_lrv, medicoes):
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
        usada = (_lrv_vale_como_criterio(medida_lrv, medicoes)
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
