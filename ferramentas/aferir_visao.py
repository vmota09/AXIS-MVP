#!/usr/bin/env python3
"""
Aferição da camada de visão — mede a acurácia do VLM contra gabarito humano.

PARA QUE SERVE
--------------
Entregável da semana 3 do README: "anotar quantas vezes acertou por elemento.
Esse número é a linha de base do seu modelo futuro". Sem essa medida não há
como saber se trocar o Gemini pelo RF-DETR treinado melhorou ou piorou nada,
nem como responder a banca e edital quando perguntarem a acurácia do sistema.

Esta é uma ferramenta de bancada, não parte do serviço. Fica fora de `app/`
de propósito: nada aqui roda em produção.

COMO USAR
---------
    # 1. gera a planilha em branco para você preencher olhando as fotos
    python3 ferramentas/aferir_visao.py gabarito fotos/ -o gabarito.csv

    # 2. preencha gabarito.csv à mão: 1 para sim, 0 para não, vazio para
    #    "não dá para dizer por esta foto" (essa célula sai da conta)

    # 3. roda o VLM e compara
    python3 ferramentas/aferir_visao.py rodar fotos/ --gabarito gabarito.csv

O PONTO MAIS IMPORTANTE DO RELATÓRIO
------------------------------------
A taxa de acerto sozinha engana. O relatório separa FALSO POSITIVO de FALSO
NEGATIVO porque, pela regra nº5 do CLAUDE.md, os dois erros não têm o mesmo
peso: dizer que existe rampa onde não existe é atestar acessibilidade que não
há. Um detector com 90% de acerto e falso positivo alto é pior, para este
produto, que um de 80% que erra para o lado cauteloso.
"""

import argparse
import csv
import os
import sys
import time
from pathlib import Path

# Permite rodar como script solto, sem instalar o pacote.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import anonimizar, config, vision  # noqa: E402

EXTENSOES = {".jpg", ".jpeg", ".png", ".webp"}

# Campos booleanos avaliados. `macaneta_tipo` fica de fora da conta de
# booleano porque é categórico — é relatado à parte.
BOOLEANOS = [
    "tem_rampa",
    "tem_degrau_entrada",
    "tem_corrimao",
    "tem_piso_tatil_alerta",
    "tem_piso_tatil_direcional",
    "tem_sia",
    "obstaculos_na_calcada",
]
CATEGORICOS = ["macaneta_tipo"]
COLUNAS = ["arquivo"] + BOOLEANOS + CATEGORICOS


def fotos_de(pasta: Path) -> list[Path]:
    return sorted(p for p in pasta.rglob("*") if p.suffix.lower() in EXTENSOES)


# ---------------------------------------------------------------------------
# comando: gabarito
# ---------------------------------------------------------------------------

def comando_gabarito(args) -> int:
    fotos = fotos_de(args.pasta)
    if not fotos:
        print(f"Nenhuma foto em {args.pasta}", file=sys.stderr)
        return 1
    with open(args.saida, "w", newline="", encoding="utf-8-sig") as f:
        # utf-8-sig porque o Excel em português abre utf-8 puro com acento
        # quebrado — mesmo motivo documentado em `app/exportar.py`.
        w = csv.writer(f, delimiter=";")
        w.writerow(COLUNAS)
        for foto in fotos:
            w.writerow([foto.name] + [""] * (len(COLUNAS) - 1))
    print(f"{args.saida} criado com {len(fotos)} linhas.")
    print("Preencha: 1 = sim, 0 = não, vazio = não dá para dizer pela foto.")
    return 0


# ---------------------------------------------------------------------------
# comando: rodar
# ---------------------------------------------------------------------------

def ler_gabarito(caminho: Path) -> dict[str, dict]:
    with open(caminho, newline="", encoding="utf-8-sig") as f:
        return {l["arquivo"].strip(): l for l in csv.DictReader(f, delimiter=";")}


def _bool_do_gabarito(valor: str | None):
    """Célula do gabarito para booleano. Vazio ou lixo vira None (não conta).

    Não inventar valor é a regra nº3 do CLAUDE.md, e ela vale também para a
    ferramenta de medição: um gabarito preenchido pela metade que "chuta" o
    resto produz uma acurácia bonita e falsa.
    """
    if valor is None:
        return None
    v = valor.strip().lower()
    if v in ("1", "sim", "s", "true", "verdadeiro"):
        return True
    if v in ("0", "nao", "não", "n", "false", "falso"):
        return False
    return None


def comando_rodar(args) -> int:
    if not config.chave_gemini():
        print("GEMINI_API_KEY não configurada.\n"
              "  cp .env.exemplo .env   e cole a chave de "
              "https://aistudio.google.com/apikey", file=sys.stderr)
        return 1

    fotos = fotos_de(args.pasta)
    if not fotos:
        print(f"Nenhuma foto em {args.pasta}", file=sys.stderr)
        return 1

    gabarito = ler_gabarito(args.gabarito) if args.gabarito else {}
    linhas, falhas, motivos = [], 0, []

    for i, foto in enumerate(fotos, 1):
        print(f"[{i}/{len(fotos)}] {foto.name}", flush=True)

        # Anonimiza antes de enviar, igual ao caminho de produção descrito no
        # CLAUDE.md: é a versão borrada que sobe para o Gemini. Uma bancada
        # que mandasse o original mediria um sistema diferente do que roda.
        seguro, _ = anonimizar.anonimizar(foto.read_bytes(), foto.name)
        temporario = foto.parent / f".aferir_{foto.name}"
        temporario.write_bytes(seguro)
        try:
            resultado = vision.detectar([temporario])
        finally:
            temporario.unlink(missing_ok=True)

        if "erro" in resultado:
            print(f"    erro: {resultado['erro']}", file=sys.stderr)
            falhas += 1
            motivos.append(resultado["erro"])
            continue

        linhas.append({"arquivo": foto.name, **resultado})
        time.sleep(args.intervalo)   # free tier tem limite por minuto

    if not linhas:
        print("\nNenhuma foto analisada com sucesso.", file=sys.stderr)
        # 503/429 em todas as fotos é sobrecarga do lado do modelo, não erro de
        # configuração. Dizer isso evita a caçada errada — foi o que aconteceu
        # na primeira tentativa de rodar a bancada.
        if any("503" in m or "429" in m or "UNAVAILABLE" in m for m in motivos):
            print("\nO modelo respondeu 'sobrecarregado' em todas as tentativas.\n"
                  "Isso é temporário e do lado do Google — a chave e o modelo\n"
                  "estão certos, senão o erro seria 401 ou 404.\n\n"
                  "Espere alguns minutos e rode de novo. Se persistir por horas,\n"
                  "tente em outro horário: o free tier é o primeiro a ser\n"
                  "cortado quando a demanda sobe.", file=sys.stderr)
        return 1

    _salvar_previsoes(args.saida, linhas)
    print(f"\n{args.saida} gravado — {len(linhas)} fotos, {falhas} falhas.")
    if falhas:
        # Rodada parcial ainda mede alguma coisa, mas a taxa sai sobre menos
        # fotos do que você acha. Dizer em voz alta evita comparar duas
        # rodadas com denominadores diferentes sem perceber.
        print(f"ATENÇÃO: {falhas} foto(s) não foram analisadas. As taxas "
              f"abaixo são sobre as {len(linhas)} que passaram, não sobre o "
              f"conjunto inteiro.", file=sys.stderr)

    if gabarito:
        _relatorio(linhas, gabarito)
    else:
        print("\nSem --gabarito: só as previsões foram gravadas, "
              "sem medida de acurácia.")
    return 0


def _salvar_previsoes(saida: Path, linhas: list[dict]) -> None:
    campos = COLUNAS + ["confianca", "observacao"]
    with open(saida, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=campos, delimiter=";",
                           extrasaction="ignore")
        w.writeheader()
        for linha in linhas:
            w.writerow(linha)


def _relatorio(linhas: list[dict], gabarito: dict[str, dict]) -> None:
    print("\n" + "=" * 72)
    print("ACURÁCIA POR ELEMENTO".center(72))
    print("=" * 72)
    print(f"{'elemento':<28}{'avaliado':>9}{'acerto':>8}"
          f"{'falso+':>8}{'falso-':>8}{'taxa':>9}")
    print("-" * 72)

    totais = {"avaliado": 0, "acerto": 0, "fp": 0, "fn": 0}

    for campo in BOOLEANOS:
        avaliado = acerto = fp = fn = 0
        for linha in linhas:
            esperado = _bool_do_gabarito(
                (gabarito.get(linha["arquivo"]) or {}).get(campo))
            if esperado is None:
                continue
            previsto = bool(linha.get(campo))
            avaliado += 1
            if previsto == esperado:
                acerto += 1
            elif previsto:
                fp += 1        # disse que existe e não existe
            else:
                fn += 1        # existe e não viu

        taxa = f"{acerto / avaliado:.0%}" if avaliado else "—"
        print(f"{campo:<28}{avaliado:>9}{acerto:>8}{fp:>8}{fn:>8}{taxa:>9}")
        for chave, valor in (("avaliado", avaliado), ("acerto", acerto),
                             ("fp", fp), ("fn", fn)):
            totais[chave] += valor

    print("-" * 72)
    geral = f"{totais['acerto'] / totais['avaliado']:.0%}" if totais["avaliado"] else "—"
    print(f"{'TOTAL':<28}{totais['avaliado']:>9}{totais['acerto']:>8}"
          f"{totais['fp']:>8}{totais['fn']:>8}{geral:>9}")

    for campo in CATEGORICOS:
        avaliado = acerto = 0
        for linha in linhas:
            esperado = ((gabarito.get(linha["arquivo"]) or {})
                        .get(campo, "") or "").strip().lower()
            if not esperado:
                continue
            avaliado += 1
            acerto += (str(linha.get(campo, "")).strip().lower() == esperado)
        taxa = f"{acerto / avaliado:.0%}" if avaliado else "—"
        print(f"\n{campo}: {acerto}/{avaliado} ({taxa})")

    print("\nFALSO POSITIVO é o erro grave: o sistema afirma que o elemento de")
    print("acessibilidade existe quando não existe. Ver regra nº5 do CLAUDE.md.")

    confiancas = [l.get("confianca") for l in linhas if l.get("confianca")]
    if confiancas:
        print("\nConfiança declarada pelo modelo: " + ", ".join(
            f"{n}={confiancas.count(n)}" for n in ("alta", "media", "baixa")
            if confiancas.count(n)))


# ---------------------------------------------------------------------------
# comando: modelos
# ---------------------------------------------------------------------------

def comando_modelos(args) -> int:
    """Lista os modelos que ESTA chave alcança, e quais servem ao AXIS.

    Existe porque "modelo sobrecarregado" e "modelo que não existe mais" dão
    erros diferentes mas a mesma sensação de que nada funciona. Com a lista na
    mão dá para trocar `AXIS_VLM_MODELO` no `.env` sem chutar nome.
    """
    import json as _json
    import urllib.error
    import urllib.request

    chave = config.chave_gemini()
    if not chave:
        print("GEMINI_API_KEY não configurada.", file=sys.stderr)
        return 1

    # Chave no cabeçalho, nunca na URL: URL vai para log de servidor e
    # histórico de shell.
    req = urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/models",
        headers={"x-goog-api-key": chave})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            dados = _json.loads(resp.read())
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code}: {e.read().decode()[:300]}", file=sys.stderr)
        return 1
    except Exception as e:  # noqa: BLE001
        print(f"{type(e).__name__}: {e}", file=sys.stderr)
        return 1

    uteis = []
    for m in dados.get("models", []):
        if "generateContent" not in (m.get("supportedGenerationMethods") or []):
            continue
        nome = m.get("name", "").removeprefix("models/")
        uteis.append((nome, m.get("displayName", "")))

    if not uteis:
        print("A chave funciona, mas nenhum modelo aceita generateContent.")
        return 1

    atual = os.getenv("AXIS_VLM_MODELO", vision.MODELO)
    print(f"Modelos que esta chave alcança ({len(uteis)}):\n")
    for nome, rotulo in sorted(uteis):
        marca = "  <- em uso" if nome == atual else ""
        print(f"  {nome:<45} {rotulo}{marca}")

    print("\nPara trocar, edite o .env:\n    AXIS_VLM_MODELO=nome-do-modelo")
    print("\nATENÇÃO: o modelo precisa respeitar `responseSchema` — é o que "
          "impede\no modelo de inventar número (regra nº4 do CLAUDE.md). "
          "Depois de trocar,\nrode a bancada e confira que as respostas "
          "continuam vindo no esquema.")
    if atual not in dict(uteis):
        print(f"\nO modelo configurado ({atual}) NÃO está nesta lista — é "
              f"provavelmente\npor isso que as chamadas falham.")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(
        description="Mede a acurácia da camada de visão contra gabarito humano.")
    sub = p.add_subparsers(dest="comando", required=True)

    g = sub.add_parser("gabarito", help="cria a planilha em branco")
    g.add_argument("pasta", type=Path)
    g.add_argument("-o", "--saida", type=Path, default=Path("gabarito.csv"))
    g.set_defaults(func=comando_gabarito)

    r = sub.add_parser("rodar", help="roda o VLM e compara com o gabarito")
    r.add_argument("pasta", type=Path)
    r.add_argument("--gabarito", type=Path)
    r.add_argument("-o", "--saida", type=Path, default=Path("aferacao.csv"))
    r.add_argument("--intervalo", type=float, default=1.0,
                   help="segundos entre chamadas (free tier tem limite/minuto)")
    r.set_defaults(func=comando_rodar)

    m = sub.add_parser("modelos", help="lista os modelos que a sua chave alcança")
    m.set_defaults(func=comando_modelos)

    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    config.carregar_env()
    raise SystemExit(main())
