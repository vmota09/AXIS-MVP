"""Responsabilidade técnica do laudo — quem assume, e como isso é declarado."""

CONSELHOS = ("CAU", "CREA")

DOCUMENTO = {"CAU": "RRT", "CREA": "ART"}


def _texto(valor) -> str:
    return " ".join(str(valor).split()) if valor else ""


def normalizar(medicoes: dict) -> dict:
    """Extrai e higieniza os campos de responsabilidade técnica das medições."""
    conselho = _texto(medicoes.get("resp_conselho")).upper()
    if conselho not in CONSELHOS:
        conselho = ""

    dados = {
        "nome": _texto(medicoes.get("resp_nome")),
        "conselho": conselho,
        "registro": _texto(medicoes.get("resp_registro")).upper(),
        "documento": DOCUMENTO.get(conselho, ""),
        "numero_documento": _texto(medicoes.get("resp_art_rrt")).upper(),
    }
    dados["completo"] = all(
        dados[c] for c in ("nome", "conselho", "registro", "numero_documento"))
    dados["pendencias"] = [] if dados["completo"] else _pendencias(dados)
    return dados


def _pendencias(dados: dict) -> list[str]:
    """O que falta, em linguagem de quem preenche o formulário."""
    faltando = []
    if not dados["nome"]:
        faltando.append("nome do responsável técnico")
    if not dados["conselho"]:
        faltando.append("conselho (CAU ou CREA)")
    if not dados["registro"]:
        faltando.append("número de registro no conselho")
    if not dados["numero_documento"]:
        faltando.append("número da ART ou RRT")
    return faltando


def descricao(dados: dict) -> str:
    """Uma linha identificando o responsável, para listagem e exportação."""
    if not dados.get("completo"):
        return ""
    return (f"{dados['nome']} — {dados['conselho']} {dados['registro']} — "
            f"{dados['documento']} {dados['numero_documento']}")
