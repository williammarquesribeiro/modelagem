"""Runner: tempo esgotado e falhas do git não derrubam o painel; o registro sai sempre."""
import subprocess

from devpanel import runner
from tests.devpanel_helpers import escrever_teste


def test_tempo_esgotado_vira_falha_registrada(tmp_path, monkeypatch):
    def expirou(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="pytest", timeout=1)
    monkeypatch.setattr(runner.subprocess, "run", expirou)
    run = runner.run_tests(["tests/x.py"], repo=tmp_path)
    assert run.resultado == "falhou" and run.observacao == "tempo esgotado"


def test_git_indisponivel_nao_quebra_a_leitura(tmp_path, monkeypatch):
    def sem_git(*args, **kwargs):
        raise OSError("git não instalado")
    monkeypatch.setattr(runner.subprocess, "run", sem_git)
    assert runner.git_info(tmp_path) == ("", False)


def test_pasta_sem_git_devolve_sem_commit(tmp_path):
    assert runner.git_info(tmp_path)[0] == ""


def test_teste_que_erra_na_coleta_conta_como_falha(tmp_path):
    escrever_teste(tmp_path, "tests/test_quebrado.py", "import isto_nao_existe_xyz\n")
    run = runner.run_tests(["tests/test_quebrado.py"], repo=tmp_path)
    assert run.resultado == "falhou"


def test_resumo_com_erros_de_coleta_e_pulos():
    r = runner.parse_summary("ruído\n1 error, 2 skipped, 3 passed in 0.5s")
    assert r["errors"] == 1 and r["skipped"] == 2 and r["passed"] == 3
