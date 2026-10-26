"""Bloco "Análise de imagem" do laudo."""

from app import report

BASE = {
    "local": "Teste", "norma": "ABNT NBR 9050:2020", "indice_conformidade": 50,
    "classificacao": "NÃO CONFORME", "criterios_conformes": 1,
    "criterios_avaliados": 2, "criterios_nao_avaliados": 0,
    "resultados": [], "plano_acao": [],
}


def laudo(deteccao=None):
    dados = dict(BASE)
    if deteccao is not None:
        dados["deteccao_visual"] = deteccao
    return report.gerar_html(dados)


def test_sem_deteccao_o_bloco_nao_existe():
    assert "<h2>Análise de imagem</h2>" not in laudo()


def test_mostra_o_que_a_imagem_indicou():
    html = laudo({"tem_rampa": True, "tem_degrau_entrada": False,
                  "tem_corrimao": None, "tem_piso_tatil_alerta": False,
                  "obstaculos_na_calcada": False, "confianca": "media"})
    assert "<h2>Análise de imagem</h2>" in html
    assert "Rampa de acesso" in html
    assert "Piso tátil de alerta" in html
    assert "média" in html


def test_o_bloco_nunca_diz_conforme():
    """A palavra que não pode aparecer no bloco de imagem."""
    html = laudo({"tem_rampa": True, "tem_corrimao": True,
                  "tem_degrau_entrada": False, "tem_piso_tatil_alerta": True,
                  "obstaculos_na_calcada": False, "confianca": "alta"})
    # Recorta só o bloco: ancorar no texto solto pegaria comentário de CSS.
    inicio = html.index("<h2>Análise de imagem</h2>")
    fim = html.index("Detalhamento por critério")
    bloco = html[inicio:fim].lower()
    assert "conforme" not in bloco, "o bloco de imagem sugeriu conformidade"
    assert "indicação, não medição" in bloco


def test_declara_que_nao_entra_no_indice():
    html = laudo({"tem_rampa": False, "tem_degrau_entrada": True,
                  "tem_corrimao": False, "tem_piso_tatil_alerta": False,
                  "obstaculos_na_calcada": True, "confianca": "baixa"})
    assert "não entra" in html or "Nenhum deles entra no índice" in html


def test_campo_desconhecido_nao_quebra():
    # VLM pode devolver null num campo não obrigatório do esquema.
    html = laudo({"confianca": None})
    assert "<h2>Análise de imagem</h2>" in html
    assert "não informada" in html


# Sinais novos: conservação, qualidade da foto e confiança baixa

COMPLETO = {
    "tem_rampa": True, "tem_degrau_entrada": False, "tem_corrimao": True,
    "corrimao_ambos_lados": False, "tem_piso_tatil_alerta": True,
    "tem_piso_tatil_direcional": False, "obstaculos_na_calcada": False,
    "piso_tatil_estado": "desgastado", "qualidade_imagem": "boa",
    "confianca": "alta", "usada_em_criterio": True,
}


def test_mostra_corrimao_dos_dois_lados_separado():
    html = laudo(COMPLETO)
    assert "Corrimão nos dois lados" in html


def test_mostra_o_piso_tatil_direcional():
    # Vinha sendo calculado pelo modelo e descartado antes de chegar ao laudo.
    assert "Piso tátil direcional" in laudo(COMPLETO)


def test_mostra_conservacao_do_piso_tatil():
    assert "Conservação do piso tátil" in laudo(COMPLETO)
    assert "desgastado" in laudo(COMPLETO)


def test_conservacao_indeterminada_nao_vira_linha():
    # Linha dizendo "não foi possível julgar" só ocupa espaço no laudo.
    html = laudo({**COMPLETO, "piso_tatil_estado": "indeterminado"})
    assert "Conservação do piso tátil" not in html


def test_avisa_quando_a_foto_saiu_ruim():
    html = laudo({**COMPLETO, "qualidade_imagem": "estourada"})
    assert "estourada de luz" in html
    assert "repetir" in html


def test_foto_boa_nao_gera_aviso():
    assert "Qualidade da imagem" not in laudo(COMPLETO)


def test_confianca_baixa_declara_que_nao_alimentou_criterio():
    """Regra nº5 no laudo"""
    html = laudo({**COMPLETO, "confianca": "baixa", "usada_em_criterio": False})
    assert "Nenhum critério do índice foi preenchido" in html
    assert "baixa" in html


def test_o_bloco_continua_sem_dizer_conforme():
    html = laudo({**COMPLETO, "qualidade_imagem": "escura"})
    inicio = html.index("<h2>Análise de imagem</h2>")
    fim = html.index("Detalhamento por critério")
    assert "conforme" not in html[inicio:fim].lower()


# Cor e destaque do cartão de conformidade

def test_cobertura_baixa_nao_promove_vermelho_a_ambar():
    """O bug que já existiu"""
    ruim = report.cor_indice(0, cobertura=0.06)
    assert ruim == report.CORES_NO_ESCURO["nao_conforme"]
    assert report.cor_indice(30, cobertura=0.06) == report.CORES_NO_ESCURO["nao_conforme"]


def test_cobertura_baixa_rebaixa_verde_para_ambar():
    assert report.cor_indice(100, cobertura=0.06) == report.CORES_NO_ESCURO["parcial"]
    assert report.cor_indice(100, cobertura=0.90) == report.CORES_NO_ESCURO["conforme"]


def test_sem_indice_a_cor_e_neutra():
    """Ausência de medição não é status: não pinta de verde nem de vermelho."""
    assert report.cor_indice(None) == report.CORES_NO_ESCURO["sem_dados"]


def test_sem_avaliados_o_destaque_diz_que_nao_avaliou():
    c = report.destaque_do_indice(
        {"indice_conformidade": None, "criterios_avaliados": 0,
         "criterios_conformes": 0, "criterios_nao_avaliados": 17})
    assert c["texto"] == "Não foi possível avaliar"
    assert "ausência de medição" in c["legenda"]
    assert "17 critérios" in c["legenda"]
    assert not c["repetir"]


def test_amostra_pequena_destaca_o_veredito_e_nao_um_numero():
    """"0 de 1" resolvia a matemática e não comunicava nada."""
    c = report.destaque_do_indice(
        {"indice_conformidade": 0.0, "criterios_avaliados": 1,
         "criterios_conformes": 0, "criterios_nao_avaliados": 16,
         "classificacao": "NÃO CONFORME"})
    assert c["texto"] == "NÃO CONFORME"
    assert "%" not in c["texto"]
    assert "de 1" not in c["texto"]
    # e a legenda explica o recorte em frase inteira
    assert "Foi possível avaliar 1 dos 17 critérios" in c["legenda"]
    assert "não atende à norma" in c["legenda"]
    assert "outros 16" in c["legenda"]
    # não repete a classificação embaixo: ela já é o destaque
    assert not c["repetir"]


def test_amostra_pequena_conforme_nao_soa_como_aprovacao_do_local():
    c = report.destaque_do_indice(
        {"indice_conformidade": 100.0, "criterios_avaliados": 1,
         "criterios_conformes": 1, "criterios_nao_avaliados": 16,
         "classificacao": "CONFORME NO QUE FOI AVALIADO"})
    assert "e ele está conforme" in c["legenda"]
    assert "este laudo não afirma nada sobre eles" in c["legenda"]


def test_amostra_suficiente_volta_a_porcentagem():
    c = report.destaque_do_indice(
        {"indice_conformidade": 62.5, "criterios_avaliados": 8,
         "criterios_conformes": 5, "criterios_nao_avaliados": 9,
         "classificacao": "PARCIALMENTE CONFORME"})
    assert c["texto"] == "62.5%"
    assert c["repetir"], "com porcentagem, a classificação aparece embaixo"
    assert "5 atendem à norma e 3 não" in c["legenda"]


def test_laudo_sem_dados_nao_imprime_zero_por_cento():
    import re
    html = report.gerar_html({
        "local": "X", "norma": "ABNT NBR 9050:2020",
        "indice_conformidade": None, "classificacao": "SEM DADOS",
        "criterios_conformes": 0, "criterios_avaliados": 0,
        "criterios_nao_avaliados": 17, "cobertura": 0.0,
        "resultados": [], "plano_acao": [],
    })
    # Só o número grande importa aqui: "100%" aparece no CSS o tempo todo.
    destaque = re.search(r'<div class="n-frase">(.*?)</div>', html, re.S).group(1)
    assert destaque.strip() == "Não foi possível avaliar"
    assert "ausência de medição" in html
    # e a classificação não aparece duplicada no cartão
    assert '<div class="c">' not in html


def test_laudo_preliminar_declara_que_a_norma_nao_foi_conferida():
    """A variável do aviso era sobrescrita pela frase de cobertura e o aviso sumia."""
    from app import nbr9050, report, rules
    assert nbr9050.VERIFICADO_CONTRA_NORMA_OFICIAL is False
    r = rules.auditar({"local": "x", "rampa_inclinacao_pct": 9})
    r["id"] = "t"
    assert "Documento preliminar" in report.gerar_html(r)
