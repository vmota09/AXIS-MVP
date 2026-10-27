"""Persistência: SQLite por padrão, Postgres se DATABASE_URL existir.

Se o Postgres não responder, cai para SQLite com aviso em vez de derrubar o
serviço. Todo acesso ao banco passa por aqui.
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
COLUNAS_COMPLETA = COLUNAS_LISTA + ("medicoes_json", "resultado_json", "dono",
                                     "cidade", "tipo_local")
# Fora do INSERT: só a assinatura escreve aqui, e um novo salvar não pode apagá-la.
COLUNAS_EXTRA = ("assinado_em",)


def _normalizar_url(url: str) -> str:
    """Converte o esquema legado `postgres://` para `postgresql://`."""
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
            for coluna in self._colunas_faltando(con):
                con.execute(f"ALTER TABLE auditorias ADD COLUMN {coluna} TEXT")

            self._migrar_usuarios_legado(con)
            inteiro = "INTEGER" if self.motor == "postgres" else "INTEGER"
            con.execute(f"""CREATE TABLE IF NOT EXISTS usuarios (
                email TEXT PRIMARY KEY,
                nome TEXT,
                organizacao TEXT,
                senha_hash TEXT NOT NULL,
                email_verificado {inteiro} NOT NULL DEFAULT 0,
                criado_em TEXT NOT NULL
            )""")
            for coluna, tipo in self._colunas_usuario_faltando(con):
                con.execute(
                    f"ALTER TABLE usuarios ADD COLUMN {coluna} {tipo}")
        return self

    def _colunas_da_tabela(self, con, tabela: str) -> set[str]:
        if self.motor == "postgres":
            return {l[0] for l in con.execute(
                f"SELECT column_name FROM information_schema.columns "
                f"WHERE table_name = {self._ph}", (tabela,)).fetchall()}
        return {l[1] for l in con.execute(
            f"PRAGMA table_info({tabela})").fetchall()}

    def _migrar_usuarios_legado(self, con) -> None:
        """Reconstrói a tabela `usuarios` antiga (PK `usuario`) na nova (`email`)."""
        cols = self._colunas_da_tabela(con, "usuarios")
        if not cols or "usuario" not in cols or "email" in cols:
            return
        tem_nome = "nome" in cols
        tem_org = "organizacao" in cols
        con.execute("ALTER TABLE usuarios RENAME TO usuarios_legado")
        tipo_int = "INTEGER"
        con.execute(f"""CREATE TABLE usuarios (
            email TEXT PRIMARY KEY,
            nome TEXT,
            organizacao TEXT,
            senha_hash TEXT NOT NULL,
            email_verificado {tipo_int} NOT NULL DEFAULT 0,
            criado_em TEXT NOT NULL
        )""")
        col_nome = "nome" if tem_nome else "NULL"
        col_org = "organizacao" if tem_org else "NULL"
        con.execute(
            f"INSERT INTO usuarios "
            f"(email, nome, organizacao, senha_hash, email_verificado, criado_em) "
            f"SELECT usuario, {col_nome}, {col_org}, senha_hash, 1, criado_em "
            f"FROM usuarios_legado")
        con.execute("DROP TABLE usuarios_legado")

    # Usuários

    COLUNAS_USUARIO = (
        ("email", "TEXT"), ("nome", "TEXT"), ("organizacao", "TEXT"),
        ("senha_hash", "TEXT"), ("email_verificado", "INTEGER"),
        ("criado_em", "TEXT"),
    )

    def _colunas_usuario_faltando(self, con) -> list[tuple[str, str]]:
        """Colunas de perfil que um banco intermediário ainda não tem."""
        existentes = self._colunas_da_tabela(con, "usuarios")
        # `email`/`senha_hash`/`criado_em` já vêm do CREATE; só as novas.
        novas = (("nome", "TEXT"), ("organizacao", "TEXT"),
                 ("local_atuacao", "TEXT"),
                 ("email_verificado", "INTEGER"))
        return [(c, t) for c, t in novas if c not in existentes]

    def criar_usuario(self, email: str, senha_hash: str, *,
                      nome: str | None = None, organizacao: str | None = None,
                      local_atuacao: str | None = None,
                      verificado: bool | None = None) -> None:
        """Cadastra um usuário novo, ou atualiza a senha/perfil de um existente."""
        agora = datetime.now().isoformat(timespec="seconds")
        if verificado is None:
            atual = self.usuario(email)
            ver = 1 if (atual and atual["email_verificado"]) else 0
        else:
            ver = 1 if verificado else 0
        valores = (email, nome, organizacao, local_atuacao, senha_hash, ver, agora)
        marcas = ",".join([self._ph] * 7)
        with self._conexao() as con:
            con.execute(
                f"INSERT INTO usuarios "
                f"(email, nome, organizacao, local_atuacao, senha_hash, "
                f"email_verificado, criado_em) VALUES ({marcas}) "
                f"ON CONFLICT (email) DO UPDATE SET "
                f"senha_hash=EXCLUDED.senha_hash, "
                f"nome=COALESCE(EXCLUDED.nome, usuarios.nome), "
                f"organizacao=COALESCE(EXCLUDED.organizacao, usuarios.organizacao), "
                f"local_atuacao=COALESCE(EXCLUDED.local_atuacao, usuarios.local_atuacao), "
                f"email_verificado=EXCLUDED.email_verificado", valores)

    def hash_do_usuario(self, email: str) -> str | None:
        with self._conexao() as con:
            linha = con.execute(
                f"SELECT senha_hash FROM usuarios WHERE email = {self._ph}",
                (email,)).fetchone()
        return linha[0] if linha else None

    def usuario(self, email: str) -> dict | None:
        """Perfil completo (sem o hash da senha), ou None se não existe."""
        with self._conexao() as con:
            linha = con.execute(
                f"SELECT email, nome, organizacao, local_atuacao, "
                f"email_verificado, criado_em "
                f"FROM usuarios WHERE email = {self._ph}", (email,)).fetchone()
        if not linha:
            return None
        return {"email": linha[0], "nome": linha[1], "organizacao": linha[2],
                "local_atuacao": linha[3], "email_verificado": bool(linha[4]),
                "criado_em": linha[5]}

    def marcar_verificado(self, email: str) -> None:
        with self._conexao() as con:
            con.execute(
                f"UPDATE usuarios SET email_verificado = 1 "
                f"WHERE email = {self._ph}", (email,))

    def atualizar_perfil(self, email: str, *, nome: str | None = None,
                         organizacao: str | None = None,
                         local_atuacao: str | None = None) -> None:
        """Edita nome, organização e local de atuação."""
        campos, valores = [], []
        if nome is not None:
            campos.append(f"nome = {self._ph}")
            valores.append(nome or None)
        if organizacao is not None:
            campos.append(f"organizacao = {self._ph}")
            valores.append(organizacao or None)
        if local_atuacao is not None:
            campos.append(f"local_atuacao = {self._ph}")
            valores.append(local_atuacao or None)
        if not campos:
            return
        valores.append(email)
        with self._conexao() as con:
            con.execute(
                f"UPDATE usuarios SET {', '.join(campos)} "
                f"WHERE email = {self._ph}", tuple(valores))

    def contar_usuarios(self) -> int:
        with self._conexao() as con:
            return con.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0]

    def listar_usuarios(self) -> list[str]:
        with self._conexao() as con:
            return [l[0] for l in con.execute(
                "SELECT email FROM usuarios ORDER BY email").fetchall()]

    def _colunas_faltando(self, con) -> list[str]:
        """Colunas de COLUNAS_COMPLETA que ainda não existem na tabela."""
        if self.motor == "postgres":
            existentes = {l[0] for l in con.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'auditorias'").fetchall()}
        else:
            existentes = {l[1] for l in con.execute(
                "PRAGMA table_info(auditorias)").fetchall()}
        return [c for c in COLUNAS_COMPLETA + COLUNAS_EXTRA if c not in existentes]

    def salvar(self, id_: str, medicoes: dict, resultado: dict,
               criado_em: str | None = None, dono: str | None = None):
        """Grava a auditoria."""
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
            dono,
            resultado.get("cidade"),
            resultado.get("tipo_local"),
        )
        marcas = ",".join([self._ph] * len(valores))
        atualiza = ",".join(f"{c}=EXCLUDED.{c}" for c in COLUNAS_COMPLETA[1:])
        with self._conexao() as con:
            con.execute(
                f"INSERT INTO auditorias ({','.join(COLUNAS_COMPLETA)}) "
                f"VALUES ({marcas}) "
                f"ON CONFLICT (id) DO UPDATE SET {atualiza}", valores)

    def _filtro_dono(self, dono: str | None) -> tuple[str, tuple]:
        """Cláusula WHERE por dono. `None` = sem filtro (uso interno e CLI).

        Auditoria antiga, sem dono, não aparece para ninguém pela API.
        """
        if dono is None:
            return "", ()
        return f" WHERE dono = {self._ph}", (dono,)

    def listar(self, limite: int = 100, dono: str | None = None) -> list[dict]:
        """Resumo das auditorias, da mais recente para a mais antiga."""
        onde, args = self._filtro_dono(dono)
        with self._conexao() as con:
            colunas = COLUNAS_LISTA + ("cidade", "tipo_local") + COLUNAS_EXTRA
            linhas = con.execute(
                f"SELECT {','.join(colunas)} FROM auditorias{onde} "
                f"ORDER BY criado_em DESC LIMIT {self._ph}",
                args + (limite,)).fetchall()
        return [dict(zip(colunas, linha)) for linha in linhas]

    def todas(self, dono: str | None = None) -> list[dict]:
        """Tudo o que há no banco, com os dicionários já desserializados."""
        onde, args = self._filtro_dono(dono)
        with self._conexao() as con:
            linhas = con.execute(
                f"SELECT {','.join(COLUNAS_COMPLETA)} FROM auditorias{onde} "
                f"ORDER BY criado_em DESC", args).fetchall()
        return [self._desserializar(linha) for linha in linhas]

    def obter(self, id_: str, dono: str | None = None) -> dict | None:
        """Uma auditoria completa, ou None se não existe OU não é de `dono`."""
        onde, args = self._filtro_dono(dono)
        filtro = f"{onde} AND id = {self._ph}" if onde else f" WHERE id = {self._ph}"
        with self._conexao() as con:
            linha = con.execute(
                f"SELECT {','.join(COLUNAS_COMPLETA)} FROM auditorias{filtro}",
                args + (id_,)).fetchone()
        return self._desserializar(linha) if linha else None

    @staticmethod
    def _desserializar(linha) -> dict:
        registro = dict(zip(COLUNAS_COMPLETA, linha))
        registro["medicoes"] = json.loads(registro.pop("medicoes_json") or "{}")
        registro["resultado"] = json.loads(registro.pop("resultado_json") or "{}")
        return registro

    def assinar(self, id_: str, dono: str, resultado: dict, responsavel: str,
                assinado_em: str) -> bool:
        """Grava o laudo assinado. False se não existe, não é de `dono` ou já foi assinado."""
        ph = self._ph
        with self._conexao() as con:
            cur = con.execute(
                f"UPDATE auditorias SET resultado_json = {ph}, responsavel = {ph}, "
                f"assinado_em = {ph} "
                f"WHERE id = {ph} AND dono = {ph} AND assinado_em IS NULL",
                (json.dumps(resultado, ensure_ascii=False), responsavel,
                 assinado_em, id_, dono))
            return cur.rowcount == 1

    def contar(self, dono: str | None = None) -> int:
        onde, args = self._filtro_dono(dono)
        with self._conexao() as con:
            return con.execute(
                f"SELECT COUNT(*) FROM auditorias{onde}", args).fetchone()[0]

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
