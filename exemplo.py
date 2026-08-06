"""
Demonstração do motor de regras — rode `python exemplo.py`.

Gera três laudos a partir de casos reais e fictícios, sem precisar de servidor,
sem chave de API, sem internet. Serve para você ver o produto funcionando em
30 segundos e para demonstrar em apresentação.
"""

from pathlib import Path

from app import rules, report

SAIDA = Path("dados/laudos")
SAIDA.mkdir(parents=True, exist_ok=True)


# Caso 1 — baseado no diagnóstico de campo relatado na visita à APAE de
# Balneário Camboriú: rampa de entrada sem angulação correta.
APAE = {
    "local": "APAE Balneário Camboriú — entrada principal",
    "auditor": "Equipe AXIS",
    "data": "17/04/2026",
    "rampa_inclinacao_pct": 14.2,
    "rampa_largura_m": 1.10,
    "rampa_desnivel_m": 0.62,
    "soleira_desnivel_mm": 22.0,
    "porta_vao_livre_m": 0.82,
    "macaneta_tipo": "bola",
    "macaneta_altura_m": 1.05,
    "calcada_faixa_livre_m": 1.35,
    "contraste_lrv_pontos": 11.0,
    "sia_presente": True,
    "piso_tatil_alerta_largura_cm": 18.0,
}

# Caso 2 — estabelecimento comercial típico: parece acessível, falha nos
# detalhes. É exatamente o cenário que 90,7% dos respondentes da pesquisa
# do projeto relataram encontrar.
COMERCIO = {
    "local": "Estabelecimento comercial — Av. Brasil",
    "auditor": "Equipe AXIS",
    "rampa_inclinacao_pct": 8.10,
    "rampa_largura_m": 1.25,
    "rampa_desnivel_m": 0.95,
    "soleira_desnivel_mm": 12.0,
    "porta_vao_livre_m": 0.78,
    "macaneta_tipo": "alavanca",
    "macaneta_altura_m": 1.02,
    "calcada_faixa_livre_m": 1.05,
    "contraste_lrv_pontos": 34.0,
    "sia_presente": False,
}

# Caso 3 — referência de conformidade, para comparação visual.
CONFORME = {
    "local": "Edificação de referência — projeto conforme",
    "auditor": "Equipe AXIS",
    "rampa_inclinacao_pct": 6.80,
    "rampa_largura_m": 1.50,
    "rampa_desnivel_m": 0.90,
    "soleira_desnivel_mm": 4.0,
    "porta_vao_livre_m": 0.90,
    "macaneta_tipo": "alavanca",
    "macaneta_altura_m": 1.00,
    "calcada_faixa_livre_m": 1.80,
    "calcada_altura_livre_m": 2.40,
    "contraste_lrv_pontos": 48.0,
    "sia_presente": True,
    "piso_tatil_alerta_largura_cm": 30.0,
    "corrimao_diametro_cm": 4.0,
    "corrimao_prolongamento_m": 0.30,
}


def main():
    casos = [("apae", APAE), ("comercio", COMERCIO), ("conforme", CONFORME)]

    print("\n" + "=" * 68)
    print("AXIS — motor de regras NBR 9050")
    print("=" * 68)

    for nome, medicoes in casos:
        r = rules.auditar(medicoes)

        print(f"\n▸ {r['local']}")
        print(f"  Índice de conformidade: {r['indice_conformidade']:g}%"
              f"   [{r['classificacao']}]")
        print(f"  {r['criterios_conformes']}/{r['criterios_avaliados']} critérios "
              f"conformes · {r['criterios_nao_avaliados']} não avaliados")

        if r["plano_acao"]:
            print("  Plano de ação:")
            for item in r["plano_acao"][:4]:
                print(f"    {item['prioridade']}. [{item['severidade'].upper():7}] "
                      f"{item['motivo']}")
            if len(r["plano_acao"]) > 4:
                print(f"    … mais {len(r['plano_acao']) - 4} item(ns) no laudo completo")

        html = report.salvar_html(r, SAIDA / f"exemplo_{nome}.html")
        report.salvar_json(r, SAIDA / f"exemplo_{nome}.json")
        print(f"  → {html}")

    print("\n" + "=" * 68)
    print("Abra os arquivos .html no navegador para ver o laudo completo.")
    print("=" * 68 + "\n")


if __name__ == "__main__":
    main()
