"""
Configuração por variável de ambiente, com leitura opcional de um `.env`.

POR QUE UM LEITOR PRÓPRIO, E NÃO `python-dotenv`
------------------------------------------------
A regra de estilo do CLAUDE.md é explícita: cada `pip install` é dívida. O que
precisamos do dotenv cabe em vinte linhas e não tem caso de borda relevante
para este projeto — não usamos interpolação de variável, multilinha nem
`.env` encadeado. Trocar por `python-dotenv` depois é substituir esta função,
nada mais.

PRECEDÊNCIA: O AMBIENTE SEMPRE VENCE O ARQUIVO
----------------------------------------------
Uma variável já definida no ambiente NUNCA é sobrescrita pelo `.env`. Isso
importa em produção: no Render e no Hugging Face Spaces a chave é injetada
como variável de ambiente, e um `.env` esquecido dentro da imagem não pode
sequestrar a configuração do serviço publicado.

O `.env` é ferramenta de desenvolvimento local. Ele está no `.gitignore` e
não deve entrar no repositório em nenhuma hipótese — é onde mora a chave.
"""

import os
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


def carregar_env(caminho: Path | str | None = None) -> list[str]:
    """Lê um arquivo `.env` e exporta o que ainda não estiver no ambiente.

    Devolve a lista de nomes que passaram a existir — útil para log e teste.
    Arquivo ausente não é erro: rodar sem `.env` é o caso normal em produção.

    Linha malformada é ignorada em silêncio de propósito. Derrubar a aplicação
    porque alguém deixou um comentário torto no `.env` seria trocar um
    problema de configuração por um de disponibilidade, o mesmo critério já
    aplicado em `_resolver_dados` no `app/main.py`.
    """
    arquivo = Path(caminho) if caminho else BASE / ".env"
    if not arquivo.is_file():
        return []

    definidas = []
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#"):
            continue
        if linha.startswith("export "):          # tolera o formato de shell
            linha = linha[len("export "):].lstrip()
        if "=" not in linha:
            continue
        nome, _, valor = linha.partition("=")
        nome = nome.strip()
        valor = valor.strip().strip('"').strip("'")
        if not nome or nome in os.environ:       # ambiente vence o arquivo
            continue
        os.environ[nome] = valor
        definidas.append(nome)
    return definidas


def chave_gemini() -> str | None:
    """A chave da API do Gemini, ou None se não estiver configurada."""
    return os.getenv("GEMINI_API_KEY") or None


def estado_visao() -> dict:
    """Diagnóstico da camada de visão, seguro para expor em endpoint público.

    NÃO devolve a chave, nem prefixo, nem sufixo dela. `/api/versao` é aberto
    e serve para conferir deploy no celular, em rede que não controlamos —
    qualquer fragmento de credencial ali seria vazamento gratuito. Para saber
    *se* a chave certa foi carregada existe `ferramentas/aferir_visao.py`, que
    roda na máquina de quem tem a chave.
    """
    return {
        "configurada": chave_gemini() is not None,
        "modelo": os.getenv("AXIS_VLM_MODELO", "gemini-3.5-flash-lite"),
    }
