"""Rascunho de auditoria — o que a foto já respondeu, antes de perguntar nada."""

import json
from pathlib import Path

PREENCHIDOS_PELA_IMAGEM = ("macaneta_tipo", "sia_presente", "contraste_lrv_pontos")


def caminho(pasta: Path, id_: str) -> Path:
    return Path(pasta) / f"{id_}_rascunho.json"


def salvar(pasta: Path, id_: str, dados: dict) -> Path:
    destino = caminho(pasta, id_)
    destino.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    return destino


def carregar(pasta: Path, id_: str) -> dict | None:
    """Devolve o rascunho, ou `None` se não existir ou estiver ilegível."""
    if not isinstance(id_, str) or not id_.isalnum():
        return None
    try:
        return json.loads(caminho(pasta, id_).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def resumir(medicoes_da_imagem: dict, deteccao: dict | None,
            medida_lrv: dict | None) -> dict:
    """O que mostrar na tela depois de analisar as fotos."""
    avisos = []
    if medida_lrv:
        if not medida_lrv.get("confiavel"):
            avisos.extend(medida_lrv.get("alertas") or [])
        avisos.extend(medida_lrv.get("ressalvas") or [])
    if deteccao:
        if deteccao.get("confianca") == "baixa":
            avisos.append("a leitura das fotos ficou com confiança baixa — "
                          "nada dela foi usado como critério")
        qualidade = deteccao.get("qualidade_imagem")
        if qualidade and qualidade != "boa":
            avisos.append(f"a qualidade da imagem foi classificada como "
                          f"'{qualidade}' — vale refazer a captura")

    return {
        "preenchido_pela_foto": {
            chave: medicoes_da_imagem[chave]
            for chave in PREENCHIDOS_PELA_IMAGEM
            if chave in medicoes_da_imagem
        },
        "indicado_pela_foto": deteccao or {},
        "avisos": avisos,
        "confirmar_mesma_luz": bool(
            medida_lrv and medida_lrv.get("exige_confirmacao_de_luz")),
    }
