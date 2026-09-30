"""
Envio de e-mail — verificação de cadastro e redefinição de senha.

POR QUE `smtplib` DA STDLIB, E NENHUMA DEPENDÊNCIA NOVA
-------------------------------------------------------
A regra de estilo do projeto é explícita: cada `pip install` é dívida. Enviar
um e-mail de texto/HTML por SMTP cabe na biblioteca padrão (`smtplib` +
`email.message`). Não entra `sendgrid`, `boto3` nem SDK de provedor — se um
dia a equipe escolher um provedor por API HTTP, troca-se este módulo (mesmo
padrão do `app/vision.py`, que fala com o Gemini por `urllib`), sem tocar no
resto do login.

MODO DEV: SEM SMTP CONFIGURADO, O LINK VAI PARA O LOG
-----------------------------------------------------
Verificação de e-mail e reset de senha precisam entregar um link. Em
desenvolvimento local ninguém tem servidor SMTP à mão, e travar o cadastro
por isso impediria testar o fluxo inteiro. Então: se `AXIS_SMTP_HOST` não
estiver definido, NÃO tentamos enviar — o link é impresso no stderr (aparece
no terminal e na aba Logs do serviço) e a função devolve `enviado=False`.
Quem chama decide se expõe o link na resposta da API (só faz isso em modo
dev, nunca com SMTP ligado — ver `app/main.py`).

Falha de envio NUNCA derruba o fluxo: mesmo critério do resto do sistema
(regra nº5 / disponibilidade). Um SMTP fora do ar não pode impedir o cadastro
de ser gravado — o usuário reenvia a verificação depois.

VARIÁVEIS DE AMBIENTE (ver `.env.exemplo`)
------------------------------------------
    AXIS_SMTP_HOST      host do servidor SMTP (ex.: smtp.gmail.com)
    AXIS_SMTP_PORTA     porta (587 STARTTLS padrão; 465 SSL)
    AXIS_SMTP_USUARIO   usuário de autenticação
    AXIS_SMTP_SENHA     senha / app-password
    AXIS_SMTP_DE        remetente (From:); cai para AXIS_SMTP_USUARIO
    AXIS_URL_BASE       base pública do app, para montar o link do e-mail
                        (ex.: https://axis.onrender.com). Sem ela, o link sai
                        relativo e o modo dev ainda serve para testar.
"""

import os
import smtplib
import ssl
import sys
from email.message import EmailMessage
from email.utils import formataddr


def smtp_configurado() -> bool:
    """Há servidor SMTP definido? Sem host, o sistema opera em modo dev."""
    return bool((os.getenv("AXIS_SMTP_HOST") or "").strip())


def url_base() -> str:
    """Base pública do app, sem barra no fim. Vazio se não configurada."""
    return (os.getenv("AXIS_URL_BASE") or "").strip().rstrip("/")


def montar_link(caminho: str, token: str) -> str:
    """Monta o link do e-mail. Absoluto se AXIS_URL_BASE existe, senão relativo.

    `caminho` já vem com a barra inicial (ex.: '/verificar').
    """
    from urllib.parse import quote
    return f"{url_base()}{caminho}?token={quote(token)}"


def _enviar_smtp(destino: str, assunto: str, texto: str, html: str) -> None:
    host = os.getenv("AXIS_SMTP_HOST").strip()
    porta = int(os.getenv("AXIS_SMTP_PORTA", "587"))
    usuario = (os.getenv("AXIS_SMTP_USUARIO") or "").strip()
    senha = os.getenv("AXIS_SMTP_SENHA") or ""
    remetente = (os.getenv("AXIS_SMTP_DE") or usuario or "nao-responda@axis").strip()

    msg = EmailMessage()
    msg["Subject"] = assunto
    msg["From"] = formataddr(("AXIS", remetente))
    msg["To"] = destino
    msg.set_content(texto)
    msg.add_alternative(html, subtype="html")

    # 465 é SSL direto; qualquer outra porta assume STARTTLS, que é o caso do
    # 587 padrão. Cobre os dois modos que os provedores comuns oferecem.
    if porta == 465:
        contexto = ssl.create_default_context()
        with smtplib.SMTP_SSL(host, porta, context=contexto, timeout=20) as s:
            if usuario:
                s.login(usuario, senha)
            s.send_message(msg)
    else:
        with smtplib.SMTP(host, porta, timeout=20) as s:
            s.ehlo()
            s.starttls(context=ssl.create_default_context())
            if usuario:
                s.login(usuario, senha)
            s.send_message(msg)


def enviar(destino: str, assunto: str, texto: str,
           html: str | None = None) -> bool:
    """Envia o e-mail. Devolve True se saiu pelo SMTP, False em modo dev/erro.

    - Sem SMTP configurado: imprime o corpo no stderr (modo dev) e devolve
      False, sem tentar rede.
    - Com SMTP configurado e envio ok: devolve True.
    - Com SMTP configurado mas envio falho: AVISO no stderr e devolve False —
      nunca levanta, para não derrubar o cadastro por causa do e-mail.
    """
    if not smtp_configurado():
        print(f"[e-mail modo dev] SMTP nao configurado — nao enviado.\n"
              f"  Para: {destino}\n  Assunto: {assunto}\n  {texto}",
              file=sys.stderr, flush=True)
        return False
    try:
        _enviar_smtp(destino, assunto, texto, html or texto)
        return True
    except Exception as e:  # noqa: BLE001 — rede, auth, DNS, TLS…
        print(f"AVISO: falha ao enviar e-mail para {destino} "
              f"({type(e).__name__}: {e}). O fluxo continua; o usuario pode "
              f"reenviar.", file=sys.stderr, flush=True)
        return False


# ---------------------------------------------------------------------------
# Mensagens prontas — texto simples + HTML sóbrio na paleta da marca
# ---------------------------------------------------------------------------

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
