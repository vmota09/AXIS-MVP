"""
Persistência das auditorias.

DOIS MOTORES, UMA INTERFACE
---------------------------
- Sem `DATABASE_URL`: SQLite em arquivo. É o padrão e basta para o MVP.
- Com `DATABASE_URL`: Postgres. Serve para plugar um banco gratuito
  (Neon, Supabase, Render) sem tocar em mais nada da aplicação.

POR QUE ISSO EXISTE
-------------------
No Render free o disco é efêmero: a cada restart o arquivo do SQLite some
junto com todo o histórico. Um Postgres externo resolve; enquanto ele não
existir, a rede de segurança é o download do laudo na hora e o
`/api/exportar/tudo`.

Se a `DATABASE_URL` estiver definida mas o banco não responder, caímos para o
SQLite com aviso no log em vez de derrubar o serviço. Perder o histórico é
ruim; perder a auditoria que o auditor está fazendo agora, em campo, é pior.

Conexão por operação, sem pool: o volume é de dezenas de auditorias por dia.
"""

import json
import os
import sqlite3
import sys
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from . import responsavel

COLUNAS_LISTA = ("id", "criado_em", "local", "auditor", "responsavel",
                 "indice", "classificacao")
COLUNAS_COMPLETA = COLUNAS_LISTA + ("medicoes_json", "resultado_json")


def _normalizar_url(url: str) -> str:
    """Converte o esquema legado `postgres://` para `postgresql://`.

    Vários provedores gratuitos ainda entregam a URL no formato antigo.
    """
    bruta = url.strip()
    for antigo in ("postgres://", "postgresql://"):
        if bruta.lower().startswith(antigo):
            return "postgresql://" + bruta[len(antigo):]
    return bruta


class Banco:
    """Acesso às auditorias, indiferente ao motor por baixo."""

    def __init__(self, motor: str, caminho: Path | None = None,
                 url: str | None = None):
        self.motor = motor
        self.caminho = caminho
        self.url = url
        self._ph = "%s" if motor == "postgres" else "?"

    @contextmanager
    def _conexao(self):
        if self.motor == "postgres":
            import psycopg
            con = psycopg.connect(self.url)
        else:
            con = sqlite3.connect(self.caminho)
        try:
            yield con
            con.commit()
        finally:
            con.close()

    def iniciar(self):
        # REAL no SQLite é float de 8 bytes; no Postgres é de 4 e arredondaria
        # o índice. DOUBLE PRECISION mantém o mesmo número nos dois lados.
        tipo_real = "DOUBLE PRECISION" if self.motor == "postgres" else "REAL"
        with self._conexao() as con:
            con.execute(f"""CREATE TABLE IF NOT EXISTS auditorias (
                id TEXT PRIMARY KEY,
                criado_em TEXT NOT NULL,
                local TEXT,
                auditor TEXT,
                responsavel TEXT,
                indice {tipo_real},
                classificacao TEXT,
                medicoes_json TEXT,
                resultado_json TEXT
            )""")
            # Migração para bancos criados antes da responsabilidade técnica.
            # `ADD COLUMN` é a única alteração de esquema que SQLite e Postgres
            # aceitam igual, e é suficiente enquanto só acrescentarmos coluna.
            # Sem isto, um banco antigo quebraria no INSERT — e o disco do
            # auditor em campo é justamente o banco antigo.
            for coluna in self._colunas_faltando(con):
                con.execute(f"ALTER TABLE auditorias ADD COLUMN {coluna} TEXT")

            # Usuários. Uma tabela, três colunas, sem papéis nem permissões —
            # ver a doutrina em `app/contas.py`. A senha nunca é guardada,
            # apenas o hash scrypt com sal próprio.
            con.execute("""CREATE TABLE IF NOT EXISTS usuarios (
                usuario TEXT PRIMARY KEY,
                senha_hash TEXT NOT NULL,
                criado_em TEXT NOT NULL
            )""")
        return self

    # -- usuários ----------------------------------------------------------

    def criar_usuario(self, usuario: str, senha_hash: str) -> None:
        """Cadastra ou troca a senha. Não há cadastro aberto: quem chama é a
        ferramenta de linha de comando, nunca um endpoint."""
        valores = (usuario, senha_hash,
                   datetime.now().isoformat(timespec="seconds"))
        marcas = ",".join([self._ph] * 3)
        with self._conexao() as con:
            con.execute(
                f"INSERT INTO usuarios (usuario, senha_hash, criado_em) "
                f"VALUES ({marcas}) ON CONFLICT (usuario) DO UPDATE SET "
                f"senha_hash=EXCLUDED.senha_hash", valores)

    def hash_do_usuario(self, usuario: str) -> str | None:
        with self._conexao() as con:
            linha = con.execute(
                f"SELECT senha_hash FROM usuarios WHERE usuario = {self._ph}",
                (usuario,)).fetchone()
        return linha[0] if linha else None

    def contar_usuarios(self) -> int:
        with self._conexao() as con:
            return con.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0]

    def listar_usuarios(self) -> list[str]:
        with self._conexao() as con:
            return [l[0] for l in con.execute(
                "SELECT usuario FROM usuarios ORDER BY usuario").fetchall()]

    def _colunas_faltando(self, con) -> list[str]:
        """Colunas de COLUNAS_COMPLETA que ainda não existem na tabela."""
        if self.motor == "postgres":
            existentes = {l[0] for l in con.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'auditorias'").fetchall()}
        else:
            existentes = {l[1] for l in con.execute(
                "PRAGMA table_info(auditorias)").fetchall()}
        return [c for c in COLUNAS_COMPLETA if c not in existentes]

    def salvar(self, id_: str, medicoes: dict, resultado: dict,
               criado_em: str | None = None):
        """Grava a auditoria. Reenviar o mesmo id sobrescreve em vez de falhar."""
        valores = (
            id_,
            criado_em or datetime.now().isoformat(timespec="seconds"),
            resultado["local"],
            resultado.get("auditor"),
            responsavel.descricao(resultado.get("responsavel_tecnico") or {}),
            resultado["indice_conformidade"],
            resultado["classificacao"],
            json.dumps(medicoes, ensure_ascii=False),
            json.dumps(resultado, ensure_ascii=False),
        )
        marcas = ",".join([self._ph] * len(valores))
        atualiza = ",".join(f"{c}=EXCLUDED.{c}" for c in COLUNAS_COMPLETA[1:])
        with self._conexao() as con:
            con.execute(
                f"INSERT INTO auditorias ({','.join(COLUNAS_COMPLETA)}) "
                f"VALUES ({marcas}) "
                f"ON CONFLICT (id) DO UPDATE SET {atualiza}", valores)

    def listar(self, limite: int = 100) -> list[dict]:
        """Resumo das auditorias, da mais recente para a mais antiga."""
        with self._conexao() as con:
            linhas = con.execute(
                f"SELECT {','.join(COLUNAS_LISTA)} FROM auditorias "
                f"ORDER BY criado_em DESC LIMIT {self._ph}", (limite,)).fetchall()
        return [dict(zip(COLUNAS_LISTA, linha)) for linha in linhas]

    def todas(self) -> list[dict]:
        """Tudo o que há no banco, com os dicionários já desserializados.

        É a base da exportação: com isto o laudo pode ser regenerado mesmo que
        o disco onde ele foi gravado já não exista.
        """
        with self._conexao() as con:
            linhas = con.execute(
                f"SELECT {','.join(COLUNAS_COMPLETA)} FROM auditorias "
                f"ORDER BY criado_em DESC").fetchall()

        auditorias = []
        for linha in linhas:
            registro = dict(zip(COLUNAS_COMPLETA, linha))
            registro["medicoes"] = json.loads(registro.pop("medicoes_json") or "{}")
            registro["resultado"] = json.loads(registro.pop("resultado_json") or "{}")
            auditorias.append(registro)
        return auditorias

    def contar(self) -> int:
        with self._conexao() as con:
            return con.execute("SELECT COUNT(*) FROM auditorias").fetchone()[0]

    def limpar(self):
        """Esvazia a tabela. Usado pelo teste de integração do Postgres."""
        with self._conexao() as con:
            con.execute("DELETE FROM auditorias")


def abrir(caminho_sqlite: Path) -> Banco:
    """Devolve o banco a ser usado, já com a tabela criada."""
    url = (os.getenv("DATABASE_URL") or "").strip()
    if url:
        try:
            return Banco("postgres", url=_normalizar_url(url)).iniciar()
        except Exception as e:  # noqa: BLE001 — driver ausente, rede, senha…
            print(f"AVISO: DATABASE_URL definida, mas o Postgres não respondeu "
                  f"({type(e).__name__}: {e}). Usando SQLite em {caminho_sqlite} "
                  f"— o histórico NÃO sobrevive a um restart. Exporte pelo "
                  f"botão 'Exportar tudo' antes de fechar o dia.",
                  file=sys.stderr, flush=True)
    return Banco("sqlite", caminho=caminho_sqlite).iniciar()
