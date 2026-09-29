"""
Retentativa da camada de visão em falha transitória.

O que estes testes protegem: no primeiro uso real da bancada, as 7 fotos do
IFC falharam em sequência com HTTP 503 "high demand". Havia retentativa, mas
sem espera nenhuma entre as tentativas — contra sobrecarga de servidor, as
duas chamadas falham no mesmo milissegundo.

O outro lado importa igual: erro permanente (chave errada, modelo inexistente)
NÃO pode ser repetido. Repetir prende o auditor em campo esperando por algo
que não vai mudar.
"""

import urllib.error

import pytest

from app import vision


class RespostaFalsa:
    """Resposta do urlopen com o JSON que o Gemini devolveria."""

    def __init__(self, texto):
        self._texto = texto

    def read(self):
        import json
        return json.dumps(
            {"candidates": [{"content": {"parts": [{"text": self._texto}]}}]}
        ).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def erro_http(codigo, cabecalhos=None):
    return urllib.error.HTTPError(
        "https://exemplo", codigo, "erro", cabecalhos or {}, None)


@pytest.fixture
def sem_espera(monkeypatch):
    """Neutraliza o sleep: o teste mede a POLÍTICA, não o relógio."""
    import time as _t
    dormidas = []
    monkeypatch.setattr(_t, "sleep", dormidas.append)
    return dormidas


@pytest.fixture
def foto(tmp_path):
    from PIL import Image
    caminho = tmp_path / "f.jpg"
    Image.new("RGB", (40, 40), (128, 128, 128)).save(caminho)
    return caminho


def test_503_e_repetido_com_espera_e_depois_da_certo(monkeypatch, foto, sem_espera):
    tentativas = []

    def falso_urlopen(req, timeout=None):
        tentativas.append(1)
        if len(tentativas) < 3:
            raise erro_http(503)
        return RespostaFalsa('{"tem_rampa": true, "tem_degrau_entrada": false,'
                             ' "tem_corrimao": false, "tem_piso_tatil_alerta":'
                             ' false, "tem_sia": false, "confianca": "alta"}')

    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen", falso_urlopen)
    r = vision.detectar([foto], api_key="k")

    assert "erro" not in r
    assert r["tem_rampa"] is True
    assert len(tentativas) == 3
    assert sem_espera, "repetiu sem esperar — é isso que não resolve um 503"


def test_espera_cresce_entre_as_tentativas(monkeypatch, foto, sem_espera):
    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda req, timeout=None: (_ for _ in ()).throw(erro_http(503)))
    r = vision.detectar([foto], api_key="k")

    assert "erro" in r and "503" in r["erro"]
    assert len(sem_espera) == len(vision.ESPERAS)
    assert sem_espera == sorted(sem_espera), "a espera tem que crescer"


@pytest.mark.parametrize("codigo", [400, 401, 403, 404])
def test_erro_permanente_nao_e_repetido(codigo, monkeypatch, foto, sem_espera):
    """Chave errada e modelo inexistente não melhoram com insistência."""
    chamadas = []

    def falso_urlopen(req, timeout=None):
        chamadas.append(1)
        raise erro_http(codigo)

    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen", falso_urlopen)
    r = vision.detectar([foto], api_key="k")

    assert "erro" in r and str(codigo) in r["erro"]
    assert len(chamadas) == 1
    assert not sem_espera, "não pode fazer o auditor esperar por erro permanente"


def test_429_de_cota_tambem_e_repetido(monkeypatch, foto, sem_espera):
    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda req, timeout=None: (_ for _ in ()).throw(erro_http(429)))
    vision.detectar([foto], api_key="k")
    assert sem_espera, "429 é cota por minuto — passa sozinho, vale repetir"


def test_retry_after_do_servidor_e_respeitado_com_teto(monkeypatch, foto, sem_espera):
    """Quando o servidor diz quanto esperar, ele sabe melhor — até um limite."""
    import urllib.request
    monkeypatch.setattr(
        urllib.request, "urlopen",
        lambda req, timeout=None: (_ for _ in ()).throw(
            erro_http(503, {"Retry-After": "900"})))
    vision.detectar([foto], api_key="k")
    assert max(sem_espera) <= 30, "não podemos virar reféns do Retry-After"


def test_falha_transitoria_nunca_derruba_a_auditoria(monkeypatch, foto, sem_espera):
    """Contrato do módulo: devolve dicionário com 'erro', nunca levanta."""
    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda req, timeout=None: (_ for _ in ()).throw(
                            OSError("rede caiu")))
    r = vision.detectar([foto], api_key="k")
    assert "erro" in r
