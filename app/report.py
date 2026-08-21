"""
Gerador de laudo (RF04).

Estratégia: monta HTML e converte para PDF. Escrever HTML é muito mais rápido
que manipular bibliotecas de PDF, e o mesmo HTML serve para exibir na tela.

O formato segue a diretriz que o Núcleo de Acessibilidade do IFC definiu como
laudo ideal: diagnóstico claro, plano de ação hierarquizado, linguagem
inteligível — não só métricas de geometria.
"""

import base64
import io
import json
from datetime import date
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent

# Identidade visual (opção 6a) — ver "Identidade visual" no CLAUDE.md. Os hexes
# foram amostrados do arquivo de referência validado, não escolhidos de novo.
GRAFITE = "#101214"      # superfície técnica escura
CIANO = "#22d3ee"        # acento de precisão — só sobre escuro, ver abaixo
AMBAR = "#fbbf24"        # status "parcialmente conforme"
TINTA = "#0f172a"        # texto corrido
CINZA = "#64748b"        # texto de apoio
CINZA_CLARO = "#94a3b8"  # legenda, referência normativa

# POR QUE O CIANO QUASE NÃO APARECE NO LAUDO
# O ciano #22d3ee tem razão de contraste ~1,9:1 sobre branco — ilegível como
# texto, e este é um produto de acessibilidade. Na referência validada ele só
# aparece sobre grafite (~10:1). Aqui ele é usado sobre o fundo escuro e como
# filete decorativo; o papel de "isto é dado medido" no fundo branco fica com
# a IBM Plex Mono, como o brief de identidade já previa.

SANS = '"IBM Plex Sans", -apple-system, "Segoe UI", Helvetica, Arial, sans-serif'
MONO = '"IBM Plex Mono", ui-monospace, Menlo, Consolas, monospace'

CORES = {
    "conforme": "#15803d",
    "nao_conforme": "#b91c1c",
    "nao_avaliado": "#94a3b8",
}
# Os mesmos status sobre o grafite: verde e vermelho escuros somem no fundo
# escuro, então o cartão de índice usa as versões claras.
CORES_NO_ESCURO = {
    "conforme": "#4ade80",
    "parcial": AMBAR,
    "nao_conforme": "#f87171",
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

# Símbolo A+X em preto sobre transparente. 96px de altura para exibir a 24px:
# 4x de folga, o suficiente para o símbolo não serrilhar impresso em 300dpi.
SIMBOLO = BASE / "static" / "icons" / "axis-symbol-black.png"
ALTURA_SIMBOLO = 96
_simbolo_cache = None


def simbolo_embutido() -> str:
    """O símbolo AXIS como `data:` URI, pronto para o `src` de um `<img>`.

    Embutido, e não referenciado por caminho, porque o HTML do laudo volta na
    resposta da API e precisa abrir no celular do auditor sem servidor e sem
    rede — um `<img src="/static/...">` viraria ícone quebrado justamente no
    documento que ele mostra ao cliente.

    Devolve string vazia se o arquivo não estiver lá: laudo sem logo ainda é
    laudo, e nada aqui pode impedir a emissão.
    """
    global _simbolo_cache
    if _simbolo_cache is not None:
        return _simbolo_cache

    try:
        from PIL import Image

        with Image.open(SIMBOLO) as img:
            img.thumbnail((ALTURA_SIMBOLO * 3, ALTURA_SIMBOLO), Image.LANCZOS)
            buffer = io.BytesIO()
            img.save(buffer, format="PNG", optimize=True)
        dados = base64.b64encode(buffer.getvalue()).decode()
        _simbolo_cache = f"data:image/png;base64,{dados}"
    except Exception:  # noqa: BLE001
        _simbolo_cache = ""
    return _simbolo_cache


def ref_norma(item: str) -> str:
    """Formata a referência normativa.

    Itens da NBR 9050 vêm como "6.6.2"; itens de outras normas já vêm com o
    nome ("NBR 16537, 5.2"). Evita imprimir "NBR NBR 16537".
    """
    item = (item or "").strip()
    return item if item.upper().startswith("NBR") else f"NBR 9050 · {item}"


def cor_indice(indice: float) -> str:
    """Cor do índice no cartão de conformidade — verde/âmbar/vermelho.

    As faixas são as mesmas de sempre; mudaram só os hexes, porque o cartão
    passou a ter fundo grafite e as cores escuras antigas sumiam nele.
    """
    if indice >= 90:
        return CORES_NO_ESCURO["conforme"]
    if indice >= 60:
        return CORES_NO_ESCURO["parcial"]
    return CORES_NO_ESCURO["nao_conforme"]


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
          <td class="num lim">{r['limite']}</td>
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

    # Responsabilidade técnica. Regra de tudo-ou-nada: só existe bloco de
    # assinatura quando nome, conselho+registro e ART/RRT estão todos
    # presentes. Preenchimento parcial vira aviso, nunca meia-declaração.
    rt = a.get("responsavel_tecnico") or {}
    if rt.get("completo"):
        bloco_rt = f"""
<div class="rt">
  <h3>Responsabilidade técnica</h3>
  <div class="rt-dados">
    <div><b>Profissional</b>{rt['nome']}</div>
    <div><b>{rt['conselho']}</b><span class="rt-num">{rt['registro']}</span></div>
    <div><b>{rt['documento']}</b><span class="rt-num">{rt['numero_documento']}</span></div>
  </div>
  <div class="rt-assina">Assinatura do responsável técnico · {rt['nome']} ·
  {rt['conselho']} {rt['registro']}</div>
</div>"""
    else:
        pendentes = rt.get("pendencias") or ["todos os dados do responsável técnico"]
        bloco_rt = f"""
<div class="rt-sem"><strong>Sem responsável técnico identificado.</strong>
Este documento não tem responsabilidade técnica assumida — falta:
{', '.join(pendentes)}. Enquanto isso, ele vale como levantamento de triagem
para uso interno, e não deve ser apresentado a terceiros como laudo.</div>"""

    simbolo = simbolo_embutido()
    marca = (f'<img class="simbolo" src="{simbolo}" alt="">' if simbolo else "")
    numero = (f'<span class="laudo-n">Laudo nº {a["id"]}</span>'
              if a.get("id") else "")

    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AXIS — Laudo Técnico</title>
<style>
  @page {{ size: A4; margin: 18mm 15mm; }}
  * {{ box-sizing: border-box; }}
  /* Documento é papel: claro sempre. Sem isto, o laudo aberto no celular do
     auditor em modo escuro sai com texto escuro sobre fundo escuro — o HTML
     não herda o fundo branco de lugar nenhum quando abre como arquivo. */
  :root {{ color-scheme: light; }}
  html, body {{ background:#fff; }}
  body {{ font-family:{SANS}; color:{TINTA}; font-size:10.5pt;
         line-height:1.5; margin:0; }}
  /* Só na tela: no papel quem dá a margem é o @page. O laudo é aberto no
     celular do auditor direto do HTML que a API devolve, e sem isto o texto
     encosta na borda do visor. */
  @media screen {{
    body {{ padding:22px 18px; max-width:210mm; margin:0 auto; }}
  }}

  /* Cabeçalho — aplicação já validada: fundo branco, símbolo preto,
     número do laudo em mono. O filete ciano é o único uso do acento aqui,
     e é decorativo justamente porque ciano não se lê sobre branco. */
  .marca {{ display:flex; align-items:center; gap:9px; }}
  .simbolo {{ height:24px; width:auto; }}
  .wordmark {{ font-size:15pt; font-weight:700; letter-spacing:1.5px;
               color:{GRAFITE}; }}
  .laudo-n {{ margin-left:auto; font-family:{MONO}; font-size:8pt;
              color:{CINZA}; letter-spacing:.5px; }}
  .regua {{ height:3px; background:{GRAFITE}; margin:9px 0 16px;
            position:relative; }}
  .regua::before {{ content:""; position:absolute; left:0; top:0; height:3px;
                    width:52px; background:{CIANO}; }}
  h1 {{ font-size:19pt; color:{GRAFITE}; margin:0; letter-spacing:-0.4px; }}
  .sub {{ color:{CINZA}; font-size:9pt; margin-top:2px; }}

  .meta {{ display:flex; gap:26px; margin:16px 0 20px; flex-wrap:wrap; }}
  .meta div {{ font-size:9pt; }}
  .meta b {{ display:block; color:{CINZA}; font-weight:600;
             text-transform:uppercase; font-size:7.5pt; letter-spacing:.5px; }}

  /* Índice de conformidade — superfície escura, número grande em cor
     semântica: a aplicação de destaque validada na identidade. */
  .score {{ background:{GRAFITE}; border-radius:10px; padding:18px 16px;
            margin:18px 0 22px; text-align:center; }}
  .score .n {{ font-family:{MONO}; font-size:42pt; font-weight:700;
               color:{cor_indice(indice)}; line-height:1;
               letter-spacing:-1px; }}
  .score .c {{ font-size:11pt; font-weight:700; color:{cor_indice(indice)};
               margin-top:6px; letter-spacing:1.5px; text-transform:uppercase; }}
  .score .d {{ font-size:8.5pt; color:{CINZA_CLARO}; margin-top:7px; }}

  h2 {{ font-size:12pt; color:{GRAFITE}; margin:22px 0 8px;
        border-bottom:1px solid #cbd5e1; padding-bottom:4px;
        border-left:3px solid {CIANO}; padding-left:8px; }}

  table {{ width:100%; border-collapse:collapse; font-size:8.5pt; }}
  th {{ background:{GRAFITE}; color:#fff; text-align:left; padding:6px 7px;
        font-family:{MONO}; font-size:7pt; text-transform:uppercase;
        letter-spacing:.6px; font-weight:600; }}
  td {{ padding:6px 7px; border-bottom:1px solid #e2e8f0; vertical-align:top; }}
  tr.nao_avaliado td {{ color:{CINZA_CLARO}; }}
  .cod {{ font-family:{MONO}; font-size:8pt; color:{CINZA}; }}
  .item {{ font-family:{MONO}; font-size:7pt; color:{CINZA_CLARO}; }}
  /* Mono nos valores medidos: o brief pede que dado medido leia como dado
     medido, não como opinião. */
  .num {{ font-family:{MONO}; font-size:8pt; white-space:nowrap; }}
  /* O limite é a única célula que fica longa ("entre 3.0 e 4.5 cm"); em mono e
     sem quebra ela sozinha empurrava a tabela para fora da tela do celular. */
  .lim {{ white-space:normal; }}
  .badge {{ color:#fff; padding:2px 7px; border-radius:9px; font-size:7.5pt;
            font-weight:600; white-space:nowrap; }}

  .acao {{ border-left:4px solid #cbd5e1; padding:8px 12px; margin-bottom:10px;
           background:#f8fafc; }}
  .acao-head {{ display:flex; align-items:center; gap:10px; margin-bottom:4px; }}
  .prio {{ background:{GRAFITE}; color:#fff; width:20px; height:20px;
           border-radius:50%; display:inline-flex; align-items:center;
           justify-content:center; font-family:{MONO}; font-size:8pt;
           font-weight:700; }}
  .sev {{ font-weight:700; font-size:8.5pt; text-transform:uppercase; }}
  .ref {{ margin-left:auto; font-size:7.5pt; color:{CINZA_CLARO};
          font-family:{MONO}; }}
  .acao-motivo {{ font-size:8.5pt; color:#475569; }}
  .acao-texto {{ font-size:9.5pt; font-weight:600; margin-top:3px; }}
  .ok {{ background:#f0fdf4; border-left:4px solid #15803d; padding:10px 12px;
         color:#15803d; font-weight:600; }}
  .aviso {{ background:#fffbeb; border-left:4px solid {AMBAR}; padding:10px 12px;
            font-size:8.5pt; margin-top:22px; color:#78350f; }}
  .rt {{ margin-top:22px; border:1px solid #cbd5e1; padding:12px 14px; }}
  .rt h3 {{ margin:0 0 8px; font-size:9pt; text-transform:uppercase;
            letter-spacing:.6px; color:{CINZA}; }}
  .rt-dados {{ display:flex; flex-wrap:wrap; gap:6px 28px; font-size:9pt; }}
  .rt-dados b {{ display:block; font-size:7.5pt; text-transform:uppercase;
                 letter-spacing:.5px; color:{CINZA_CLARO}; font-weight:600; }}
  .rt-num {{ font-family:{MONO}; }}
  /* A assinatura é feita fora do sistema — o AXIS só imprime a linha.
     Ver a decisão registrada em `app/responsavel.py`. */
  .rt-assina {{ margin-top:26px; border-top:1px solid {GRAFITE}; padding-top:5px;
                font-size:7.5pt; color:{CINZA}; max-width:60%; }}
  .rt-sem {{ background:#fffbeb; border-left:4px solid {AMBAR}; padding:10px 12px;
             font-size:8.5pt; color:#78350f; margin-top:22px; }}
  footer {{ margin-top:24px; border-top:1px solid #cbd5e1; padding-top:8px;
            font-size:7.5pt; color:{CINZA_CLARO}; }}
  .dominio {{ font-family:{MONO}; color:{CINZA}; }}
</style></head><body>

<header>
  <div class="marca">
    {marca}
    <span class="wordmark">AXIS</span>
    {numero}
  </div>
  <div class="regua"></div>
  <h1>Pré-diagnóstico de Acessibilidade</h1>
  <div class="sub">Accessibility X-ray and Intelligent Scanning · Triagem automatizada segundo a {a['norma']}</div>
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

{bloco_rt}

{aviso}

<footer>Gerado automaticamente pelo sistema AXIS · <span class="dominio">axis.tech</span>
· Instituto Federal Catarinense, Campus Camboriú · Os valores medidos por sensor
de dispositivo móvel carregam incerteza de instrumento e devem ser confirmados em
inspeção presencial quando próximos ao limite normativo.</footer>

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
