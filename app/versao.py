"""
Que commit está no ar?

Pergunta operacional chata de responder e que custa caro errar: o Space
reconstrói sozinho a cada push, e sem isto não há como saber se o que está
rodando no celular já tem a correção que você acabou de subir — ou se você
está depurando código que ainda não foi publicado.

São três fontes, tentadas nesta ordem:

1. `AXIS_COMMIT` — gravado na imagem pelo build (veja o `Dockerfile`).
   Resposta exata para qualquer imagem construída por você.
2. O `.git` do repositório — vale em desenvolvimento local. Lido direto dos
   arquivos, sem chamar o binário `git`, que não existe na imagem slim.
3. A API do Hugging Face — dentro de um Space, `SPACE_ID` está no ambiente e o
   Hub informa qual commit está *em execução*. É a única fonte que não depende
   de nada ter sido preparado no build, e por isso a que salva o deploy.

Nenhuma delas disponível: `fonte` vira `"desconhecido"` e `commit` vira `null`.
Nunca devolvemos um hash aproximado — é a regra 3 do CLAUDE.md aplicada ao
deploy: versão inventada é pior que versão ausente.
"""

import json
import os
import re
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent

# Aceita hash completo ou abreviado. Serve para descartar lixo do ambiente
# ("dev", "latest", string vazia) antes de anunciá-lo como versão.
_FORMATO_SHA = re.compile(r"[0-9a-f]{7,40}")

_sha_hf: str | None = None
_hf_consultado = False


def atual(versao_app: str) -> dict:
    """Identificação da versão em execução, pronta para virar JSON."""
    commit, fonte = _descobrir()
    return {
        "versao": versao_app,
        "commit": commit,
        "commit_curto": commit[:7] if commit else None,
        "fonte": fonte,
        "space": os.getenv("SPACE_ID"),
    }


def _descobrir() -> tuple[str | None, str]:
    do_build = _valido(os.getenv("AXIS_COMMIT", ""))
    if do_build:
        return do_build, "build"

    do_git = _do_git()
    if do_git:
        return do_git, "git"

    do_hub = _do_hugging_face()
    if do_hub:
        return do_hub, "hugging_face"

    return None, "desconhecido"


def _valido(texto: str) -> str | None:
    texto = (texto or "").strip().lower()
    return texto if _FORMATO_SHA.fullmatch(texto) else None


# ---------------------------------------------------------------------------
# Fonte 2: o .git do repositório
# ---------------------------------------------------------------------------

def _do_git() -> str | None:
    """Lê o HEAD direto dos arquivos do .git.

    Sem subprocesso de propósito: a imagem `python:slim` não traz o `git`, e
    chamar binário que pode não existir é uma forma boba de derrubar um
    endpoint cujo único trabalho é informar um número.
    """
    try:
        git = BASE / ".git"

        # Em worktree, .git é um ARQUIVO com "gitdir: /caminho/real".
        if git.is_file():
            destino = git.read_text(encoding="utf-8").strip()
            if not destino.startswith("gitdir:"):
                return None
            apontado = Path(destino.split(":", 1)[1].strip())
            git = apontado if apontado.is_absolute() else BASE / apontado

        cabeca = git / "HEAD"
        if not cabeca.is_file():
            return None

        conteudo = cabeca.read_text(encoding="utf-8").strip()
        if not conteudo.startswith("ref:"):
            return _valido(conteudo)          # HEAD destacado: já é o sha

        ref = conteudo.split(":", 1)[1].strip()
        solta = git / ref
        if solta.is_file():
            return _valido(solta.read_text(encoding="utf-8").strip())

        # Depois de um `git gc` as refs saem de refs/heads/ e vão para cá.
        empacotadas = git / "packed-refs"
        if empacotadas.is_file():
            for linha in empacotadas.read_text(encoding="utf-8").splitlines():
                if linha.endswith(f" {ref}"):
                    return _valido(linha.split()[0])
        return None
    except OSError:
        return None


# ---------------------------------------------------------------------------
# Fonte 3: a API do Hugging Face
# ---------------------------------------------------------------------------

def _consultar_hub(espaco: str) -> dict:
    """Metadados do Space no Hub. Isolado numa função para poder ser testado
    sem rede."""
    import urllib.request

    url = f"https://huggingface.co/api/spaces/{espaco}"
    with urllib.request.urlopen(url, timeout=5) as resposta:
        return json.loads(resposta.read())


def _do_hugging_face() -> str | None:
    """Pergunta ao Hub qual commit o Space está executando.

    O resultado fica em cache: para o commit mudar é preciso um rebuild, e o
    rebuild reinicia o processo inteiro. Falha não entra em cache — timeout de
    rede não deve condenar o endpoint a responder "desconhecido" para sempre.
    """
    global _sha_hf, _hf_consultado

    espaco = os.getenv("SPACE_ID")
    if not espaco:
        return None
    if _hf_consultado:
        return _sha_hf

    try:
        dados = _consultar_hub(espaco)
    except Exception:  # noqa: BLE001 — sem versão é melhor que endpoint quebrado
        return None

    # `runtime.sha` é o commit que está de fato rodando; `sha` é o topo do
    # repositório. Entre o push e o fim do rebuild os dois são diferentes, e
    # quem pergunta quer saber o que está no ar.
    runtime = dados.get("runtime") or {}
    sha = _valido(runtime.get("sha") or dados.get("sha") or "")
    if sha:
        _sha_hf, _hf_consultado = sha, True
    return sha
