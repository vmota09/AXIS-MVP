#!/usr/bin/env python3
"""
Contas do AXIS — criar, listar e trocar senha.

Não existe cadastro aberto de propósito: enquanto o produto está indo para os
primeiros usuários, conta se cria aqui, no servidor, por quem tem acesso a
ele. Ver a doutrina em `app/contas.py`.

    python3 ferramentas/usuario.py criar vitoria
    python3 ferramentas/usuario.py listar
    python3 ferramentas/usuario.py senha vitoria      # troca a senha

A senha é pedida sem eco no terminal e nunca vai como argumento — argumento
fica no histórico do shell e na lista de processos.
"""

import argparse
import getpass
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import banco, config, contas  # noqa: E402

MINIMO_SENHA = 8


def _abrir_banco():
    config.carregar_env()
    dados = Path(os.getenv("AXIS_DADOS")
                 or Path(__file__).resolve().parent.parent / "dados")
    dados.mkdir(parents=True, exist_ok=True)
    return banco.abrir(dados / "axis.db")


def _pedir_senha() -> str | None:
    senha = getpass.getpass("Senha: ")
    if len(senha) < MINIMO_SENHA:
        print(f"Senha muito curta (mínimo {MINIMO_SENHA} caracteres).",
              file=sys.stderr)
        return None
    if senha != getpass.getpass("Repita a senha: "):
        print("As senhas não conferem.", file=sys.stderr)
        return None
    return senha


def comando_criar(args) -> int:
    bd = _abrir_banco()
    email = contas.normalizar_email(args.usuario)
    if not email:
        print("Informe um e-mail válido (o e-mail é o identificador da conta).",
              file=sys.stderr)
        return 1
    if bd.hash_do_usuario(email) and not args.forcar:
        print(f"'{email}' já existe. Use `senha {email}` para trocar a "
              f"senha, ou --forcar para sobrescrever.", file=sys.stderr)
        return 1
    senha = _pedir_senha()
    if senha is None:
        return 1
    # Conta criada no servidor por quem tem acesso a ele já nasce verificada:
    # não há e-mail a confirmar quando é a própria equipe cadastrando.
    bd.criar_usuario(email, contas.criar_hash(senha), verificado=True)
    print(f"Conta '{email}' pronta (e-mail já verificado).")
    if not os.getenv("AXIS_SEGREDO"):
        print("\nATENÇÃO: AXIS_SEGREDO não está definido no .env. Sem ele o\n"
              "servidor sorteia um segredo a cada reinício e todo mundo é\n"
              "deslogado. Gere um e guarde no .env:\n\n"
              "    python3 -c \"import secrets; print(secrets.token_hex(32))\"\n",
              file=sys.stderr)
    return 0


def comando_senha(args) -> int:
    bd = _abrir_banco()
    email = contas.normalizar_email(args.usuario)
    if not email or not bd.hash_do_usuario(email):
        print(f"'{args.usuario.strip()}' não existe.", file=sys.stderr)
        return 1
    senha = _pedir_senha()
    if senha is None:
        return 1
    bd.criar_usuario(email, contas.criar_hash(senha))
    print(f"Senha de '{email}' trocada.")
    return 0


def comando_listar(args) -> int:
    bd = _abrir_banco()
    usuarios = bd.listar_usuarios()
    if not usuarios:
        print("Nenhuma conta cadastrada. Sem conta, ninguém entra no sistema.")
        return 0
    print(f"{len(usuarios)} conta(s):")
    for u in usuarios:
        print("  ", u)
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="Contas de acesso ao AXIS.")
    sub = p.add_subparsers(dest="comando", required=True)

    c = sub.add_parser("criar", help="cria uma conta")
    c.add_argument("usuario")
    c.add_argument("--forcar", action="store_true",
                   help="sobrescreve conta existente")
    c.set_defaults(func=comando_criar)

    t = sub.add_parser("senha", help="troca a senha de uma conta")
    t.add_argument("usuario")
    t.set_defaults(func=comando_senha)

    l = sub.add_parser("listar", help="lista as contas")
    l.set_defaults(func=comando_listar)

    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
