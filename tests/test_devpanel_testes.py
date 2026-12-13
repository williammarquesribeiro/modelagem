"""Execução dos testes da etapa: leitura do resumo do pytest e registro com commit."""
import pytest

from devpanel.models import ExecucaoTeste
from devpanel.runner import parse_summary, run_tests
from devpanel.store import ProcessoErro
from tests.devpanel_helpers import em_construcao, escrever_teste, make_store


def test_resumo_do_pytest_e_lido():
    r = parse_summary("...F\n1 failed, 2 passed in 1.25s\n")
    assert r["passed"] == 2 and r["failed"] == 1 and r["duracao"] == 1.25


def test_resumo_sem_linha_final_zera_contagens():
    r = parse_summary("nada aqui")
    assert r["passed"] == 0 and r["failed"] == 0


def test_rodar_testes_que_passam(tmp_path):
    escrever_teste(tmp_path, "tests/test_ok.py", "def test_a():\n    assert True\n")
    run = run_tests(["tests/test_ok.py"], repo=tmp_path)
    assert run.resultado == "passou" and run.passaram == 1 and run.falharam == 0


def test_rodar_testes_que_falham(tmp_path):
    escrever_teste(tmp_path, "tests/test_ruim.py", "def test_b():\n    assert False\n")
    run = run_tests(["tests/test_ruim.py"], repo=tmp_path)
    assert run.resultado == "falhou" and run.falharam == 1


def test_definir_testes_recusa_arquivo_inexistente(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    with pytest.raises(ProcessoErro, match="não existe"):
        s.definir_testes(e.id, ["tests/nao_existe.py"])


def test_definir_testes_existentes_e_registrar_execucao_usa_a_revisao(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    escrever_teste(s.root, "tests/test_ok.py", "def test_a():\n    assert True\n")
    s.definir_testes(e.id, ["tests/test_ok.py"])
    assert s.load(e.id).testes.arquivos == ["tests/test_ok.py"]
    run = s.registrar_execucao(e.id, ExecucaoTeste(quando="agora", passaram=1, total=1))
    assert run.revisao == 1


def test_teste_manual_grava_tipo_manual(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    run = s.registrar_teste_manual(e.id, "conferi a tela", "passou")
    assert run.tipo == "manual" and run.passaram == 1
