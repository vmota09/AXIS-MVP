#!/usr/bin/env python3
"""
Bancada de calibração: quanto o AXIS erra contra instrumento.

Fica fora de `app/` de propósito — nada aqui roda em produção.

O CICLO COMPLETO
----------------
1. `GET /api/exportar/tudo` devolve um zip com `calibracao.csv`, uma linha por
   medida numérica, com quatro colunas vazias no fim.
2. Em campo, o auditor mede o MESMO ponto com trena/inclinômetro e preenche
   `valor_referencia` e `instrumento`.
3. Esta ferramenta lê o arquivo preenchido e diz o tamanho do erro.

O passo 3 não existia. O CSV saía, era preenchido, e não havia o que fizesse a
conta — a pergunta "qual a margem do AXIS contra instrumento profissional"
ficava sem resposta, e ela é pré-requisito para uso comercial.

O NÚMERO QUE IMPORTA NÃO É O ERRO MÉDIO
---------------------------------------
Erro médio bonito esconde o que mata este produto. O que decide é quantas
vezes o erro **inverteu o veredito** — o AXIS disse conforme e o instrumento
diz que não. É o falso "conforme" da regra nº5, medido em vez de temido.
Por isso o relatório separa inversão perigosa (conforme → não conforme) de
inversão cautelosa (não conforme → conforme), que só custa uma revisita.

USO
---
    python3 ferramentas/aferir_calibracao.py calibracao.csv
"""

import csv
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import nbr9050  # noqa: E402


def _numero(texto):
    """Aceita "8,33" e "8.33" — planilha em português usa vírgula."""
    if texto is None:
        return None
    texto = str(texto).strip().replace(",", ".")
    if not texto:
        return None
    try:
        return float(texto)
    except ValueError:
        return None


def _separador(cabecalho: str) -> str:
    """`;` ou `,`.

    `app/exportar.py` grava com `;` e BOM de propósito, para o Excel em
    português não tratar "8,33" como texto. Mas a planilha volta de campo
    depois de passar por Excel, Google Sheets ou LibreOffice, e cada um salva
    do seu jeito. Ler só um separador faria a ferramenta falhar justamente no
    arquivo que o próprio sistema produziu.
    """
    return ";" if cabecalho.count(";") >= cabecalho.count(",") else ","


def ler(caminho: str | Path) -> list[dict]:
    """Linhas com referência preenchida. As outras saem da conta.

    Regra nº3 aplicada à própria medição: linha sem valor de instrumento é
    linha não medida. Contá-la como acerto produziria uma acurácia bonita e
    falsa — exatamente o que esta ferramenta existe para evitar.
    """
    with open(caminho, encoding="utf-8-sig", newline="") as f:
        primeira = f.readline()
        f.seek(0)
        linhas = list(csv.DictReader(f, delimiter=_separador(primeira)))

    pares = []
    for linha in linhas:
        axis = _numero(linha.get("valor_axis"))
        referencia = _numero(linha.get("valor_referencia"))
        if axis is None or referencia is None:
            continue
        pares.append({
            "codigo": (linha.get("codigo") or "").strip(),
            "criterio": (linha.get("criterio") or "").strip(),
            "unidade": (linha.get("unidade") or "").strip(),
            "axis": axis,
            "referencia": referencia,
            "erro": axis - referencia,
            "instrumento": (linha.get("instrumento") or "").strip(),
        })
    return pares


def _veredito(codigo: str, valor: float) -> str | None:
    """Conforme ou não conforme, consultando a norma — nunca recalculando.

    Regra nº1: o limite mora em `nbr9050.py`. Aqui ele é lido, e só.
    """
    parametro = next(
        (p for p in nbr9050.TODOS_PARAMETROS.values() if p.codigo == codigo), None)
    if parametro is None:
        return None
    if parametro.minimo is not None and valor < parametro.minimo:
        return "nao_conforme"
    if parametro.maximo is not None and valor > parametro.maximo:
        return "nao_conforme"
    if parametro.minimo is None and parametro.maximo is None:
        return None
    return "conforme"


def analisar(pares: list[dict]) -> dict:
    """Estatística por critério, mais as inversões de veredito."""
    por_codigo = {}
    for par in pares:
        por_codigo.setdefault(par["codigo"], []).append(par)

    criterios = []
    for codigo, itens in sorted(por_codigo.items()):
        erros = [i["erro"] for i in itens]
        absolutos = [abs(e) for e in erros]
        criterios.append({
            "codigo": codigo,
            "criterio": itens[0]["criterio"],
            "unidade": itens[0]["unidade"],
            "n": len(itens),
            "erro_medio": round(statistics.fmean(erros), 3),
            "erro_absoluto_medio": round(statistics.fmean(absolutos), 3),
            "pior_caso": round(max(absolutos), 3),
            # Viés: erro médio longe de zero significa erro sistemático, que é
            # corrigível. Erro médio zero com desvio alto é ruído, que não é.
            "desvio": round(statistics.stdev(erros), 3) if len(erros) > 1 else 0.0,
        })

    perigosas, cautelosas = [], []
    for par in pares:
        v_axis = _veredito(par["codigo"], par["axis"])
        v_ref = _veredito(par["codigo"], par["referencia"])
        if v_axis is None or v_ref is None or v_axis == v_ref:
            continue
        destino = perigosas if v_axis == "conforme" else cautelosas
        destino.append(par)

    return {
        "total": len(pares),
        "criterios": criterios,
        "inversoes_perigosas": perigosas,
        "inversoes_cautelosas": cautelosas,
    }


def relatar(analise: dict) -> str:
    if not analise["total"]:
        return ("Nenhuma linha com `valor_referencia` preenchido.\n"
                "Meça em campo com trena/inclinômetro e preencha a coluna "
                "antes de rodar de novo.")

    linhas = [f"{analise['total']} medidas com referência preenchida", ""]
    linhas.append(f"{'CÓD':6} {'N':>3} {'ERRO MÉD':>10} {'|ERRO| MÉD':>11} "
                  f"{'PIOR':>8} {'DESVIO':>8}  UNID")
    linhas.append("-" * 62)
    for c in analise["criterios"]:
        linhas.append(f"{c['codigo']:6} {c['n']:>3} {c['erro_medio']:>+10.3f} "
                      f"{c['erro_absoluto_medio']:>11.3f} {c['pior_caso']:>8.3f} "
                      f"{c['desvio']:>8.3f}  {c['unidade']}")

    perigosas = analise["inversoes_perigosas"]
    linhas += ["", "INVERSÕES DE VEREDITO — o número que decide se isto pode ser vendido"]
    if perigosas:
        linhas.append(f"  {len(perigosas)} FALSO \"CONFORME\": o AXIS aprovou o que "
                      "o instrumento reprova.")
        for p in perigosas:
            linhas.append(f"     {p['codigo']}  AXIS {p['axis']:g} vs "
                          f"instrumento {p['referencia']:g} {p['unidade']}")
        linhas.append("  Enquanto houver qualquer linha aqui, o laudo não pode "
                      "ser apresentado como medição.")
    else:
        linhas.append("  Nenhum falso \"conforme\" nesta amostra.")

    cautelosas = analise["inversoes_cautelosas"]
    if cautelosas:
        linhas.append(f"  {len(cautelosas)} falso \"não conforme\" (erra para o "
                      "lado seguro — custa revisita, não risco).")
    return "\n".join(linhas)


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__.strip())
        return 1
    caminho = Path(sys.argv[1])
    if not caminho.exists():
        print(f"arquivo não encontrado: {caminho}")
        return 1
    print(relatar(analisar(ler(caminho))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
