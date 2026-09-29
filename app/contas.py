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
import secrets
import sys
import time
from base64 import urlsafe_b64decode, urlsafe_b64encode

COOKIE = "axis_sessao"
DURACAO_SESSAO = 30 * 24 * 3600      # 30 dias: auditoria é trabalho de campo,
                                     # e relogar no celular no meio da rua é
                                     # o tipo de atrito que faz não usar.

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
