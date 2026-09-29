"""
Motor de regras do AXIS.

Recebe um dicionário de medições (vindas do celular, do usuário ou da camada
de visão) e devolve uma lista de resultados de conformidade + índice geral.

PRINCÍPIO DE PROJETO
--------------------
Este módulo é 100% determinístico. Nenhuma chamada de rede, nenhum modelo,
nenhuma aleatoriedade. A mesma entrada sempre produz a mesma saída — o que
torna o laudo auditável e defensável tecnicamente.

Toda incerteza vive na camada de visão (app/vision.py). Aqui só há aritmética.
"""

from dataclasses import dataclass, asdict
from typing import Any

from . import nbr9050 as N
from . import responsavel


# ---------------------------------------------------------------------------
# Estruturas de saída
# ---------------------------------------------------------------------------

STATUS_CONFORME = "conforme"
STATUS_NAO_CONFORME = "nao_conforme"
STATUS_NAO_AVALIADO = "nao_avaliado"


@dataclass
class Resultado:
    codigo: str
    descricao: str
    item_norma: str
    severidade: str
    status: str
    valor_medido: Any
    unidade: str
    limite: str
    mensagem: str
    recomendacao: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------------------
# Verificadores primitivos
# ---------------------------------------------------------------------------

def _limite_texto(p: N.Parametro) -> str:
    if p.valores_aceitos:
        return " ou ".join(str(v) for v in p.valores_aceitos)
    if p.minimo is not None and p.maximo is not None:
        if p.minimo == p.maximo:
            return f"= {p.minimo} {p.unidade}"
        return f"entre {p.minimo} e {p.maximo} {p.unidade}"
    if p.minimo is not None:
        return f"≥ {p.minimo} {p.unidade}"
    if p.maximo is not None:
        return f"≤ {p.maximo} {p.unidade}"
    return "—"


def _nao_avaliado(p: N.Parametro) -> Resultado:
    return Resultado(
        codigo=p.codigo, descricao=p.descricao, item_norma=p.item,
        severidade=p.severidade, status=STATUS_NAO_AVALIADO,
        valor_medido=None, unidade=p.unidade, limite=_limite_texto(p),
        mensagem="Não avaliado — medição ausente nesta auditoria.",
        recomendacao="Colete esta medição em nova visita para fechar o laudo.",
    )


def verificar_numerico(p: N.Parametro, valor: float | None,
                       tolerancia: float = 0.0) -> Resultado:
    """Compara um valor numérico com os limites do parâmetro.

    `tolerancia` permite absorver a incerteza do instrumento de medida.
    Use com muito critério: tolerância generosa gera falso "conforme", que é
    o erro mais grave possível num laudo de acessibilidade.
    """
    if valor is None:
        return _nao_avaliado(p)

    ok = True
    if p.minimo is not None and valor < (p.minimo - tolerancia):
        ok = False
    if p.maximo is not None and valor > (p.maximo + tolerancia):
        ok = False

    if ok:
        msg = f"Medido {valor:g} {p.unidade} — dentro do limite ({_limite_texto(p)})."
        rec = ""
    else:
        msg = f"Medido {valor:g} {p.unidade} — fora do limite ({_limite_texto(p)})."
        rec = p.observacao or "Adequar ao parâmetro normativo."

    return Resultado(
        codigo=p.codigo, descricao=p.descricao, item_norma=p.item,
        severidade=p.severidade,
        status=STATUS_CONFORME if ok else STATUS_NAO_CONFORME,
        valor_medido=valor, unidade=p.unidade, limite=_limite_texto(p),
        mensagem=msg, recomendacao=rec,
    )


def verificar_categoria(p: N.Parametro, valor: Any) -> Resultado:
    """Compara um valor categórico ou booleano com os valores aceitos."""
    if valor is None:
        return _nao_avaliado(p)

    ok = valor in p.valores_aceitos

    # Booleano lê melhor como "presente / ausente" do que como True / False.
    if isinstance(valor, bool):
        msg = ("Presente — conforme." if ok
               else "Ausente — item exigido pela norma não foi identificado.")
        rec = "" if ok else (p.observacao or "Instalar o elemento exigido.")
    elif ok:
        msg = f"Detectado '{valor}' — conforme."
        rec = ""
    else:
        aceitos = " ou ".join(str(v) for v in p.valores_aceitos)
        msg = f"Detectado '{valor}' — esperado {aceitos}."
        rec = p.observacao or "Substituir pelo tipo previsto na norma."

    return Resultado(
        codigo=p.codigo, descricao=p.descricao, item_norma=p.item,
        severidade=p.severidade,
        status=STATUS_CONFORME if ok else STATUS_NAO_CONFORME,
        valor_medido=valor, unidade=p.unidade, limite=_limite_texto(p),
        mensagem=msg, recomendacao=rec,
    )


# ---------------------------------------------------------------------------
# Regras compostas (as que não são "valor contra limite")
# ---------------------------------------------------------------------------

def verificar_rampa(inclinacao_pct: float | None,
                    desnivel_m: float | None = None) -> list[Resultado]:
    """Verifica a rampa em duas frentes: inclinação absoluta e a relação
    entre inclinação e desnível vencido por segmento (tabela do item 6.6.2).
    """
    resultados = [verificar_numerico(N.RAMPA_INCLINACAO_MAX, inclinacao_pct)]

    if inclinacao_pct is None or desnivel_m is None:
        return resultados

    limite_desnivel = None
    for faixa_min, faixa_max, desnivel_max in N.RAMPA_TABELA_DESNIVEL:
        if faixa_min < inclinacao_pct <= faixa_max:
            limite_desnivel = desnivel_max
            break

    # Inclinação acima de 8,33% já foi reprovada acima; não duplica o erro.
    if inclinacao_pct > N.RAMPA_INCLINACAO_MAX.maximo:
        return resultados

    if limite_desnivel is None:
        msg = (f"Inclinação de {inclinacao_pct:g}% não impõe limite de desnível "
               f"por segmento.")
        status = STATUS_CONFORME
        rec = ""
    elif desnivel_m <= limite_desnivel:
        msg = (f"Desnível de {desnivel_m:g} m com inclinação de {inclinacao_pct:g}% "
               f"— dentro do limite de {limite_desnivel:g} m por segmento.")
        status = STATUS_CONFORME
        rec = ""
    else:
        msg = (f"Desnível de {desnivel_m:g} m com inclinação de {inclinacao_pct:g}% "
               f"excede o limite de {limite_desnivel:g} m por segmento.")
        status = STATUS_NAO_CONFORME
        rec = "Dividir a rampa em segmentos com patamar intermediário de no mínimo 1,20 m."

    resultados.append(Resultado(
        codigo="RAM05", descricao="Desnível vencido por segmento de rampa",
        item_norma="6.6.2 (Tabela)", severidade="alto", status=status,
        valor_medido=desnivel_m, unidade="m",
        limite=f"≤ {limite_desnivel} m" if limite_desnivel else "sem limite",
        mensagem=msg, recomendacao=rec,
    ))
    return resultados


def verificar_desnivel_entrada(desnivel_mm: float | None) -> Resultado:
    """Classifica o desnível de soleira em três faixas normativas."""
    p = N.DESNIVEL_DISPENSA_TRATAMENTO
    if desnivel_mm is None:
        return _nao_avaliado(p)

    if desnivel_mm <= N.DESNIVEL_DISPENSA_TRATAMENTO.maximo:
        status, msg, rec = STATUS_CONFORME, (
            f"Soleira de {desnivel_mm:g} mm — dispensa tratamento (≤ 5 mm)."), ""
    elif desnivel_mm <= N.DESNIVEL_CHANFRO_MAX.maximo:
        status, msg, rec = STATUS_NAO_CONFORME, (
            f"Soleira de {desnivel_mm:g} mm — exige chanfro com inclinação "
            f"máxima de 1:2 (50%)."), (
            "Executar chanfro na soleira. Intervenção de baixo custo, "
            "tipicamente resolvida com argamassa ou perfil de alumínio.")
    else:
        status, msg, rec = STATUS_NAO_CONFORME, (
            f"Soleira de {desnivel_mm:g} mm — configura degrau (> 20 mm). "
            f"Barreira física e risco de tropeço."), (
            "Exige rampa, plataforma elevatória ou rebaixamento do piso. "
            "Prioridade máxima: é o item que impede o acesso.")

    return Resultado(
        codigo="DES01", descricao="Desnível de soleira na entrada",
        item_norma="6.1.3", severidade="critico", status=status,
        valor_medido=desnivel_mm, unidade="mm",
        limite="≤ 5 mm sem tratamento; 5–20 mm com chanfro; > 20 mm é degrau",
        mensagem=msg, recomendacao=rec,
    )


# ---------------------------------------------------------------------------
# Orquestrador
# ---------------------------------------------------------------------------

# Mapeia chave de entrada -> (parâmetro, tipo de verificação)
MAPA_SIMPLES = {
    "calcada_faixa_livre_m":        (N.CALCADA_FAIXA_LIVRE, "num"),
    "calcada_altura_livre_m":       (N.CALCADA_ALTURA_LIVRE, "num"),
    "calcada_inclinacao_transv_pct": (N.CALCADA_INCLINACAO_TRANSVERSAL, "num"),
    "rampa_largura_m":              (N.RAMPA_LARGURA_MINIMA, "num"),
    "porta_vao_livre_m":            (N.PORTA_VAO_LIVRE, "num"),
    "porta_altura_livre_m":         (N.PORTA_ALTURA_LIVRE, "num"),
    "macaneta_tipo":                (N.MACANETA_TIPO, "cat"),
    "macaneta_altura_m":            (N.MACANETA_ALTURA, "num"),
    "piso_tatil_alerta_largura_cm": (N.PISO_TATIL_ALERTA_LARGURA, "num"),
    "piso_tatil_direcional_largura_cm": (N.PISO_TATIL_DIRECIONAL_LARGURA, "num"),
    "contraste_lrv_pontos":         (N.CONTRASTE_LRV, "num"),
    "sia_presente":                 (N.SIA_PRESENTE, "cat"),
    "corrimao_diametro_cm":         (N.CORRIMAO_DIAMETRO, "num"),
    "corrimao_afastamento_cm":      (N.CORRIMAO_AFASTAMENTO_PAREDE, "num"),
    "corrimao_prolongamento_m":     (N.CORRIMAO_PROLONGAMENTO, "num"),
}


def auditar(medicoes: dict) -> dict:
    """Executa a auditoria completa.

    Entrada: dicionário de medições. Chaves ausentes viram 'não avaliado' —
    o sistema nunca inventa um valor.

    Saída: dicionário serializável, pronto para virar JSON (RF04) ou alimentar
    o template do laudo.
    """
    resultados: list[Resultado] = []

    # Regras compostas
    resultados.extend(verificar_rampa(
        medicoes.get("rampa_inclinacao_pct"),
        medicoes.get("rampa_desnivel_m"),
    ))
    resultados.append(verificar_desnivel_entrada(medicoes.get("soleira_desnivel_mm")))

    # Regras simples
    for chave, (parametro, tipo) in MAPA_SIMPLES.items():
        valor = medicoes.get(chave)
        if tipo == "num":
            resultados.append(verificar_numerico(parametro, valor))
        else:
            resultados.append(verificar_categoria(parametro, valor))

    return _consolidar(resultados, medicoes)


# Cobertura mínima para o laudo se atrever a dizer "CONFORME".
#
# POR QUE ISTO EXISTE: sem esta trava, uma auditoria que avaliou UM critério de
# dezessete e o encontrou conforme sai com "100% — CONFORME". Aconteceu de
# verdade na rodada 01 com fotos reais (set/2026): um laudo de piso tátil
# declarou 100% conforme com 1 de 17 critérios avaliados. O número não estava
# errado — o índice sempre foi "dos critérios avaliados" — mas a palavra
# CONFORME ao lado dele é lida como "este local está acessível", e isso é o
# falso "conforme" da regra nº5, produzido por omissão em vez de por erro.
#
# O peso, e não a contagem: avaliar cinco critérios de severidade baixa não
# cobre uma edificação; um crítico e dois altos cobrem mais. A fração é do
# peso avaliado sobre o peso de tudo que o motor sabe verificar.
#
# 40% é um piso deliberadamente baixo. Não é "auditoria completa" — é o mínimo
# para a palavra não mentir. Subir isto é decisão de produto; descer, não.
COBERTURA_MINIMA_PARA_CONFORME = 0.40


def _consolidar(resultados: list[Resultado], medicoes: dict) -> dict:
    avaliados = [r for r in resultados if r.status != STATUS_NAO_AVALIADO]
    conformes = [r for r in avaliados if r.status == STATUS_CONFORME]
    nao_conformes = [r for r in avaliados if r.status == STATUS_NAO_CONFORME]

    # Índice ponderado por severidade: um item crítico pesa mais que um leve.
    peso_total = sum(N.PESO_SEVERIDADE[r.severidade] for r in avaliados)
    peso_conforme = sum(N.PESO_SEVERIDADE[r.severidade] for r in conformes)
    # `None`, e não 0.0, quando nada foi avaliado.
    #
    # POR QUE ISTO IMPORTA: 0,0 é um número, e número grande no topo do laudo é
    # lido como nota. Uma foto que não permitiu avaliar critério nenhum saía
    # com "0%" ao lado de "SEM DADOS" — e "0%" se lê como "este lugar é
    # totalmente inacessível", quando significa "não consegui medir nada".
    # Inventar zero é inventar medição (regra nº3).
    indice = round(100 * peso_conforme / peso_total, 1) if peso_total else None

    # Cobertura: quanto do que o motor sabe verificar foi de fato verificado.
    peso_verificavel = sum(N.PESO_SEVERIDADE[r.severidade] for r in resultados)
    cobertura = round(peso_total / peso_verificavel, 3) if peso_verificavel else 0.0

    if not avaliados:
        classificacao = "SEM DADOS"
    elif any(r.severidade == "critico" for r in nao_conformes):
        classificacao = "NÃO CONFORME"
    elif nao_conformes and not conformes:
        # TUDO que deu para avaliar reprovou. Chamar isso de "parcialmente
        # conforme" é generoso a ponto de enganar: não há parte conforme
        # nenhuma. Era o que acontecia num laudo com 0% e a palavra
        # "PARCIALMENTE CONFORME" ao lado — combinação que não se sustenta.
        classificacao = "NÃO CONFORME"
    elif nao_conformes:
        classificacao = "PARCIALMENTE CONFORME"
    elif cobertura < COBERTURA_MINIMA_PARA_CONFORME:
        # Nada reprovou, mas viu-se pouco demais para absolver o local. Dizer
        # "CONFORME" aqui seria atestar o que não foi olhado.
        classificacao = "CONFORME NO QUE FOI AVALIADO"
    else:
        classificacao = "CONFORME"

    ordem = {"critico": 0, "alto": 1, "medio": 2, "baixo": 3}
    plano_acao = [
        {"prioridade": i + 1, "codigo": r.codigo, "acao": r.recomendacao,
         "motivo": r.mensagem, "severidade": r.severidade, "item_norma": r.item_norma}
        for i, r in enumerate(sorted(nao_conformes, key=lambda r: ordem[r.severidade]))
    ]

    return {
        "local": medicoes.get("local", "Local não informado"),
        "data": medicoes.get("data"),
        "auditor": medicoes.get("auditor"),
        # Quem coletou (`auditor`) e quem responde tecnicamente pelo laudo são
        # papéis distintos — ver `app/responsavel.py`.
        "responsavel_tecnico": responsavel.normalizar(medicoes),
        "norma": N.VERSAO_NORMA,
        "norma_verificada_oficialmente": N.VERIFICADO_CONTRA_NORMA_OFICIAL,
        "indice_conformidade": indice,
        "classificacao": classificacao,
        "criterios_avaliados": len(avaliados),
        "criterios_conformes": len(conformes),
        "criterios_nao_conformes": len(nao_conformes),
        "criterios_nao_avaliados": len(resultados) - len(avaliados),
        # Cobertura vai junto do índice para o laudo poder dizer as duas coisas
        # na mesma frase: quanto passou, e de quanto.
        "cobertura": cobertura,
        "cobertura_minima_para_conforme": COBERTURA_MINIMA_PARA_CONFORME,
        "resultados": [r.to_dict() for r in resultados],
        "plano_acao": plano_acao,
    }
