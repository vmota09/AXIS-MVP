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


# O que cada flag do VLM significa em português de laudo, e o que a NORMA
# espera dali. Presença NÃO é conformidade: um corrimão existir não diz nada
# sobre diâmetro, altura ou prolongamento — por isso este bloco é indicação
# para o profissional, e nunca entra no índice. Ver regras nº4 e nº5.
VISAO_ROTULOS = {
    "tem_rampa": "Rampa de acesso",
    "tem_degrau_entrada": "Degrau ou soleira na entrada",
    "tem_corrimao": "Corrimão",
    "corrimao_ambos_lados": "Corrimão nos dois lados",
    "tem_piso_tatil_alerta": "Piso tátil de alerta",
    "tem_piso_tatil_direcional": "Piso tátil direcional",
    "obstaculos_na_calcada": "Obstáculos na faixa de circulação",
}
# Para estes itens, o que preocupa é a AUSÊNCIA. Para obstáculo, é a presença.
VISAO_ALERTA_SE = {
    "tem_rampa": False,
    "tem_degrau_entrada": True,
    "tem_corrimao": False,
    "corrimao_ambos_lados": False,
    "tem_piso_tatil_alerta": False,
    "tem_piso_tatil_direcional": False,
    "obstaculos_na_calcada": True,
}
CONFIANCA_ROTULO = {"alta": "alta", "media": "média", "baixa": "baixa"}

# Estado de conservação: elemento existir não basta se ele perdeu a função.
ESTADO_ROTULO = {
    "bom": "íntegro", "desgastado": "desgastado", "quebrado": "quebrado",
    "ausente": "ausente", "indeterminado": "não foi possível julgar",
}
ESTADO_ALERTA = {"desgastado", "quebrado", "ausente"}

# Autoavaliação da foto pelo próprio modelo. Vira recado ao auditor.
QUALIDADE_ROTULO = {
    "escura": "a foto ficou escura",
    "estourada": "a foto ficou estourada de luz",
    "desfocada": "a foto ficou desfocada",
    "distante": "a foto foi tirada de longe demais",
    "cortada": "a foto cortou parte da cena",
}


def bloco_visao(deteccao: dict | None) -> str:
    """Bloco "Análise de imagem" do laudo. Vazio quando não houve detecção.

    Existe porque estes sinais eram calculados, gravados no JSON e nunca
    mostrados a ninguém. Aparecem separados do detalhamento por critério, e
    com o texto dizendo que não valem como medição, para que ninguém leia
    "corrimão: sim" como "corrimão conforme".
    """
    if not deteccao:
        return ""

    linhas = []
    for chave, rotulo in VISAO_ROTULOS.items():
        valor = deteccao.get(chave)
        if valor is None:
            situacao, classe = "não identificado", "v-neutro"
        else:
            situacao = "identificado" if valor else "não identificado"
            classe = "v-alerta" if valor is VISAO_ALERTA_SE[chave] else "v-ok"
        linhas.append(
            f'<div class="v-item"><span class="{classe}"></span>'
            f'<span class="v-rot">{rotulo}</span>'
            f'<span class="v-val">{situacao}</span></div>')

    estado = deteccao.get("piso_tatil_estado")
    if estado and estado != "indeterminado":
        classe = "v-alerta" if estado in ESTADO_ALERTA else "v-ok"
        linhas.append(
            f'<div class="v-item"><span class="{classe}"></span>'
            f'<span class="v-rot">Conservação do piso tátil</span>'
            f'<span class="v-val">{ESTADO_ROTULO[estado]}</span></div>')

    avisos = []
    problema = QUALIDADE_ROTULO.get(deteccao.get("qualidade_imagem"))
    if problema:
        avisos.append(f"<strong>Qualidade da imagem:</strong> {problema} — a "
                      "leitura automática fica menos confiável e vale repetir "
                      "a captura.")
    if deteccao.get("usada_em_criterio") is False:
        avisos.append("<strong>Nenhum critério do índice foi preenchido por "
                      "esta leitura.</strong> A confiança declarada foi baixa, "
                      "e sinal de confiança baixa não vira conformidade nem "
                      "não conformidade — os itens ficaram como não avaliados.")

    confianca = CONFIANCA_ROTULO.get(deteccao.get("confianca"), "não informada")
    bloco_avisos = "".join(f'<div class="v-aviso">{a}</div>' for a in avisos)

    return f"""
<h2>Análise de imagem</h2>
<div class="visao">
  <div class="v-grade">{''.join(linhas)}</div>
  {bloco_avisos}
  <div class="v-nota"><strong>Indicação, não medição.</strong> Estes itens vêm
  da leitura automática das fotos e dizem apenas se o elemento aparece na
  imagem — não se ele atende à norma. Nenhum deles entra no índice de
  conformidade, e todos devem ser confirmados em campo. Confiança declarada
  pela leitura: {confianca}.</div>
</div>"""


def bloco_medidas_da_imagem(medidas: list | None) -> str:
    """Medidas calculadas a partir dos pixels, com origem, incerteza e destino.

    A "Doutrina da imagem" do CLAUDE.md é explícita: medida derivada de foto
    sem declarar origem e incerteza no laudo é proibida. Este bloco cumpre
    isso — e mostra também a medida REPROVADA, porque um critério que voltou
    "não avaliado" sem explicação faz o auditor achar que esqueceu de medir.
    """
    if not medidas:
        return ""

    itens = []
    for m in medidas:
        usada = m.get("usada", True) and m.get("confiavel", True)
        disp = m.get("dispersao") or {}
        partes = " · ".join(
            f"{nome.replace('_', ' ')}: {valor:g}"
            + (f" (±{disp[nome]:g})" if nome in disp else "")
            for nome, valor in (m.get("componentes") or {}).items())

        if usada:
            selo = '<span class="mi-selo mi-ok">usada no laudo</span>'
            valor_html = f'<span class="mi-val">{m["valor"]:g} {m["unidade"]}</span>'
        else:
            selo = '<span class="mi-selo mi-nao">descartada</span>'
            valor_html = ('<span class="mi-val mi-risco">'
                          f'{m["valor"]:g} {m["unidade"]}</span>')

        alertas = "".join(
            f'<div class="mi-alerta">{a}</div>' for a in (m.get("alertas") or []))

        if not usada:
            destino = ('<div class="mi-alerta"><b>O critério VIS01 ficou como '
                       '"não avaliado".</b> O valor acima aparece só para você '
                       'saber o que a foto deu — ele não entrou no índice, '
                       'porque medida de amostra ruim é pior que medida '
                       'nenhuma.</div>')
        elif m.get("no_limiar"):
            destino = ('<div class="mi-alerta"><b>Resultado no limiar.</b> '
                       'A diferença medida está dentro da própria dispersão '
                       'das amostras em relação ao exigido pela norma — '
                       'confirme em campo antes de tratar este item como '
                       'resolvido.</div>')
        else:
            destino = ""

        itens.append(f"""
  <div class="mi-item">
    <div class="mi-topo">
      <span class="mi-cod">{m['parametro']}</span>
      {valor_html}
      {selo}
    </div>
    <div class="mi-comp">{partes}</div>
    {alertas}{destino}
    <div class="mi-org"><b>Origem:</b> {m['origem']}</div>
    <div class="mi-org"><b>Ressalva:</b> {m['ressalva']}</div>
  </div>""")

    return f"""
<h2>Medidas calculadas a partir da imagem</h2>
<div class="medimg">{''.join(itens)}
  <div class="v-nota">Estes valores não vêm de modelo de inteligência
  artificial: são cálculo determinístico sobre os pixels da foto — mesma
  imagem e mesmas amostras produzem sempre o mesmo número. O valor entre
  parênteses é a variação interna de cada amostra, que é o piso da incerteza
  desta leitura, não uma margem aferida contra instrumento calibrado.</div>
</div>"""


def bloco_fotos(fotos: list | None) -> str:
    """Registro fotográfico do laudo, com as fotos já anonimizadas.

    A legenda declara que rosto e placa foram borrados. Não é firula: quem
    recebe o laudo precisa saber que a imagem foi tratada, e o tratamento é
    parte do que o documento afirma ter feito.
    """
    if not fotos:
        return ""

    itens = []
    for f in fotos:
        marcas = ('<div class="fo-marcas">Os círculos marcam onde as amostras '
                  'de contraste foram tiradas.</div>' if f.get("tem_marcas") else "")
        itens.append(
            '<figure class="fo">'
            f'<img src="{f["uri"]}" alt="{f["rotulo"]}">'
            f'<figcaption>{f["rotulo"]}{marcas}</figcaption>'
            '</figure>')

    return (
        "\n<h2>Registro fotográfico</h2>\n"
        f'<div class="registro">{"".join(itens)}</div>\n'
        '<div class="v-nota">Rostos e placas de veículo foram borrados '
        "automaticamente antes de as imagens serem gravadas, e o original não "
        "foi armazenado. A detecção não é infalível: se alguma pessoa "
        "continuar identificável, trate a imagem antes de encaminhar este "
        "documento a terceiros.</div>\n")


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

    visao = bloco_visao(a.get("deteccao_visual"))
    medimg = bloco_medidas_da_imagem(a.get("medidas_da_imagem"))
    registro = bloco_fotos(a.get("fotos"))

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
  /* Bloco da leitura automática: cinza-neutro de propósito. Verde aqui
     seria lido como "aprovado", e ler foto não aprova nada. */
  .visao {{ border:1px solid #e2e8f0; border-radius:8px; padding:12px 14px; }}
  .v-grade {{ display:flex; flex-wrap:wrap; gap:6px 20px; }}
  .v-item {{ display:flex; align-items:center; gap:7px; font-size:9pt;
             min-width:230px; }}
  .v-item span:first-child {{ width:8px; height:8px; border-radius:50%;
                              flex:none; }}
  .v-alerta {{ background:{AMBAR}; }}
  .v-ok {{ background:#cbd5e1; }}
  .v-neutro {{ background:#e2e8f0; }}
  .v-rot {{ flex:1; }}
  .v-val {{ font-family:{MONO}; font-size:8pt; color:{CINZA}; }}
  .v-aviso {{ font-size:8pt; color:#78350f; background:#fffbeb;
              border-left:3px solid {AMBAR}; padding:6px 9px; margin-top:8px;
              line-height:1.45; }}
  .v-nota {{ margin-top:10px; padding-top:9px; border-top:1px solid #e2e8f0;
             font-size:8pt; color:{CINZA}; line-height:1.45; }}
  .medimg {{ border:1px solid #e2e8f0; border-radius:8px; padding:12px 14px; }}
  .mi-item {{ margin-bottom:10px; }}
  .mi-topo {{ display:flex; align-items:baseline; gap:10px; }}
  .mi-cod {{ font-family:{MONO}; font-size:8pt; color:{CINZA}; }}
  .mi-val {{ font-family:{MONO}; font-size:12pt; font-weight:700;
             color:{GRAFITE}; }}
  .mi-comp {{ font-family:{MONO}; font-size:8pt; color:{CINZA}; margin:2px 0; }}
  .mi-org {{ font-size:8pt; color:{CINZA}; line-height:1.45; }}
  .mi-selo {{ font-size:7pt; font-weight:700; text-transform:uppercase;
              letter-spacing:.4px; padding:2px 7px; border-radius:9px;
              margin-left:auto; }}
  .mi-ok {{ background:#dcfce7; color:#15803d; }}
  .mi-nao {{ background:#fee2e2; color:#b91c1c; }}
  .mi-risco {{ text-decoration:line-through; color:{CINZA_CLARO}; }}
  .mi-alerta {{ font-size:8pt; color:#78350f; background:#fffbeb;
                border-left:3px solid {AMBAR}; padding:6px 9px; margin:5px 0;
                line-height:1.45; }}
  /* Registro fotográfico. `break-inside: avoid` porque no PDF uma foto
     cortada entre duas páginas deixa de servir como evidência. */
  .registro {{ display:flex; flex-wrap:wrap; gap:12px; }}
  /* `max-width` em metade da linha: sem ele, a terceira foto fica sozinha
     numa linha e o flex-grow a estica para a largura inteira do laudo. */
  .fo {{ margin:0; flex:1 1 240px; max-width:calc(50% - 6px);
         break-inside:avoid; page-break-inside:avoid; }}
  .fo img {{ width:100%; height:auto; border-radius:6px;
             border:1px solid #cbd5e1; display:block; }}
  .fo figcaption {{ font-size:8pt; color:{CINZA}; margin-top:4px;
                    font-weight:600; }}
  .fo-marcas {{ font-weight:400; color:{CINZA_CLARO}; font-size:7.5pt;
                margin-top:2px; }}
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

{visao}
{medimg}

<h2>Detalhamento por critério</h2>
<table>
  <thead><tr><th>Cód.</th><th>Critério</th><th>Medido</th><th>Exigido</th><th>Status</th></tr></thead>
  <tbody>{''.join(linhas)}</tbody>
</table>
{registro}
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
