"""Transições: o fluxo feliz e cada recusa do processo."""
import pytest

from devpanel.models import ASSISTENTE, USUARIO
from devpanel.store import PermissaoNegada, ProcessoErro, TransicaoInvalida
from tests.devpanel_helpers import criar_proposta, em_construcao, make_store, pronta_para_entrega


def test_fluxo_completo_ate_aprovada(tmp_path):
    s = make_store(tmp_path)
    e = criar_proposta(s)
    assert e.estado == "proposta"
    s.aprovar_escopo(e.id)
    s.iniciar_construcao(e.id)
    pronta_para_entrega(s, e.id)
    assert s.load(e.id).estado == "em_teste"
    s.pedir_aprovacao_entrega(e.id)
    assert s.load(e.id).estado == "aguardando_aprovacao"
    s.aprovar_entrega(e.id, comentario="entregue")
    final = s.load(e.id)
    assert final.estado == "aprovada"
    assert final.aprovacoes.entrega.por == USUARIO


def test_assistente_nao_aprova_escopo(tmp_path):
    s = make_store(tmp_path)
    e = criar_proposta(s)
    with pytest.raises(PermissaoNegada):
        s.transition(e.id, "escopo_aprovado", ASSISTENTE)
    assert s.load(e.id).estado == "proposta"


def test_assistente_nao_aprova_entrega(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    pronta_para_entrega(s, e.id)
    s.pedir_aprovacao_entrega(e.id)
    with pytest.raises(PermissaoNegada):
        s.transition(e.id, "aprovada", ASSISTENTE)
    assert s.load(e.id).estado == "aguardando_aprovacao"


def test_aprovacao_de_escopo_registra_o_dono(tmp_path):
    s = make_store(tmp_path)
    e = s.aprovar_escopo(criar_proposta(s).id, comentario="ok")
    assert e.aprovacoes.escopo.por == USUARIO
    assert e.aprovacoes.escopo.comentario == "ok"


def test_transicao_fora_da_tabela_recusada(tmp_path):
    s = make_store(tmp_path)
    s.create("Ideia", estado="backlog")
    with pytest.raises(TransicaoInvalida, match="não é possível"):
        s.transition("E01", "em_teste", ASSISTENTE)


def test_nao_se_constroi_sem_escopo_aprovado(tmp_path):
    s = make_store(tmp_path)
    e = criar_proposta(s)
    with pytest.raises(TransicaoInvalida):
        s.iniciar_construcao(e.id)


def test_proposta_incompleta_nao_e_criada(tmp_path):
    s = make_store(tmp_path)
    with pytest.raises(ProcessoErro, match="proposta incompleta"):
        s.create("Sem escopo", estado="proposta",
                 spec={"objetivo": "x", "tarefas": ["a"], "criterios_aceite": ["c"]})


def test_em_teste_exige_tarefas_feitas(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    with pytest.raises(TransicaoInvalida, match="tarefas não concluídas"):
        s.enviar_para_teste(e.id)


def test_cancelar_exige_motivo_e_so_o_dono_cancela(tmp_path):
    s = make_store(tmp_path)
    e = criar_proposta(s)
    with pytest.raises(PermissaoNegada):
        s.transition(e.id, "cancelada", ASSISTENTE, "motivo")
    with pytest.raises(ProcessoErro, match="motivo"):
        s.cancelar(e.id, "   ")
    assert s.cancelar(e.id, "não vale mais").estado == "cancelada"


def test_cancelada_nao_sai_do_estado(tmp_path):
    s = make_store(tmp_path)
    e = criar_proposta(s)
    s.cancelar(e.id, "fora")
    with pytest.raises(TransicaoInvalida):
        s.aprovar_escopo(e.id)


def test_reprovar_exige_motivo(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    pronta_para_entrega(s, e.id)
    s.pedir_aprovacao_entrega(e.id)
    with pytest.raises(ProcessoErro, match="motivo"):
        s.reprovar_entrega(e.id, "")
    reprovada = s.reprovar_entrega(e.id, "faltou o caso de borda")
    assert reprovada.estado == "reprovada"
    assert reprovada.reprovacoes[-1].motivo == "faltou o caso de borda"


def test_reprovada_volta_a_construcao_em_nova_revisao(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    pronta_para_entrega(s, e.id)
    s.pedir_aprovacao_entrega(e.id)
    s.reprovar_entrega(e.id, "refazer")
    volta = s.iniciar_construcao(e.id)
    assert volta.estado == "em_construcao"
    assert volta.revisao == 2


def test_reabrir_aprovada_incrementa_revisao_e_guarda_aprovacoes(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    pronta_para_entrega(s, e.id)
    s.pedir_aprovacao_entrega(e.id)
    s.aprovar_entrega(e.id)
    with pytest.raises(ProcessoErro, match="motivo"):
        s.reabrir(e.id, "")
    s.reabrir(e.id, "mudou o escopo")
    depois = s.load(e.id)
    assert depois.estado == "proposta"
    assert depois.revisao == 2
    assert depois.aprovacoes.escopo is None and depois.aprovacoes.entrega is None
    assert len(depois.aprovacoes_anteriores) == 1
