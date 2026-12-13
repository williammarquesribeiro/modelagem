"""Bloqueio: etapa já desenvolvida que espera algo de fora. Não é dependência."""
import pytest

from devpanel.models import ASSISTENTE, USUARIO
from devpanel.store import PermissaoNegada, ProcessoErro, TransicaoInvalida
from tests.devpanel_helpers import criar_proposta, em_construcao, make_store


def test_bloquear_e_retomar_quando_o_externo_e_resolvido(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    x = s.criar_externo("Resposta do parceiro")
    b = s.bloquear(e.id, "espera o parceiro", [x.id])
    assert b.estado == "bloqueada" and b.bloqueio.aguardando == [x.id]
    with pytest.raises(TransicaoInvalida, match="pendente"):
        s.retomar(e.id)
    s.resolver_externo(x.id, ator=USUARIO)
    retomada = s.retomar(e.id)
    assert retomada.estado == "em_construcao" and retomada.bloqueio is None


def test_bloquear_exige_motivo_e_ao_menos_um_item(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    x = s.criar_externo("Conta")
    with pytest.raises(ProcessoErro, match="motivo"):
        s.bloquear(e.id, " ", [x.id])
    with pytest.raises(ProcessoErro, match="ao menos um item"):
        s.bloquear(e.id, "motivo", [])


def test_item_invalido_e_recusado(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    with pytest.raises(ProcessoErro, match="inválido"):
        s.bloquear(e.id, "motivo", ["Z1"])
    with pytest.raises(ProcessoErro, match="tarefa inexistente"):
        s.bloquear(e.id, "motivo", ["T9"])
    with pytest.raises(ProcessoErro, match="etapa inexistente"):
        s.bloquear(e.id, "motivo", ["E99"])


def test_nao_bloqueia_se_tudo_ja_esta_resolvido(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    s.complete_task(e.id, "T1")
    with pytest.raises(ProcessoErro, match="já estão resolvidos"):
        s.bloquear(e.id, "motivo", ["T1"])


def test_bloquear_so_a_partir_de_construcao_ou_teste(tmp_path):
    s = make_store(tmp_path)
    e = criar_proposta(s)
    x = s.criar_externo("Conta")
    with pytest.raises(TransicaoInvalida, match="em_construcao ou em_teste"):
        s.bloquear(e.id, "motivo", [x.id])


def test_assistente_nao_resolve_externo(tmp_path):
    s = make_store(tmp_path)
    x = s.criar_externo("Conta")
    with pytest.raises(PermissaoNegada):
        s.resolver_externo(x.id, ator=ASSISTENTE)


def test_bloqueio_liberado_por_tarefa_da_propria_etapa(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    s.bloquear(e.id, "espera a T2 ser verificada", ["T2"])
    assert s.liberada(s.load(e.id)) is False
    s.complete_task(e.id, "T2")             # tarefas podem ser concluídas enquanto a etapa está bloqueada
    assert s.liberada(s.load(e.id)) is True
    assert s.retomar(e.id).estado == "em_construcao"


def test_bloqueio_por_etapa_aprovada(tmp_path):
    s = make_store(tmp_path)
    a = criar_proposta(s, "Base")
    e = em_construcao(s, "Dependente")
    s.bloquear(e.id, "espera a base", [a.id])
    assert s.liberada(s.load(e.id)) is False


def test_bloqueio_e_mostrado_no_historico(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    x = s.criar_externo("Conta")
    s.bloquear(e.id, "espera a conta", [x.id])
    assert s.history(e.id)[-1].evento == "estado_bloqueada"
