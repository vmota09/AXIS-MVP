"""
Bloco "Análise de imagem" do laudo.

O risco que estes testes protegem não é de layout: é de alguém ler o bloco
como veredito. A leitura de imagem diz se o elemento aparece na foto, não se
ele atende à norma — confundir as duas coisas é exatamente o falso "conforme"
que a regra nº5 do CLAUDE.md chama de erro mais grave.
"""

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
    # Sem chave do Gemini o campo nem chega. O laudo não pode mostrar uma
    # seção vazia sugerindo que a análise rodou e não achou nada.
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
    # Se esta frase sumir, o laudo passa a insinuar que a leitura de imagem
    # pesa no número — e ela não pesa.
    html = laudo({"tem_rampa": False, "tem_degrau_entrada": True,
                  "tem_corrimao": False, "tem_piso_tatil_alerta": False,
                  "obstaculos_na_calcada": True, "confianca": "baixa"})
    assert "não entra" in html or "Nenhum deles entra no índice" in html


def test_campo_desconhecido_nao_quebra():
    # VLM pode devolver null num campo não obrigatório do esquema.
    html = laudo({"confianca": None})
    assert "<h2>Análise de imagem</h2>" in html
    assert "não informada" in html


# ---------------------------------------------------------------------------
# Sinais novos: conservação, qualidade da foto e confiança baixa
# ---------------------------------------------------------------------------

COMPLETO = {
    "tem_rampa": True, "tem_degrau_entrada": False, "tem_corrimao": True,
    "corrimao_ambos_lados": False, "tem_piso_tatil_alerta": True,
    "tem_piso_tatil_direcional": False, "obstaculos_na_calcada": False,
    "piso_tatil_estado": "desgastado", "qualidade_imagem": "boa",
    "confianca": "alta", "usada_em_criterio": True,
}


def test_mostra_corrimao_dos_dois_lados_separado():
    # A norma exige corrimão dos dois lados; "tem corrimão" sozinho escondia
    # rampa com corrimão de um lado só.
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
    """Regra nº5 no laudo: palpite não vira conformidade nem não conformidade.

    Sem esta frase, o auditor vê os itens em "não avaliado" e não tem como
    saber que foi a leitura que se declarou insegura.
    """
    html = laudo({**COMPLETO, "confianca": "baixa", "usada_em_criterio": False})
    assert "Nenhum critério do índice foi preenchido" in html
    assert "baixa" in html


def test_o_bloco_continua_sem_dizer_conforme():
    html = laudo({**COMPLETO, "qualidade_imagem": "escura"})
    inicio = html.index("<h2>Análise de imagem</h2>")
    fim = html.index("Detalhamento por critério")
    assert "conforme" not in html[inicio:fim].lower()
