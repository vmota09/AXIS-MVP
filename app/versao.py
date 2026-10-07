"""Que commit está no ar?"""

import json
import os
import re
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent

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


# Fonte 2: o .git do repositório

def _do_git() -> str | None:
    """Lê o HEAD direto dos arquivos do .git."""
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


# Fonte 3: a API do Hugging Face

def _consultar_hub(espaco: str) -> dict:
    """Metadados do Space no Hub."""
    import urllib.request

    url = f"https://huggingface.co/api/spaces/{espaco}"
    with urllib.request.urlopen(url, timeout=5) as resposta:
        return json.loads(resposta.read())


def _do_hugging_face() -> str | None:
    """Pergunta ao Hub qual commit o Space está executando."""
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

    runtime = dados.get("runtime") or {}
    sha = _valido(runtime.get("sha") or dados.get("sha") or "")
    if sha:
        _sha_hf, _hf_consultado = sha, True
    return sha
