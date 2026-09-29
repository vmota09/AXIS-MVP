#!/usr/bin/env python3
"""
Checagem de arranque para o contêiner publicado.

Existe porque o Hugging Face Spaces e o Render não dão shell: sem isto, um
AXIS publicado sem `AXIS_SEGREDO` desloga todo mundo a cada reinício, e um
publicado sem nenhuma conta fica **trancado para sempre** — o portão funciona
e barra até quem o publicou.

Duas decisões de severidade diferente, de propósito:

- **Sem `AXIS_SEGREDO`, o contêiner NÃO sobe.** É erro de configuração de
  deploy, que aparece no log no momento do deploy, com o operador na frente do
  painel. Deixar subir trocaria uma falha visível por sessões morrendo em
  silêncio semanas depois, com o auditor em campo.
- **Sem conta, o contêiner SOBE e grita.** Pode ser o primeiro deploy, com a
  conta a caminho pelas variáveis abaixo; derrubar aqui atrapalharia mais do
  que ajuda.

Conta inicial (opcional): defina `AXIS_USUARIO_INICIAL` e
`AXIS_SENHA_INICIAL` no painel de segredos do serviço. Só é criada se **não
houver nenhuma conta** — nunca sobrescreve uma existente, então a variável
esquecida no painel não reabre uma senha antiga.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main() -> int:
    # Carrega o `.env` antes de checar, para avaliar exatamente a mesma
    # configuração que a aplicação vai enxergar. No contêiner não há `.env` e
    # isto é um no-op; localmente, evita acusar falta de segredo que existe.
    from app import config
    config.carregar_env(Path(__file__).resolve().parent.parent / ".env")

    if not os.getenv("AXIS_SEGREDO", "").strip():
        print("ERRO: AXIS_SEGREDO não definido.\n"
              "  Sem ele o servidor sorteia um segredo a cada subida e todo\n"
              "  reinício desloga quem estava logado. Defina nos segredos do\n"
              "  serviço, com um valor gerado por:\n"
              "    python3 -c \"import secrets; print(secrets.token_hex(32))\"",
              file=sys.stderr, flush=True)
        return 1

    from app import banco, contas, main as aplicacao

    bd = banco.abrir(aplicacao.BANCO)
    # `contar_usuarios` do próprio banco: a regra de stack diz que todo
    # acesso ao banco passa por `app/banco.py`, e vale aqui também.
    contas_existentes = bd.contar_usuarios()

    usuario = os.getenv("AXIS_USUARIO_INICIAL", "").strip()
    senha = os.getenv("AXIS_SENHA_INICIAL", "")
    if not contas_existentes and usuario and senha:
        bd.criar_usuario(usuario, contas.criar_hash(senha))
        contas_existentes = 1
        print(f"Conta inicial '{usuario}' criada. Troque a senha depois do "
              "primeiro acesso e remova AXIS_SENHA_INICIAL do painel.",
              flush=True)

    if not contas_existentes:
        print("AVISO: nenhuma conta cadastrada — o app vai barrar todo mundo,\n"
              "  inclusive você. Defina AXIS_USUARIO_INICIAL e\n"
              "  AXIS_SENHA_INICIAL nos segredos do serviço e reinicie.",
              file=sys.stderr, flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
