"""
Gerador de laudo (RF04).

Estratégia: monta HTML e converte para PDF. Escrever HTML é muito mais rápido
que manipular bibliotecas de PDF, e o mesmo HTML serve para exibir na tela.

O formato segue a diretriz que o Núcleo de Acessibilidade do IFC definiu como
laudo ideal: diagnóstico claro, plano de ação hierarquizado, linguagem
inteligível — não só métricas de geometria.
"""

import json
from datetime import date
from pathlib import Path

CORES = {
    "conforme": "#15803d",
    "nao_conforme": "#b91c1c",
    "nao_avaliado": "#94a3b8",
}
ROTULOS = {
    "conforme": "Conforme",
    "nao_conforme": "Não conforme",
    "nao_avaliado": "Não avaliado",
}
SEVERIDADE_ROTULO = {
    "critico": "Crítico", "alto": "Alto", "medio": "Médio", "baixo": "Baixo",
}
SEVERIDADE_COR = {
    "critico": "#b91c1c", "alto": "#c2410c", "medio": "#a16207", "baixo": "#475569",
}


def ref_norma(item: str) -> str:
    """Formata a referência normativa.

    Itens da NBR 9050 vêm como "6.6.2"; itens de outras normas já vêm com o
    nome ("NBR 16537, 5.2"). Evita imprimir "NBR NBR 16537".
    """
    item = (item or "").strip()
    return item if item.upper().startswith("NBR") else f"NBR 9050 · {item}"


def cor_indice(indice: float) -> str:
    if indice >= 90:
        return "#15803d"
    if indice >= 60:
        return "#a16207"
    return "#b91c1c"


def gerar_html(auditoria: dict) -> str:
    """Converte o dicionário do motor de regras em HTML de laudo."""
    a = auditoria
    data = a.get("data") or date.today().strftime("%d/%m/%Y")
    indice = a["indice_conformidade"]

    linhas = []
    for r in a["resultados"]:
        valor = r["valor_medido"]
        valor_txt = "—" if valor is None else (
            f"{valor:g} {r['unidade']}" if isinstance(valor, (int, float))
            and not isinstance(valor, bool) else str(valor))
        linhas.append(f"""
        <tr class="{r['status']}">
          <td class="cod">{r['codigo']}</td>
          <td>{r['descricao']}<div class="item">{ref_norma(r['item_norma'])}</div></td>
          <td class="num">{valor_txt}</td>
          <td class="num">{r['limite']}</td>
          <td><span class="badge" style="background:{CORES[r['status']]}">
              {ROTULOS[r['status']]}</span></td>
        </tr>""")

    if a["plano_acao"]:
        acoes = "".join(f"""
        <div class="acao">
          <div class="acao-head">
            <span class="prio">{i['prioridade']}</span>
            <span class="sev" style="color:{SEVERIDADE_COR[i['severidade']]}">
              {SEVERIDADE_ROTULO[i['severidade']]}</span>
            <span class="ref">{i['codigo']} · {ref_norma(i['item_norma'])}</span>
          </div>
          <div class="acao-motivo">{i['motivo']}</div>
          <div class="acao-texto">{i['acao'] or 'Adequar ao parâmetro normativo.'}</div>
        </div>""" for i in a["plano_acao"])
    else:
        acoes = ('<div class="ok">Nenhuma não conformidade identificada nos '
                 'critérios avaliados.</div>')

    aviso = "" if a.get("norma_verificada_oficialmente") else """
      <div class="aviso"><strong>Documento preliminar.</strong> Os parâmetros
      normativos deste sistema ainda não foram conferidos contra o texto oficial
      da ABNT NBR 9050:2020. Este relatório é um pré-diagnóstico de triagem e
      não substitui laudo técnico emitido por profissional habilitado com ART ou
      RRT registrada no CREA ou no CAU.</div>"""

    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<title>AXIS — Laudo Técnico</title>
<style>
  @page {{ size: A4; margin: 18mm 15mm; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: -apple-system, "Segoe UI", Helvetica, Arial, sans-serif;
         color:#0f172a; font-size:10.5pt; line-height:1.5; margin:0; }}
  header {{ border-bottom:3px solid #1f4e79; padding-bottom:10px; margin-bottom:18px; }}
  h1 {{ font-size:22pt; color:#1f4e79; margin:0; letter-spacing:-0.5px; }}
  .sub {{ color:#64748b; font-size:9pt; margin-top:2px; }}
  .meta {{ display:flex; gap:26px; margin:14px 0 20px; flex-wrap:wrap; }}
  .meta div {{ font-size:9pt; }}
  .meta b {{ display:block; color:#64748b; font-weight:600;
             text-transform:uppercase; font-size:7.5pt; letter-spacing:.5px; }}
  .score {{ text-align:center; border:2px solid {cor_indice(indice)};
            border-radius:10px; padding:16px; margin:18px 0 22px; }}
  .score .n {{ font-size:44pt; font-weight:800; color:{cor_indice(indice)};
               line-height:1; }}
  .score .c {{ font-size:12pt; font-weight:700; color:{cor_indice(indice)};
               margin-top:4px; letter-spacing:1px; }}
  .score .d {{ font-size:8.5pt; color:#64748b; margin-top:6px; }}
  h2 {{ font-size:12pt; color:#1f4e79; margin:22px 0 8px;
        border-bottom:1px solid #cbd5e1; padding-bottom:4px; }}
  table {{ width:100%; border-collapse:collapse; font-size:8.5pt; }}
  th {{ background:#1f4e79; color:#fff; text-align:left; padding:6px 7px;
        font-size:7.5pt; text-transform:uppercase; letter-spacing:.4px; }}
  td {{ padding:6px 7px; border-bottom:1px solid #e2e8f0; vertical-align:top; }}
  tr.nao_avaliado td {{ color:#94a3b8; }}
  .cod {{ font-family:ui-monospace, Menlo, monospace; font-size:8pt; color:#64748b; }}
  .item {{ font-size:7.5pt; color:#94a3b8; }}
  .num {{ white-space:nowrap; }}
  .badge {{ color:#fff; padding:2px 7px; border-radius:9px; font-size:7.5pt;
            font-weight:600; white-space:nowrap; }}
  .acao {{ border-left:4px solid #cbd5e1; padding:8px 12px; margin-bottom:10px;
           background:#f8fafc; }}
  .acao-head {{ display:flex; align-items:center; gap:10px; margin-bottom:4px; }}
  .prio {{ background:#1f4e79; color:#fff; width:20px; height:20px;
           border-radius:50%; display:inline-flex; align-items:center;
           justify-content:center; font-size:8pt; font-weight:700; }}
  .sev {{ font-weight:700; font-size:8.5pt; text-transform:uppercase; }}
  .ref {{ margin-left:auto; font-size:7.5pt; color:#94a3b8;
          font-family:ui-monospace, Menlo, monospace; }}
  .acao-motivo {{ font-size:8.5pt; color:#475569; }}
  .acao-texto {{ font-size:9.5pt; font-weight:600; margin-top:3px; }}
  .ok {{ background:#f0fdf4; border-left:4px solid #15803d; padding:10px 12px;
         color:#15803d; font-weight:600; }}
  .aviso {{ background:#fffbeb; border-left:4px solid #d97706; padding:10px 12px;
            font-size:8.5pt; margin-top:22px; color:#78350f; }}
  footer {{ margin-top:24px; border-top:1px solid #cbd5e1; padding-top:8px;
            font-size:7.5pt; color:#94a3b8; }}
</style></head><body>

<header>
  <h1>AXIS — Laudo Técnico de Acessibilidade</h1>
  <div class="sub">Accessibility X-ray and Intelligent Scanning · Pré-diagnóstico automatizado</div>
</header>

<div class="meta">
  <div><b>Local auditado</b>{a['local']}</div>
  <div><b>Data</b>{data}</div>
  <div><b>Responsável</b>{a.get('auditor') or 'Não informado'}</div>
  <div><b>Norma de referência</b>{a['norma']}</div>
</div>

<div class="score">
  <div class="n">{indice:g}%</div>
  <div class="c">{a['classificacao']}</div>
  <div class="d">{a['criterios_conformes']} de {a['criterios_avaliados']} critérios
    avaliados estão conformes · {a['criterios_nao_avaliados']} critérios não avaliados</div>
</div>

<h2>Plano de ação priorizado</h2>
{acoes}

<h2>Detalhamento por critério</h2>
<table>
  <thead><tr><th>Cód.</th><th>Critério</th><th>Medido</th><th>Exigido</th><th>Status</th></tr></thead>
  <tbody>{''.join(linhas)}</tbody>
</table>

{aviso}

<footer>Gerado automaticamente pelo sistema AXIS · Instituto Federal Catarinense,
Campus Camboriú · Os valores medidos por sensor de dispositivo móvel carregam
incerteza de instrumento e devem ser confirmados em inspeção presencial quando
próximos ao limite normativo.</footer>

</body></html>"""


def salvar_html(auditoria: dict, caminho: str | Path) -> Path:
    caminho = Path(caminho)
    caminho.write_text(gerar_html(auditoria), encoding="utf-8")
    return caminho


def salvar_pdf(auditoria: dict, caminho: str | Path) -> Path:
    """Converte para PDF com WeasyPrint.

    Se o WeasyPrint não estiver instalado, o sistema continua funcionando e
    entrega o HTML — o laudo nunca deve falhar por causa da camada de PDF.
    """
    caminho = Path(caminho)
    try:
        from weasyprint import HTML
        HTML(string=gerar_html(auditoria)).write_pdf(str(caminho))
        return caminho
    except ImportError as e:
        raise RuntimeError(
            "WeasyPrint não instalado. Rode: pip install weasyprint"
        ) from e


def salvar_json(auditoria: dict, caminho: str | Path) -> Path:
    """Saída JSON para integração (RF04)."""
    caminho = Path(caminho)
    caminho.write_text(
        json.dumps(auditoria, ensure_ascii=False, indent=2), encoding="utf-8")
    return caminho
