"""Grafo de dependências: ciclos e diagrama."""
from devpanel.grafo import achar_ciclo, mermaid


def test_sem_nos_nao_ha_ciclo():
    assert achar_ciclo({}) is None


def test_dependencia_fora_do_grafo_e_ignorada():
    assert achar_ciclo({"E01": ["E99"]}) is None


def test_ciclo_de_dois_nos_e_achado():
    assert achar_ciclo({"A": ["B"], "B": ["A"]}) == ["A", "B", "A"]


def test_no_ja_visitado_sem_ciclo_nao_gera_falso_positivo():
    assert achar_ciclo({"A": ["C"], "B": ["C"], "C": []}) is None


def test_mermaid_desenha_nos_e_setas_de_dependencia_para_dependente():
    texto = mermaid({"E01": 'Base "x"', "E02": "Dependente"}, [("E02", "E01")])
    assert texto.startswith("graph LR")
    assert 'E01["E01 · Base \'x\'"]' in texto
    assert "E01 --> E02" in texto
