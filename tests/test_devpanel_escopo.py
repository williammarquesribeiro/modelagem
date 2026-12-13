"""Edição de escopo: só em backlog e proposta, com controle de conflito e reconciliação de tarefas."""
import pytest

from devpanel.store import ConflitoEdicao, ProcessoErro, TransicaoInvalida
from tests.devpanel_helpers import criar_proposta, em_construcao, make_store


def test_editar_proposta_muda_campos_sem_aprovar(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    s.editar_escopo("E01", {"objetivo": "novo objetivo", "entra": ["item 1", "item 2"]}, ator="usuario")
    e = s.load("E01")
    assert e.objetivo == "novo objetivo"
    assert e.escopo.entra == ["item 1", "item 2"]
    assert e.estado == "proposta"
    assert e.aprovacoes.escopo is None
    ultimo = s.history("E01")[-1]
    assert ultimo.evento == "escopo_editado"
    assert "entra: +2 -1" in ultimo.detalhe


def test_editar_depois_da_aprovacao_e_recusado(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    s.aprovar_escopo("E01")
    with pytest.raises(TransicaoInvalida, match="reabra"):
        s.editar_escopo("E01", {"objetivo": "tarde demais"})


def test_conflito_quando_a_etapa_mudou_no_disco(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    base = s.escopo_snapshot(s.load("E01"))
    s.editar_escopo("E01", {"objetivo": "alteração de outro"})      # simula o assistente mexendo antes
    with pytest.raises(ConflitoEdicao) as info:
        s.editar_escopo("E01", {"objetivo": "minha edição"}, base=base)
    assert "objetivo" in info.value.campos
    assert s.load("E01").objetivo == "alteração de outro"


def test_sobrescrever_mesmo_assim_com_forcar(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    base = s.escopo_snapshot(s.load("E01"))
    s.editar_escopo("E01", {"objetivo": "alteração de outro"})
    s.editar_escopo("E01", {"objetivo": "minha edição"}, base=base, forcar=True)
    assert s.load("E01").objetivo == "minha edição"


def test_reconciliacao_mantem_id_e_nao_reaproveita_ids_removidos(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)                                   # T1 "tarefa A", T2 "tarefa B"
    s.editar_escopo("E01", {"tarefas_pendentes": ["tarefa B", "tarefa C"]})
    tarefas = {t.texto: t.id for t in s.load("E01").tarefas}
    assert tarefas == {"tarefa B": "T2", "tarefa C": "T3"}   # B manteve T2; A (T1) saiu
    s.editar_escopo("E01", {"tarefas_pendentes": ["tarefa A"]})
    assert {t.texto: t.id for t in s.load("E01").tarefas} == {"tarefa A": "T4"}   # T1 não é reaproveitado


def test_edicao_que_deixa_proposta_incompleta_e_recusada_e_nada_muda(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    antes = s.load("E01").model_dump()
    with pytest.raises(ProcessoErro, match="proposta incompleta"):
        s.editar_escopo("E01", {"entra": []})
    assert s.load("E01").model_dump() == antes


def test_tarefa_feita_nunca_e_removida_pela_edicao(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    s.complete_task(e.id, "T1")
    # a edição só vale em backlog/proposta; por isso a regra de preservação é checada via reconciliação direta
    etapa = s.load("E01")
    etapa.estado = "proposta"
    s._reconciliar_tarefas(etapa, ["tarefa B nova"])
    assert any(t.id == "T1" and t.feito for t in etapa.tarefas)
