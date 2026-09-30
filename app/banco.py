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

            # Usuários. O identificador é o e-mail (verificado pelo link de
            # cadastro). Sem papéis nem permissões — ver a doutrina em
            # `app/contas.py`. A senha nunca é guardada, apenas o hash scrypt
            # com sal próprio. `organizacao` é opcional (escritório/instituição
            # a que a pessoa pertence).
            #
            # MIGRAÇÃO DE BANCO LEGADO: a versão anterior tinha a tabela com
            # `usuario` como PK (login mínimo, sem e-mail). `ADD COLUMN` não
            # renomeia coluna nem troca PK, então um banco antigo precisa ser
            # RECONSTRUÍDO: cria a tabela nova, copia `usuario` -> `email`
            # (o identificador antigo passa a ser o e-mail e é dado como
            # verificado, pois era conta que já entrava), e substitui a antiga.
            # Sem isto, o app quebra no primeiro acesso a um banco pré-e-mail —
            # inclusive o banco do celular do auditor.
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
        """Reconstrói a tabela `usuarios` antiga (PK `usuario`) na nova (`email`).

        Só age quando a tabela existe, tem `usuario` e NÃO tem `email`. Copia
        cada login antigo como e-mail já verificado, preservando o hash da
        senha e a data de criação, e traz `nome`/`organizacao` se o banco
        intermediário já os tinha. Idempotente: depois de migrar, a condição
        deixa de ser verdadeira.
        """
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
        # Login antigo vira e-mail e já entra como verificado: era uma conta
        # que a equipe criou no servidor e que já autenticava.
        con.execute(
            f"INSERT INTO usuarios "
            f"(email, nome, organizacao, senha_hash, email_verificado, criado_em) "
            f"SELECT usuario, {col_nome}, {col_org}, senha_hash, 1, criado_em "
            f"FROM usuarios_legado")
        con.execute("DROP TABLE usuarios_legado")

    # -- usuários ----------------------------------------------------------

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
        """Cadastra um usuário novo, ou atualiza a senha/perfil de um existente.

        Reenviar o mesmo e-mail sobrescreve a senha (é como a CLI troca a senha
        e como a redefinição grava a nova). `nome`/`organizacao`/`verificado`
        só sobrescrevem quando passados — na troca de senha eles vêm ausentes,
        e o perfil e o estado de verificação são preservados via COALESCE. Isso
        importa: sem preservar, redefinir a senha (que não passa `verificado`)
        derrubaria a verificação de uma conta já confirmada.
        """
        agora = datetime.now().isoformat(timespec="seconds")
        # `email_verificado` é NOT NULL — não pode ir NULL no VALUES, e o
        # SQLite valida a constraint sobre o valor proposto antes de resolver
        # o ON CONFLICT. Então, quando `verificado` não foi passado (troca de
        # senha, redefinição), preservamos o valor atual — 0 para conta nova.
        # É isso que impede uma redefinição de senha de derrubar a verificação.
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
        """Edita nome, organização e local de atuação. String vazia limpa;
        None deixa como está."""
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
