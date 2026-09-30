"""
Login mínimo — o suficiente para abrir aos primeiros usuários.

O QUE ISTO É, E O QUE NÃO É
---------------------------
É uma porta: impede que qualquer pessoa com o endereço faça auditoria e gere
laudo com a marca do AXIS. **Não é** sistema de identidade: não tem cadastro
aberto, recuperação de senha, papéis, nem convite por e-mail. O CLAUDE.md
adiou autenticação até haver produto validado; isto é o mínimo para o produto
sair a campo sem ficar aberto ao mundo, e deve ser substituído quando houver
usuário pagante.

POR QUE NÃO ENTROU BIBLIOTECA NENHUMA
-------------------------------------
Tudo aqui é biblioteca padrão: `hashlib.scrypt` para a senha, `hmac` para
assinar o cookie, `secrets` para comparar em tempo constante. A regra de
estilo do projeto diz que cada `pip install` é dívida, e autenticação de
sessão assinada cabe em cem linhas. Trocar por `authlib` ou `fastapi-users`
depois é substituir este arquivo, não desmontar o sistema.

DECISÕES QUE VALE CONHECER
--------------------------
- **Senha nunca é guardada.** Vai para `scrypt` com sal aleatório por usuário.
  Se o banco vazar, as senhas não vêm junto.
- **Sessão assinada, não guardada.** O cookie carrega usuário e validade,
  assinados com `AXIS_SEGREDO`. Não há tabela de sessões para consultar a cada
  requisição, e reiniciar o servidor não desloga ninguém.
- **Sem `AXIS_SEGREDO` definido, o sistema sorteia um na subida** e avisa no
  log: funciona para teste local, e todo reinício desloga. Em produção,
  defina a variável.
- **Cookie `HttpOnly` e `SameSite=Lax`**: JavaScript da página não lê o
  cookie, e ele não viaja em requisição de outro site.
"""

import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import time
from base64 import urlsafe_b64decode, urlsafe_b64encode

COOKIE = "axis_sessao"
DURACAO_SESSAO = 30 * 24 * 3600      # 30 dias: auditoria é trabalho de campo,
                                     # e relogar no celular no meio da rua é
                                     # o tipo de atrito que faz não usar.

# Validade dos tokens de e-mail. Curta de propósito: um link de verificação ou
# de redefinição que vive por horas é uma chave esquecida na caixa de entrada.
DURACAO_VERIFICACAO = 24 * 3600      # 24 h para confirmar o e-mail.
DURACAO_REDEFINICAO = 60 * 60        # 1 h para redefinir a senha — janela

MINIMO_SENHA = 8                     # espelha ferramentas/usuario.py.
                                     # curta porque reset é ação sensível.

# Parâmetros do scrypt. n=2**14 leva ~50 ms num laptop — caro o bastante para
# atrapalhar quem tenta força bruta, barato o bastante para o login não travar.
_N, _R, _P = 2 ** 14, 8, 1


def _segredo() -> bytes:
    valor = os.getenv("AXIS_SEGREDO", "").strip()
    if valor:
        return valor.encode()
    global _SORTEADO
    if _SORTEADO is None:
        _SORTEADO = secrets.token_bytes(32)
        print("AVISO: AXIS_SEGREDO não definido — sorteando um segredo de "
              "sessão. Todo reinício vai deslogar todo mundo. Defina a "
              "variável no .env antes de publicar.", file=sys.stderr, flush=True)
    return _SORTEADO


_SORTEADO = None


# ---------------------------------------------------------------------------
# Senha
# ---------------------------------------------------------------------------

def criar_hash(senha: str) -> str:
    """Hash da senha, com sal próprio, pronto para ir ao banco."""
    sal = secrets.token_bytes(16)
    derivado = hashlib.scrypt(senha.encode(), salt=sal, n=_N, r=_R, p=_P,
                              dklen=32)
    return f"scrypt${_N}${_R}${_P}${sal.hex()}${derivado.hex()}"


def senha_confere(senha: str, guardado: str) -> bool:
    """Compara sem vazar tempo. Hash malformado devolve False, não estoura."""
    try:
        algoritmo, n, r, p, sal, esperado = guardado.split("$")
        if algoritmo != "scrypt":
            return False
        derivado = hashlib.scrypt(senha.encode(), salt=bytes.fromhex(sal),
                                  n=int(n), r=int(r), p=int(p), dklen=32)
    except (ValueError, AttributeError, TypeError):
        return False
    return hmac.compare_digest(derivado.hex(), esperado)


# ---------------------------------------------------------------------------
# Sessão
# ---------------------------------------------------------------------------

def _assinar(corpo: bytes) -> str:
    assinatura = hmac.new(_segredo(), corpo, hashlib.sha256).digest()
    return (urlsafe_b64encode(corpo).decode().rstrip("=") + "." +
            urlsafe_b64encode(assinatura).decode().rstrip("="))


def _debase(texto: str) -> bytes:
    return urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def criar_sessao(usuario: str) -> str:
    corpo = json.dumps({"u": usuario, "exp": int(time.time()) + DURACAO_SESSAO},
                       separators=(",", ":")).encode()
    return _assinar(corpo)


def usuario_da_sessao(cookie: str | None) -> str | None:
    """Quem é o dono deste cookie, ou `None` se ele não vale.

    Qualquer defeito — assinatura errada, formato torto, prazo vencido —
    devolve `None`. Nunca levanta: cookie estragado é visitante deslogado, não
    erro de servidor.
    """
    if not cookie or "." not in cookie:
        return None
    try:
        parte_corpo, parte_assinatura = cookie.rsplit(".", 1)
        corpo = _debase(parte_corpo)
        esperada = hmac.new(_segredo(), corpo, hashlib.sha256).digest()
        if not hmac.compare_digest(_debase(parte_assinatura), esperada):
            return None
        dados = json.loads(corpo)
        if int(dados.get("exp", 0)) < time.time():
            return None
        usuario = dados.get("u")
        return usuario if isinstance(usuario, str) and usuario else None
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------------------
# E-mail — o identificador da conta
# ---------------------------------------------------------------------------

# Validação DELIBERADAMENTE frouxa. Não existe regex que aceite exatamente os
# e-mails válidos da RFC 5322 e recuse os inválidos; tentar isso rejeita
# endereços legítimos (com "+", subdomínios longos) e dá falsa sensação de
# conferência. A ÚNICA prova de que o e-mail é real é o link de verificação
# chegar — por isso o cadastro exige confirmação. Aqui só barramos o que
# claramente não é endereço, para não gravar lixo nem tentar mandar e-mail
# para "abc".
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalizar_email(email: str | None) -> str | None:
    """Forma canônica do e-mail para servir de chave: sem espaços, minúsculo.

    Devolve `None` se não parece um endereço. O minúsculo evita que
    `Ana@x.com` e `ana@x.com` virem duas contas — domínio é sempre
    case-insensitive, e a parte local, na prática, também.
    """
    if not isinstance(email, str):
        return None
    limpo = email.strip().lower()
    if not limpo or len(limpo) > 254 or not _EMAIL.match(limpo):
        return None
    return limpo


# ---------------------------------------------------------------------------
# Tokens de e-mail — verificação de cadastro e redefinição de senha
# ---------------------------------------------------------------------------
#
# Mesma ideia da sessão: nada é guardado no banco. O token carrega o e-mail, a
# finalidade e a validade, tudo assinado com AXIS_SEGREDO. Isso dá de graça:
#   - expiração embutida (não há linha velha para varrer);
#   - o token só vale para a finalidade que assinou — um link de verificação
#     não redefine senha e vice-versa (campo `fim`);
#   - o `nonce` embutido no hash da senha atual invalida o token de reset
#     assim que a senha muda, então um link de reset já usado não serve de novo.

def _token(email: str, finalidade: str, duracao: int,
           nonce: str = "") -> str:
    corpo = json.dumps(
        {"e": email, "fim": finalidade, "n": nonce,
         "exp": int(time.time()) + duracao},
        separators=(",", ":")).encode()
    return _assinar(corpo)


def _ler_token(token: str | None, finalidade: str) -> dict | None:
    """Devolve o payload se o token é válido PARA ESTA finalidade, senão None.

    Nunca levanta — token torto é link inválido, não erro de servidor.
    """
    if not token or "." not in token:
        return None
    try:
        parte_corpo, parte_assinatura = token.rsplit(".", 1)
        corpo = _debase(parte_corpo)
        esperada = hmac.new(_segredo(), corpo, hashlib.sha256).digest()
        if not hmac.compare_digest(_debase(parte_assinatura), esperada):
            return None
        dados = json.loads(corpo)
        if dados.get("fim") != finalidade:
            return None
        if int(dados.get("exp", 0)) < time.time():
            return None
        return dados
    except Exception:  # noqa: BLE001
        return None


def token_verificacao(email: str) -> str:
    """Link de confirmação de e-mail no cadastro."""
    return _token(email, "verificar", DURACAO_VERIFICACAO)


def email_de_verificacao(token: str | None) -> str | None:
    dados = _ler_token(token, "verificar")
    return dados["e"] if dados else None


def _nonce_da_senha(senha_hash: str) -> str:
    """Marca curta e estável derivada do hash da senha atual.

    Entra no token de reset. Quando a senha muda, o hash muda, o nonce muda, e
    qualquer token de reset emitido antes deixa de casar — então um link de
    redefinição vale uma vez só, sem precisar de tabela de tokens usados.
    """
    return hashlib.sha256(senha_hash.encode()).hexdigest()[:16]


def token_redefinicao(email: str, senha_hash: str) -> str:
    """Link de redefinição de senha. Amarrado à senha atual pelo nonce."""
    return _token(email, "redefinir", DURACAO_REDEFINICAO,
                  nonce=_nonce_da_senha(senha_hash))


def email_de_redefinicao(token: str | None, senha_hash: str | None) -> str | None:
    """E-mail dono do token de reset, ou None se o token não vale mais.

    `senha_hash` é o hash ATUAL da conta: se o token foi emitido contra uma
    senha que já mudou, o nonce não bate e o link é recusado — foi usado ou
    ficou velho.
    """
    dados = _ler_token(token, "redefinir")
    if not dados or not senha_hash:
        return None
    if not hmac.compare_digest(dados.get("n", ""), _nonce_da_senha(senha_hash)):
        return None
    return dados["e"]
