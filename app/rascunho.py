"""
Rascunho de auditoria — o que a foto já respondeu, antes de perguntar nada.

POR QUE ESTA ETAPA EXISTE
-------------------------
A regra nº7 diz que a foto é o produto e que cada campo manual a menos é ganho
comercial direto. O formulário fazia o contrário: pedia tipo de maçaneta e
presença do SIA, que são exatamente os dois campos que o VLM já responde — e,
como o motor usa `setdefault`, o valor digitado ainda vencia o da imagem. O
auditor trabalhava para suprimir a análise que ele mesmo tinha pedido.

O fluxo agora tem duas etapas:

1. `POST /api/analisar` recebe só as fotos, anonimiza, salva, roda a visão e o
   contraste, e devolve o que conseguiu extrair.
2. `POST /api/auditar` recebe o `rascunho` mais o que a foto NÃO respondeu.

Guardar o rascunho em disco (e não em memória) tem um motivo prático: o
processo pode reiniciar entre as duas chamadas — no Render free isso acontece
sozinho — e o auditor perderia as fotos que já subiu, em campo, no 4G.

O rascunho NÃO é auditoria. Ele não entra no banco, não vira laudo e não conta
no histórico. É material bruto até alguém pedir o laudo.
"""

import json
from pathlib import Path

# Chaves de medição que a imagem consegue preencher hoje. Serve para a tela
# saber o que NÃO perguntar, e para o laudo saber o que veio de onde.
# Quando um parâmetro novo passar a sair da foto, ele entra aqui.
PREENCHIDOS_PELA_IMAGEM = ("macaneta_tipo", "sia_presente", "contraste_lrv_pontos")


def caminho(pasta: Path, id_: str) -> Path:
    return Path(pasta) / f"{id_}_rascunho.json"


def salvar(pasta: Path, id_: str, dados: dict) -> Path:
    destino = caminho(pasta, id_)
    destino.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    return destino


def carregar(pasta: Path, id_: str) -> dict | None:
    """Devolve o rascunho, ou `None` se não existir ou estiver ilegível.

    `None` nunca é erro fatal para quem chama: a auditoria segue sem o
    rascunho, com o que o auditor digitou. Perder o pré-preenchimento é
    aborrecido; perder a auditoria inteira é inaceitável.
    """
    # `id_` vem da rede: pode não ser sequer uma string. Sem a checagem de
    # conteúdo, "../../etc/passwd" viraria caminho de arquivo.
    if not isinstance(id_, str) or not id_.isalnum():
        return None
    try:
        return json.loads(caminho(pasta, id_).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def resumir(medicoes_da_imagem: dict, deteccao: dict | None,
            medida_lrv: dict | None) -> dict:
    """O que mostrar na tela depois de analisar as fotos.

    Separa em três: o que a imagem preencheu (para confirmar), o que ela
    apenas indicou (não vira critério) e o que deu errado na captura (para o
    auditor refazer a foto agora, não depois).
    """
    avisos = []
    if medida_lrv:
        # Bloqueio só aparece quando de fato bloqueou; ressalva aparece
        # sempre, porque é ela que o auditor tem que resolver ainda no local —
        # depois de sair, ninguém confere mais sob que luz estava o piso.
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
        # A tela usa isto para mostrar a pergunta de uma linha que destrava a
        # medida de contraste. Sem resposta, o critério fica não avaliado.
        "confirmar_mesma_luz": bool(
            medida_lrv and medida_lrv.get("exige_confirmacao_de_luz")),
    }
