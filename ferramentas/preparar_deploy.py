#!/usr/bin/env python3
"""Checagem de arranque para o contêiner publicado."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main() -> int:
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
    contas_existentes = bd.contar_usuarios()

    usuario = os.getenv("AXIS_USUARIO_INICIAL", "").strip()
    senha = os.getenv("AXIS_SENHA_INICIAL", "")
    if not contas_existentes and usuario and senha:
        bd.criar_usuario(usuario, contas.criar_hash(senha), verificado=True)
        contas_existentes = 1
        print(f"Conta inicial '{usuario}' criada. Troque a senha depois do "
              "primeiro acesso e remova AXIS_SENHA_INICIAL do painel.",
              flush=True)

    from app import email_envio
    if not email_envio.smtp_configurado():
        print("AVISO: AXIS_SMTP_HOST não definido — e-mail em MODO DEV.\n"
              "  Nenhum e-mail sai, e o link de confirmação aparece na tela:\n"
              "  qualquer pessoa confirma qualquer endereço. Configure\n"
              "  AXIS_SMTP_* e AXIS_URL_BASE antes de abrir o cadastro.",
              file=sys.stderr, flush=True)
    if not os.getenv("AXIS_CONTATO", "").strip():
        print("AVISO: AXIS_CONTATO não definido — a página /privacidade\n"
              "  aparece sem canal de contato, o que a LGPD exige.",
              file=sys.stderr, flush=True)

    if not contas_existentes:
        print("AVISO: nenhuma conta cadastrada — o app vai barrar todo mundo,\n"
              "  inclusive você. Defina AXIS_USUARIO_INICIAL e\n"
              "  AXIS_SENHA_INICIAL nos segredos do serviço e reinicie.",
              file=sys.stderr, flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
