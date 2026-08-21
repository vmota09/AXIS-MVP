"""
Responsabilidade técnica do laudo — quem assume, e como isso é declarado.

O PROBLEMA QUE ESTE MÓDULO RESOLVE
----------------------------------
O AXIS é pré-diagnóstico de triagem, e o CLAUDE.md registra que laudo de
acessibilidade exige ART ou RRT de profissional habilitado no CREA ou no CAU.
Até aqui o sistema tinha apenas um campo `auditor` de texto livre — que não
distingue quem segurou o celular de quem responde tecnicamente pelo documento.
São papéis diferentes e frequentemente pessoas diferentes: a coleta em campo
pode ser feita por estagiário, a responsabilidade não.

DECISÃO EXPLÍCITA: O AXIS NÃO ASSINA NADA
-----------------------------------------
O roadmap de curto prazo pedia decidir *como* o profissional assina o laudo.
A decisão é a mais simples que funciona: **o AXIS não implementa assinatura.**
Ele registra a declaração de responsabilidade técnica e imprime o campo de
assinatura no laudo; assinar é ato do profissional, feito fora do sistema —
à caneta no PDF impresso ou por certificado ICP-Brasil em ferramenta externa.

Por que não construir assinatura digital agora: uma assinatura criptográfica
mal feita é pior que nenhuma, porque aparenta validade jurídica que não tem.
Equipe de duas pessoas não sustenta cadeia de certificados, carimbo do tempo
e revogação. Quando houver demanda real, integrar com o gov.br/ITI é um item
de médio prazo — não uma invenção nossa.

REGRA DE TUDO-OU-NADA
---------------------
Responsabilidade técnica só é reconhecida com os três dados presentes: nome,
conselho + registro, e número da ART ou RRT. Preenchimento parcial NÃO conta
como parcialmente responsável — o laudo o trata como ausente e diz isso em
voz alta. É a regra nº5 do CLAUDE.md aplicada ao campo jurídico: sugerir
respaldo profissional onde não há é a mesma classe de erro que atestar
acessibilidade onde não há.

O sistema NÃO valida o registro contra o CAU nem contra o CREA. Não há
consulta a base oficial aqui, e o formato varia por estado e por conselho —
inventar validação daria falsa sensação de conferência. O que o sistema faz é
declarar de quem é o dado, e de onde ele veio: foi digitado por quem preencheu.
"""

CONSELHOS = ("CAU", "CREA")

# Nome do documento de responsabilidade, por conselho. RRT é do CAU
# (arquitetos e urbanistas), ART é do CREA (engenheiros e técnicos).
DOCUMENTO = {"CAU": "RRT", "CREA": "ART"}


def _texto(valor) -> str:
    return " ".join(str(valor).split()) if valor else ""


def normalizar(medicoes: dict) -> dict:
    """Extrai e higieniza os campos de responsabilidade técnica das medições.

    Devolve sempre o mesmo formato de dicionário, com `completo` dizendo se a
    responsabilidade pode ser declarada no laudo. Campo ausente vira string
    vazia — nunca `None` disfarçado de texto, que acabaria impresso como
    "None" no laudo.
    """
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
    """O que falta, em linguagem de quem preenche o formulário.

    Existe para o laudo poder dizer o que está faltando em vez de só omitir —
    um campo em branco é lido como esquecimento; a lista é lida como pendência.
    """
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
    """Uma linha identificando o responsável, para listagem e exportação.

    Vazio quando a responsabilidade não está completa: uma listagem que
    mostrasse só o nome faria o laudo parecer assumido por alguém.
    """
    if not dados.get("completo"):
        return ""
    return (f"{dados['nome']} — {dados['conselho']} {dados['registro']} — "
            f"{dados['documento']} {dados['numero_documento']}")
