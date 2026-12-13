"""Dependências reais entre etapas, bloqueios externos, dependências entre tarefas e detecção de ciclo."""
import pytest

from devpanel.grafo import achar_ciclo
from devpanel.models import USUARIO
from devpanel.store import PermissaoNegada, ProcessoErro, TransicaoInvalida
from tests.devpanel_helpers import SPEC, criar_proposta, em_construcao, make_store, pronta_para_entrega


def aprovar_etapa_inteira(s, eid):
    """Leva uma etapa até aprovada, pelos caminhos válidos."""
    s.aprovar_escopo(eid)
    s.iniciar_construcao(eid)
    pronta_para_entrega(s, eid)
    s.pedir_aprovacao_entrega(eid)
    s.aprovar_entrega(eid)


def test_grafo_sem_ciclo():
    assert achar_ciclo({"E01": [], "E02": ["E01"], "E03": ["E02", "E01"]}) is None


def test_grafo_com_ciclo_e_devolvido():
    ciclo = achar_ciclo({"E01": ["E02"], "E02": ["E03"], "E03": ["E01"]})
    assert ciclo and ciclo[0] == ciclo[-1]


def test_etapa_nao_pode_depender_de_si_mesma(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    with pytest.raises(ProcessoErro, match="si mesma"):
        s.definir_dependencias("E01", ["E01"])


def test_dependencia_de_etapa_inexistente_e_recusada(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    with pytest.raises(ProcessoErro, match="não existe"):
        s.definir_dependencias("E01", ["E09"])


def test_dependencia_circular_entre_etapas_e_recusada(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    criar_proposta(s, "Segunda")
    s.definir_dependencias("E02", ["E01"])
    with pytest.raises(ProcessoErro, match="circular"):
        s.definir_dependencias("E01", ["E02"])


def test_nao_inicia_enquanto_a_dependencia_nao_esta_aprovada(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    criar_proposta(s, "Dependente")
    s.definir_dependencias("E02", ["E01"])
    s.aprovar_escopo("E02")
    with pytest.raises(TransicaoInvalida, match="dependências pendentes: E01"):
        s.iniciar_construcao("E02")
    aprovar_etapa_inteira(s, "E01")
    assert s.iniciar_construcao("E02").estado == "em_construcao"


def test_dependencia_externa_so_se_resolve_pelo_dono(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    x = s.criar_externo("Aprovação da conta", "espera fora")
    s.definir_dependencias("E01", [], [x.id])
    with pytest.raises(PermissaoNegada):
        s.resolver_externo(x.id, ator="claude")
    s.resolver_externo(x.id, comentario="chegou", ator=USUARIO)
    assert s.pendencias_dependencia(s.load("E01")) == []


def test_externo_inexistente_e_recusado(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    with pytest.raises(ProcessoErro, match="X09"):
        s.definir_dependencias("E01", [], ["X09"])


def test_reabrir_externo_exige_motivo(tmp_path):
    s = make_store(tmp_path)
    x = s.criar_externo("Conta")
    s.resolver_externo(x.id)
    with pytest.raises(ProcessoErro, match="motivo"):
        s.reabrir_externo(x.id, " ")
    assert s.reabrir_externo(x.id, "voltou a faltar").resolvido is False


def test_tarefa_so_depende_de_tarefa_da_mesma_etapa(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    with pytest.raises(ProcessoErro, match="não pode depender"):
        s.definir_dependencia_tarefa(e.id, "T1", ["T9"])


def test_dependencia_circular_entre_tarefas_e_recusada(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    s.definir_dependencia_tarefa(e.id, "T2", ["T1"])
    with pytest.raises(ProcessoErro, match="circular"):
        s.definir_dependencia_tarefa(e.id, "T1", ["T2"])


def test_reabrir_etapa_avisa_quem_depende_dela(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    criar_proposta(s, "Dependente")
    s.definir_dependencias("E02", ["E01"])
    aprovar_etapa_inteira(s, "E01")
    aprovar_etapa_inteira(s, "E02")
    avisos = s.reabrir("E01", "mudou o escopo")
    assert avisos and "E02" in avisos[0]


def test_definir_dependencias_de_etapa_aprovada_e_recusado(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    aprovar_etapa_inteira(s, "E01")
    with pytest.raises(TransicaoInvalida):
        s.definir_dependencias("E01", [])
