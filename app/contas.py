"""Senha (scrypt), sessão assinada em cookie e tokens de e-mail, sem tabela de sessões."""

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
DURACAO_SESSAO = 30 * 24 * 3600      # 30 dias: relogar no campo, sem sinal, é inviável.

DURACAO_VERIFICACAO = 24 * 3600      # 24 h para confirmar o e-mail.
DURACAO_REDEFINICAO = 60 * 60        # 1 h: reset é ação sensível.

MINIMO_SENHA = 8                     # espelha ferramentas/usuario.py.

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


# Senha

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


# Sessão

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
    """Quem é o dono deste cookie, ou `None` se ele não vale."""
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


# E-mail — o identificador da conta

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalizar_email(email: str | None) -> str | None:
    """Forma canônica do e-mail para servir de chave"""
    if not isinstance(email, str):
        return None
    limpo = email.strip().lower()
    if not limpo or len(limpo) > 254 or not _EMAIL.match(limpo):
        return None
    return limpo


def _token(email: str, finalidade: str, duracao: int,
           nonce: str = "") -> str:
    corpo = json.dumps(
        {"e": email, "fim": finalidade, "n": nonce,
         "exp": int(time.time()) + duracao},
        separators=(",", ":")).encode()
    return _assinar(corpo)


def _ler_token(token: str | None, finalidade: str) -> dict | None:
    """Devolve o payload se o token é válido PARA ESTA finalidade, senão None."""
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
    """Marca curta e estável derivada do hash da senha atual."""
    return hashlib.sha256(senha_hash.encode()).hexdigest()[:16]


def token_redefinicao(email: str, senha_hash: str) -> str:
    """Link de redefinição de senha. Amarrado à senha atual pelo nonce."""
    return _token(email, "redefinir", DURACAO_REDEFINICAO,
                  nonce=_nonce_da_senha(senha_hash))


def email_de_redefinicao(token: str | None, senha_hash: str | None) -> str | None:
    """E-mail dono do token de reset, ou None se o token não vale mais."""
    dados = _ler_token(token, "redefinir")
    if not dados or not senha_hash:
        return None
    if not hmac.compare_digest(dados.get("n", ""), _nonce_da_senha(senha_hash)):
        return None
    return dados["e"]
