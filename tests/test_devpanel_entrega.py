"""Gate de entrega: tarefas feitas, teste passando na revisão atual, documentação e verificação completa válida."""
import pytest

from devpanel.models import USUARIO
from devpanel.store import ProcessoErro, TransicaoInvalida
from tests.devpanel_helpers import criar_proposta, em_construcao, make_store, pronta_para_entrega


def test_pedido_de_entrega_recusado_sem_teste_na_revisao(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    s.complete_task(e.id, "T1")
    s.complete_task(e.id, "T2")
    s.set_doc(e.id, texto="doc")
    s.enviar_para_teste(e.id)
    with pytest.raises(TransicaoInvalida, match="teste passando na revisão 1"):
        s.pedir_aprovacao_entrega(e.id)


def test_pedido_de_entrega_recusado_sem_documentacao(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    s.complete_task(e.id, "T1")
    s.complete_task(e.id, "T2")
    s.registrar_teste_manual(e.id, "suite", "passou")
    s.enviar_para_teste(e.id)
    with pytest.raises(TransicaoInvalida, match="documentação"):
        s.pedir_aprovacao_entrega(e.id)


def test_pedido_de_entrega_recusado_sem_verificacao_completa(tmp_path):
    s = make_store(tmp_path, verificacao=lambda: ["não há verificação completa registrada"])
    e = em_construcao(s)
    pronta_para_entrega(s, e.id)
    with pytest.raises(TransicaoInvalida, match="verificação completa"):
        s.pedir_aprovacao_entrega(e.id)


def test_pedido_de_entrega_aceito_quando_tudo_esta_em_ordem(tmp_path):
    s = make_store(tmp_path, verificacao=lambda: [])
    e = em_construcao(s)
    pronta_para_entrega(s, e.id)
    assert s.pedir_aprovacao_entrega(e.id).estado == "aguardando_aprovacao"


def test_teste_de_revisao_anterior_nao_vale_na_nova(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    pronta_para_entrega(s, e.id)
    s.pedir_aprovacao_entrega(e.id)
    s.reprovar_entrega(e.id, "refazer")
    s.iniciar_construcao(e.id)               # nova revisão (2); as tarefas já feitas continuam feitas
    s.set_doc(e.id, texto="doc")
    s.enviar_para_teste(e.id)
    with pytest.raises(TransicaoInvalida, match="revisão 2"):
        s.pedir_aprovacao_entrega(e.id)


def test_progresso_conta_so_o_teste_da_revisao_atual(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    s.registrar_teste_manual(e.id, "primeiro", "passou")
    assert s.progress(s.load(e.id))["teste_passou"] is True
    s.registrar_teste_manual(e.id, "depois", "falhou")
    assert s.progress(s.load(e.id))["teste_passou"] is False   # o último teste da revisão decide


def test_teste_manual_precisa_de_descricao_e_resultado_valido(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    with pytest.raises(ProcessoErro, match="descreva"):
        s.registrar_teste_manual(e.id, " ", "passou")
    with pytest.raises(ProcessoErro, match="passou' ou 'falhou"):
        s.registrar_teste_manual(e.id, "algo", "talvez")


def test_aprovacao_de_entrega_e_so_do_dono(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    pronta_para_entrega(s, e.id)
    s.pedir_aprovacao_entrega(e.id)
    aprovada = s.aprovar_entrega(e.id)
    assert aprovada.estado == "aprovada" and aprovada.aprovacoes.entrega.por == USUARIO
