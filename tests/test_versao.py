"""
Testes da identificação de versão.

O que estes testes protegem: o endpoint /api/versao nunca pode inventar um
hash nem quebrar. Versão errada leva a depurar código que não está no ar.
"""

import pytest

from app import versao


SHA = "3f2a1b9c4d5e6f708192a3b4c5d6e7f809a1b2c3"


@pytest.fixture(autouse=True)
def ambiente_limpo(monkeypatch, tmp_path):
    """Isola os testes do ambiente real: nem AXIS_COMMIT, nem Space, nem .git.

    Sem isto, rodar o pytest dentro de um clone git já faria os testes lerem o
    commit da máquina — e o teste do caso "desconhecido" tentaria a rede.
    """
    monkeypatch.delenv("AXIS_COMMIT", raising=False)
    monkeypatch.delenv("SPACE_ID", raising=False)
    monkeypatch.setattr(versao, "BASE", tmp_path)
    monkeypatch.setattr(versao, "_sha_hf", None)
    monkeypatch.setattr(versao, "_hf_consultado", False)


def escrever(caminho, conteudo):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(conteudo, encoding="utf-8")


# ---------------------------------------------------------------------------
# 1. Sem fonte nenhuma: admite que não sabe
# ---------------------------------------------------------------------------

def test_sem_fonte_nao_inventa_commit():
    dados = versao.atual("0.1.0")
    assert dados["commit"] is None
    assert dados["commit_curto"] is None
    assert dados["fonte"] == "desconhecido"


def test_sempre_devolve_a_versao_do_app():
    assert versao.atual("9.9.9")["versao"] == "9.9.9"


def test_saida_e_serializavel_em_json():
    import json
    json.dumps(versao.atual("0.1.0"))


# ---------------------------------------------------------------------------
# 2. AXIS_COMMIT (build arg) tem prioridade sobre tudo
# ---------------------------------------------------------------------------

def test_variavel_de_ambiente_e_usada(monkeypatch):
    monkeypatch.setenv("AXIS_COMMIT", SHA)
    dados = versao.atual("0.1.0")
    assert dados["commit"] == SHA
    assert dados["commit_curto"] == SHA[:7]
    assert dados["fonte"] == "build"


def test_variavel_de_ambiente_vence_o_git(monkeypatch, tmp_path):
    escrever(tmp_path / ".git" / "HEAD", SHA + "\n")
    monkeypatch.setenv("AXIS_COMMIT", "b" * 40)
    assert versao.atual("0.1.0")["commit"] == "b" * 40


@pytest.mark.parametrize("lixo", ["", "   ", "desconhecido", "zzz", "abc"])
def test_variavel_com_valor_invalido_e_ignorada(monkeypatch, lixo):
    monkeypatch.setenv("AXIS_COMMIT", lixo)
    assert versao.atual("0.1.0")["fonte"] == "desconhecido"


def test_aceita_sha_curto(monkeypatch):
    monkeypatch.setenv("AXIS_COMMIT", "3f2a1b9")
    assert versao.atual("0.1.0")["commit"] == "3f2a1b9"


# ---------------------------------------------------------------------------
# 3. Leitura do .git — sem chamar o binário `git`, que não existe na imagem
# ---------------------------------------------------------------------------

def test_head_destacado(tmp_path):
    escrever(tmp_path / ".git" / "HEAD", SHA + "\n")
    dados = versao.atual("0.1.0")
    assert dados["commit"] == SHA
    assert dados["fonte"] == "git"


def test_head_apontando_para_ref_solta(tmp_path):
    escrever(tmp_path / ".git" / "HEAD", "ref: refs/heads/main\n")
    escrever(tmp_path / ".git" / "refs" / "heads" / "main", SHA + "\n")
    assert versao.atual("0.1.0")["commit"] == SHA


def test_head_apontando_para_ref_empacotada(tmp_path):
    # Depois de um `git gc` as refs saem de refs/heads/ e vão para packed-refs.
    escrever(tmp_path / ".git" / "HEAD", "ref: refs/heads/main\n")
    escrever(tmp_path / ".git" / "packed-refs",
             "# pack-refs with: peeled fully-peeled sorted\n"
             f"{'c' * 40} refs/heads/outra\n"
             f"{SHA} refs/heads/main\n"
             f"{'d' * 40} refs/tags/v1\n"
             f"^{'e' * 40}\n")
    assert versao.atual("0.1.0")["commit"] == SHA


def test_ref_inexistente_nao_quebra(tmp_path):
    escrever(tmp_path / ".git" / "HEAD", "ref: refs/heads/fantasma\n")
    assert versao.atual("0.1.0")["fonte"] == "desconhecido"


def test_git_de_worktree(tmp_path):
    # Em worktree, .git é um ARQUIVO que aponta para o diretório real.
    real = tmp_path / "outro_lugar"
    escrever(real / "HEAD", SHA + "\n")
    escrever(tmp_path / ".git", f"gitdir: {real}\n")
    assert versao.atual("0.1.0")["commit"] == SHA


def test_git_corrompido_nao_quebra(tmp_path):
    escrever(tmp_path / ".git" / "HEAD", "ref: refs/heads/main\n")
    escrever(tmp_path / ".git" / "refs" / "heads" / "main", "não é um sha\n")
    assert versao.atual("0.1.0")["fonte"] == "desconhecido"


# ---------------------------------------------------------------------------
# 4. Hugging Face: só consulta a rede dentro de um Space
# ---------------------------------------------------------------------------

def test_sem_space_id_nao_toca_na_rede(monkeypatch):
    def explodir(*args, **kwargs):
        raise AssertionError("não deveria chamar a rede fora de um Space")

    monkeypatch.setattr(versao, "_consultar_hub", explodir)
    assert versao.atual("0.1.0")["fonte"] == "desconhecido"


def test_commit_em_execucao_vem_do_hub(monkeypatch):
    monkeypatch.setenv("SPACE_ID", "ifc/axis")
    monkeypatch.setattr(versao, "_consultar_hub",
                        lambda espaco: {"sha": "a" * 40,
                                        "runtime": {"sha": SHA}})
    dados = versao.atual("0.1.0")
    # O que interessa é o commit em execução (runtime), não o topo do repo:
    # entre o push e o fim do rebuild os dois são diferentes.
    assert dados["commit"] == SHA
    assert dados["fonte"] == "hugging_face"
    assert dados["space"] == "ifc/axis"


def test_hub_sem_runtime_usa_o_commit_do_repo(monkeypatch):
    monkeypatch.setenv("SPACE_ID", "ifc/axis")
    monkeypatch.setattr(versao, "_consultar_hub", lambda espaco: {"sha": SHA})
    assert versao.atual("0.1.0")["commit"] == SHA


def test_hub_indisponivel_nao_quebra(monkeypatch):
    monkeypatch.setenv("SPACE_ID", "ifc/axis")
    monkeypatch.setattr(versao, "_consultar_hub",
                        lambda espaco: (_ for _ in ()).throw(OSError("timeout")))
    assert versao.atual("0.1.0")["fonte"] == "desconhecido"


def test_hub_e_consultado_uma_vez_so(monkeypatch):
    monkeypatch.setenv("SPACE_ID", "ifc/axis")
    chamadas = []

    def contar(espaco):
        chamadas.append(espaco)
        return {"runtime": {"sha": SHA}}

    monkeypatch.setattr(versao, "_consultar_hub", contar)
    versao.atual("0.1.0")
    versao.atual("0.1.0")
    # O commit só muda com rebuild, e rebuild reinicia o processo.
    assert chamadas == ["ifc/axis"]


def test_falha_no_hub_nao_fica_em_cache(monkeypatch):
    monkeypatch.setenv("SPACE_ID", "ifc/axis")
    chamadas = []

    def instavel(espaco):
        chamadas.append(espaco)
        if len(chamadas) == 1:
            raise OSError("timeout")
        return {"runtime": {"sha": SHA}}

    monkeypatch.setattr(versao, "_consultar_hub", instavel)
    assert versao.atual("0.1.0")["commit"] is None
    assert versao.atual("0.1.0")["commit"] == SHA
