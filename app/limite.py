"""Limite de tentativas nas rotas abertas (login, cadastro, recuperação)."""

import time
from collections import defaultdict, deque

from fastapi import Request


class Limitador:
    def __init__(self, relogio=time.monotonic):
        self._relogio = relogio
        self._eventos: dict[str, deque] = defaultdict(deque)

    def permitir(self, chave: str, maximo: int, janela_s: float) -> bool:
        """Registra uma tentativa e diz se ela está dentro do limite.

        Tentativa recusada não conta, senão o dono que errou ficaria bloqueado.
        """
        agora = self._relogio()
        fila = self._eventos[chave]
        while fila and agora - fila[0] >= janela_s:
            fila.popleft()
        if len(fila) >= maximo:
            return False
        fila.append(agora)
        return True

    def limpar(self) -> None:
        self._eventos.clear()


def ip_do_cliente(request: Request) -> str:
    """IP de quem chamou, atravessando o proxy do Render ou do ngrok."""
    encaminhado = request.headers.get("x-forwarded-for", "")
    if encaminhado.strip():
        return encaminhado.split(",")[-1].strip()   # o início da lista é forjável
    return request.client.host if request.client else "desconhecido"
