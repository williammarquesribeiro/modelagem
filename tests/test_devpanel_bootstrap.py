"""Bootstrap: a aprovação do escopo da E01 foi dada no chat e é registrada por uma função restrita, usada uma vez."""
import pytest
import typer.main

from devpanel import cli
from devpanel.store import ProcessoErro, TransicaoInvalida, bootstrap_aprovar_escopo_e01
from tests.devpanel_helpers import criar_proposta, make_store


def test_bootstrap_aprova_a_e01_uma_vez(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    e = bootstrap_aprovar_escopo_e01(s, "aprovado no chat (bootstrap)")
    assert e.estado == "escopo_aprovado"
    assert e.aprovacoes.escopo.por == "usuario"
    assert s.history("E01")[-1].evento == "escopo_aprovado_bootstrap"
    with pytest.raises(TransicaoInvalida):
        bootstrap_aprovar_escopo_e01(s, "de novo")


def test_bootstrap_sem_e01_recusado(tmp_path):
    s = make_store(tmp_path)
    with pytest.raises(ProcessoErro, match="não existe"):
        bootstrap_aprovar_escopo_e01(s, "aprovado")


def test_bootstrap_nunca_toca_em_outra_etapa(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    criar_proposta(s, "Outra")
    bootstrap_aprovar_escopo_e01(s, "aprovado no chat (bootstrap)")
    assert s.load("E01").estado == "escopo_aprovado"
    assert s.load("E02").estado == "proposta"


def test_bootstrap_nao_existe_na_cli():
    comandos = typer.main.get_command(cli.app)
    nomes = set(comandos.commands)
    assert not any("aprov" in n for n in nomes)
    assert "bootstrap" not in nomes
