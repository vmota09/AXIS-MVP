"""
Exportação completa em .zip.

POR QUE ISSO EXISTE
-------------------
Em hospedagem gratuita o disco é efêmero e o banco pode sumir a qualquer
restart. Este pacote é a cópia que o usuário guarda no próprio computador —
a única que não depende do servidor continuar existindo.

Os laudos do pacote são REGENERADOS a partir do que está no banco, não lidos
da pasta `dados/laudos`. Assim a exportação continua completa mesmo quando o
disco já foi zerado e só o Postgres externo sobreviveu.

CSV PENSADO PARA O EXCEL BRASILEIRO
-----------------------------------
Separador `;`, vírgula decimal e UTF-8 com BOM. Sem isso o Excel em português
abre "Zé" como "ZÃ©" e trata "8,33" como texto — e a planilha de calibração,
que é o entregável do mês, chega inutilizável.

FOTOS NÃO ENTRAM NO PACOTE
--------------------------
A anonimização já existe (`app/anonimizar.py`) e as fotos aparecem dentro dos
laudos deste zip. O que não entra é a pasta de originais: ela pesaria dezenas
de MB e espalharia mais cópias de imagem de via pública do que o necessário.
Quem precisa da foto tem a versão embutida no laudo.
"""

import csv
import io
import json
import zipfile
from datetime import datetime

from . import report

CABECALHO_AUDITORIAS = [
    "id", "criado_em", "local", "auditor", "responsavel_tecnico",
    "indice_conformidade",
    "classificacao", "criterios_avaliados", "criterios_conformes",
    "criterios_nao_conformes", "criterios_nao_avaliados",
]

CABECALHO_CALIBRACAO = [
    "auditoria_id", "criado_em", "local", "codigo", "criterio", "item_norma",
    "valor_axis", "unidade", "limite", "status",
    "valor_referencia", "diferenca", "instrumento", "observacao",
]

LEIA_ME = """AXIS — exportação completa
Gerado em {gerado_em}
{total} auditoria(s)

O QUE TEM AQUI
--------------
auditorias.csv    Uma linha por auditoria: local, data, índice e classificação.
calibracao.csv    Uma linha por medida numérica. É a planilha de campo:
                  compare o que o AXIS mediu com o que a trena mediu.
auditorias.json   Backup fiel do banco, com medições e laudos completos.
                  É este arquivo que permite restaurar tudo depois.
laudos/           Laudo de cada auditoria em HTML e JSON. O HTML é
                  autocontido: abre offline, em qualquer navegador, sem
                  depender deste servidor.

COMO PREENCHER A CALIBRAÇÃO
---------------------------
As colunas valor_referencia, diferenca, instrumento e observacao vêm em
branco de propósito. Em campo, meça o mesmo item com trena ou nível e
preencha:

  valor_referencia  o que o instrumento mostrou, na mesma unidade
  diferenca         valor_axis - valor_referencia
  instrumento       trena, nível de bolha, inclinômetro...
  observacao        qualquer coisa que explique uma diferença grande

A medida mais importante é a inclinação da rampa (código RAM01): é a única
que vem do sensor do celular. Um viés sistemático nela aparece comparando
várias linhas — e é isso que se leva para a banca.

ABRIR OS CSV NO EXCEL
---------------------
Os arquivos já usam ; como separador e vírgula decimal. Basta abrir. Se as
colunas vierem grudadas, use Dados > Texto para Colunas com separador ";".

AVISO
-----
Este material é pré-diagnóstico de triagem. Não substitui laudo técnico com
ART ou RRT de profissional habilitado no CREA ou no CAU.
As fotos das auditorias não estão no pacote: podem conter rostos e placas.
"""


def nome_arquivo(momento: str | None = None) -> str:
    """Nome do .zip, com a data para não sobrescrever exportações anteriores."""
    momento = momento or datetime.now().isoformat(timespec="seconds")
    return f"axis_export_{momento[:10]}.zip"


def _numero(valor) -> str:
    """Formata para o Excel brasileiro: vírgula decimal, sem lixo de float."""
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "sim" if valor else "não"
    if isinstance(valor, (int, float)):
        return f"{valor:g}".replace(".", ",")
    return str(valor)


def _e_medida(valor) -> bool:
    """Só número calibra. Booleano e texto não têm o que comparar com trena."""
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def _csv(cabecalho: list[str], linhas: list[list]) -> bytes:
    buffer = io.StringIO()
    escritor = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    escritor.writerow(cabecalho)
    escritor.writerows(linhas)
    return buffer.getvalue().encode("utf-8-sig")


def _linhas_auditorias(auditorias: list[dict]) -> list[list]:
    linhas = []
    for a in auditorias:
        r = a.get("resultado") or {}
        linhas.append([
            a["id"], a.get("criado_em", ""), a.get("local", ""),
            a.get("auditor") or "", a.get("responsavel") or "",
            _numero(a.get("indice")),
            a.get("classificacao", ""),
            r.get("criterios_avaliados", ""), r.get("criterios_conformes", ""),
            r.get("criterios_nao_conformes", ""), r.get("criterios_nao_avaliados", ""),
        ])
    return linhas


def _linhas_calibracao(auditorias: list[dict]) -> list[list]:
    linhas = []
    for a in auditorias:
        for r in (a.get("resultado") or {}).get("resultados", []):
            if not _e_medida(r.get("valor_medido")):
                continue
            linhas.append([
                a["id"], a.get("criado_em", ""), a.get("local", ""),
                r["codigo"], r["descricao"], r["item_norma"],
                _numero(r["valor_medido"]), r["unidade"], r["limite"],
                r["status"],
                "", "", "", "",      # preenchidos à mão, em campo
            ])
    return linhas


def gerar_zip(auditorias: list[dict]) -> bytes:
    """Monta o pacote de exportação.

    Recebe as auditorias como `banco.todas()` devolve. Um banco vazio gera um
    pacote válido, só com cabeçalhos — depois de um restart é exatamente essa
    a resposta honesta.
    """
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("LEIA-ME.txt", LEIA_ME.format(
            gerado_em=datetime.now().strftime("%d/%m/%Y %H:%M"),
            total=len(auditorias)))
        z.writestr("auditorias.csv",
                   _csv(CABECALHO_AUDITORIAS, _linhas_auditorias(auditorias)))
        z.writestr("calibracao.csv",
                   _csv(CABECALHO_CALIBRACAO, _linhas_calibracao(auditorias)))
        z.writestr("auditorias.json",
                   json.dumps(auditorias, ensure_ascii=False, indent=2))

        for a in auditorias:
            resultado = a.get("resultado")
            if not resultado:
                continue
            z.writestr(f"laudos/{a['id']}.html", report.gerar_html(resultado))
            z.writestr(f"laudos/{a['id']}.json",
                       json.dumps(resultado, ensure_ascii=False, indent=2))

    return memoria.getvalue()
