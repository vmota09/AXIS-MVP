"""Envio de e-mail — verificação de cadastro e redefinição de senha."""

import os
import smtplib
import ssl
import sys
from email.message import EmailMessage
from email.utils import formataddr, parseaddr


def mascarar(email: str) -> str:
    """Endereço para log, sem expor a conta inteira: va***@gmail.com."""
    usuario, _, dominio = (email or "").partition("@")
    return f"{usuario[:2]}***@{dominio}" if dominio else "***"


def smtp_configurado() -> bool:
    """Há servidor SMTP definido? Sem host, o sistema opera em modo dev."""
    return bool((os.getenv("AXIS_SMTP_HOST") or "").strip())


def url_base() -> str:
    """Base pública do app, sem barra no fim. Vazio se não configurada."""
    return (os.getenv("AXIS_URL_BASE") or "").strip().rstrip("/")


def montar_link(caminho: str, token: str) -> str:
    """Monta o link do e-mail."""
    from urllib.parse import quote
    return f"{url_base()}{caminho}?token={quote(token)}"


def _conectar_e_enviar(host: str, porta: int, usuario: str, senha: str,
                       msg: EmailMessage) -> None:
    contexto = ssl.create_default_context()
    if porta == 465:
        with smtplib.SMTP_SSL(host, porta, context=contexto, timeout=20) as s:
            if usuario:
                s.login(usuario, senha)
            s.send_message(msg)
    else:
        with smtplib.SMTP(host, porta, timeout=20) as s:
            s.ehlo()
            s.starttls(context=contexto)
            if usuario:
                s.login(usuario, senha)
            s.send_message(msg)


def _enviar_smtp(destino: str, assunto: str, texto: str, html: str) -> None:
    host = os.getenv("AXIS_SMTP_HOST").strip()
    porta = int((os.getenv("AXIS_SMTP_PORTA") or "587").strip())
    usuario = (os.getenv("AXIS_SMTP_USUARIO") or "").strip()
    # Senha de app do Gmail é exibida em blocos ("abcd efgh ..."); o espaço não faz parte dela.
    senha = (os.getenv("AXIS_SMTP_SENHA") or "").replace(" ", "")
    # AXIS_SMTP_DE pode vir como "Nome <email>" ou só "email".
    nome, endereco = parseaddr((os.getenv("AXIS_SMTP_DE") or usuario).strip())
    remetente = formataddr((nome or "AXIS", endereco or usuario or "nao-responda@axis"))

    msg = EmailMessage()
    msg["Subject"] = assunto
    msg["From"] = remetente
    msg["To"] = destino
    msg.set_content(texto)
    msg.add_alternative(html, subtype="html")

    try:
        _conectar_e_enviar(host, porta, usuario, senha, msg)
    except (smtplib.SMTPServerDisconnected, OSError) as e:
        # Em hospedagem que corta a 587 (Render), a 465 com SSL direto costuma passar.
        if porta != 587:
            raise
        print(f"AVISO: SMTP na porta 587 falhou ({type(e).__name__}: {e}); "
              f"tentando a 465.", file=sys.stderr, flush=True)
        _conectar_e_enviar(host, 465, usuario, senha, msg)


def diagnosticar() -> dict:
    """Testa conexão, TLS e login em cada porta, sem enviar nada e sem expor a senha."""
    host = (os.getenv("AXIS_SMTP_HOST") or "").strip()
    usuario = (os.getenv("AXIS_SMTP_USUARIO") or "").strip()
    senha = (os.getenv("AXIS_SMTP_SENHA") or "").replace(" ", "")
    nome, endereco = parseaddr((os.getenv("AXIS_SMTP_DE") or usuario).strip())
    relatorio = {
        "host": host or "(vazio)",
        "porta_configurada": (os.getenv("AXIS_SMTP_PORTA") or "587 (padrão)").strip(),
        "usuario": mascarar(usuario) if usuario else "(vazio)",
        "senha_tamanho": len(senha),        # senha de app do Gmail tem 16
        "remetente": formataddr((nome or "AXIS", endereco or "?")),
        "url_base": url_base() or "(vazio)",
        "portas": {},
    }
    if not host:
        return relatorio
    for porta in (587, 465):
        etapas = []
        try:
            contexto = ssl.create_default_context()
            if porta == 465:
                s = smtplib.SMTP_SSL(host, porta, context=contexto, timeout=15)
                etapas.append("conectou com TLS")
            else:
                s = smtplib.SMTP(host, porta, timeout=15)
                etapas.append("conectou")
                s.ehlo()
                s.starttls(context=contexto)
                etapas.append("TLS ok")
            with s:
                if usuario:
                    s.login(usuario, senha)
                    etapas.append("login ok")
            relatorio["portas"][porta] = {"ok": True, "etapas": etapas}
        except Exception as e:  # noqa: BLE001
            relatorio["portas"][porta] = {"ok": False, "etapas": etapas,
                                          "erro": f"{type(e).__name__}: {str(e)[:200]}"}
    return relatorio


def enviar(destino: str, assunto: str, texto: str,
           html: str | None = None) -> bool:
    """Envia o e-mail."""
    if not smtp_configurado():
        print(f"[e-mail modo dev] SMTP nao configurado — nao enviado.\n"
              f"  Para: {destino}\n  Assunto: {assunto}\n  {texto}",
              file=sys.stderr, flush=True)
        return False
    try:
        _enviar_smtp(destino, assunto, texto, html or texto)
        print(f"E-mail enviado para {mascarar(destino)}: {assunto}", file=sys.stderr, flush=True)
        return True
    except Exception as e:  # noqa: BLE001 — rede, auth, DNS, TLS…
        print(f"AVISO: falha ao enviar e-mail para {destino} "
              f"({type(e).__name__}: {e}). O fluxo continua; o usuario pode "
              f"reenviar.", file=sys.stderr, flush=True)
        return False


# Mensagens prontas — texto simples + HTML sóbrio na paleta da marca

def _html_base(titulo: str, corpo: str, link: str, rotulo_botao: str) -> str:
    return f"""<!doctype html><html lang="pt-BR"><body style="margin:0;
padding:24px;background:#f6f7f9;font-family:'IBM Plex Sans',-apple-system,
Segoe UI,Helvetica,Arial,sans-serif;color:#101214">
<div style="max-width:480px;margin:0 auto;background:#fff;border:1px solid
#d4d8dc;border-radius:14px;padding:28px">
<div style="font-size:22px;font-weight:700;letter-spacing:-1px">AXIS</div>
<div style="height:3px;background:#101214;margin:12px 0 20px;position:relative">
<span style="position:absolute;right:0;top:0;height:3px;width:64px;
background:#22d3ee"></span></div>
<h1 style="font-size:18px;margin:0 0 12px">{titulo}</h1>
<p style="font-size:14px;line-height:1.6;color:#334155">{corpo}</p>
<p style="margin:22px 0"><a href="{link}" style="display:inline-block;
padding:13px 22px;background:#101214;color:#fff;text-decoration:none;
border-radius:9px;font-weight:600;font-size:14px">{rotulo_botao}</a></p>
<p style="font-size:12px;color:#94a3b8;word-break:break-all">Se o botao nao
funcionar, copie e cole este endereco no navegador:<br>{link}</p>
</div></body></html>"""


def enviar_verificacao(destino: str, link: str) -> bool:
    texto = (f"Bem-vindo ao AXIS.\n\nConfirme seu e-mail para ativar a conta:\n"
             f"{link}\n\nO link vale por 24 horas. Se voce nao criou esta "
             f"conta, ignore este e-mail.")
    html = _html_base(
        "Confirme seu e-mail",
        "Falta um passo para ativar sua conta no AXIS. O link vale por 24 "
        "horas. Se voce nao criou esta conta, pode ignorar este e-mail.",
        link, "Confirmar e-mail")
    return enviar(destino, "AXIS — confirme seu e-mail", texto, html)


def enviar_conta_existente(destino: str, link_login: str, link_recuperar: str) -> bool:
    """Alguém tentou cadastrar um e-mail que já tem conta: avisa o dono, sem revelar a terceiros."""
    texto = (f"Alguem tentou criar uma conta no AXIS com este e-mail, mas voce ja tem "
             f"uma conta.\n\nPara entrar: {link_login}\nEsqueceu a senha? "
             f"{link_recuperar}\n\nSe nao foi voce, ignore este e-mail.")
    html = _html_base(
        "Você já tem uma conta",
        "Alguém tentou criar uma conta no AXIS com este e-mail, mas ele já está "
        "cadastrado. Entre com sua senha ou, se esqueceu, use \"Esqueci minha "
        "senha\" na tela de entrada. Se não foi você, ignore este e-mail.",
        link_login, "Entrar no AXIS")
    return enviar(destino, "AXIS — você já tem uma conta", texto, html)


def enviar_redefinicao(destino: str, link: str) -> bool:
    texto = (f"Recebemos um pedido para redefinir a senha da sua conta AXIS.\n\n"
             f"Escolha uma nova senha:\n{link}\n\nO link vale por 1 hora. Se "
             f"nao foi voce, ignore este e-mail: sua senha continua a mesma.")
    html = _html_base(
        "Redefinir senha",
        "Recebemos um pedido para redefinir a senha da sua conta AXIS. O link "
        "vale por 1 hora. Se nao foi voce, ignore este e-mail — sua senha "
        "continua a mesma.",
        link, "Redefinir senha")
    return enviar(destino, "AXIS — redefinicao de senha", texto, html)
