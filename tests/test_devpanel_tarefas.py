"""Tarefas: criação, conclusão pelo assistente, verificação manual pelo dono e reabertura."""
import pytest

from devpanel.models import ASSISTENTE, USUARIO
from devpanel.store import PermissaoNegada, ProcessoErro, TransicaoInvalida
from tests.devpanel_helpers import criar_proposta, em_construcao, make_store, pronta_para_entrega


def test_adicionar_tarefa_em_construcao(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    t = s.add_task(e.id, "tarefa nova")
    assert t.id == "T3" and not t.feito


def test_nao_adiciona_tarefa_em_teste(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    pronta_para_entrega(s, e.id)
    with pytest.raises(TransicaoInvalida):
        s.add_task(e.id, "tarde")


def test_concluir_tarefa_exige_construcao(tmp_path):
    s = make_store(tmp_path)
    e = criar_proposta(s)
    with pytest.raises(TransicaoInvalida, match="construção"):
        s.complete_task(e.id, "T1")


def test_concluir_tarefa_registra_quem_fez(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    t = s.complete_task(e.id, "T1", ator=ASSISTENTE)
    assert t.feito and t.feita_por == ASSISTENTE and t.concluida_em


def test_tarefa_so_conclui_depois_da_que_a_bloqueia(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    s.definir_dependencia_tarefa(e.id, "T2", ["T1"])
    with pytest.raises(TransicaoInvalida, match="depende de T1"):
        s.complete_task(e.id, "T2")
    s.complete_task(e.id, "T1")
    assert s.complete_task(e.id, "T2").feito


def test_verificacao_manual_so_o_dono_registra(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    with pytest.raises(PermissaoNegada):
        s.registrar_verificacao(e.id, "T1", "passou", "viu", ator=ASSISTENTE)


def test_verificacao_passou_conclui_a_tarefa_e_grava_teste_manual(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    t = s.registrar_verificacao(e.id, "T1", "passou", "tempo de 3 s", ator=USUARIO)
    assert t.feito and t.feita_por == USUARIO
    run = s.load(e.id).testes.execucoes[-1]
    assert run.tipo == "manual" and run.resultado == "passou" and run.revisao == 1


def test_verificacao_falhou_mantem_a_tarefa_pendente(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    t = s.registrar_verificacao(e.id, "T1", "falhou", "demorou 40 s")
    assert not t.feito
    assert t.verificacoes[-1].resultado == "falhou"
    assert s.load(e.id).testes.execucoes[-1].resultado == "falhou"


def test_verificacao_exige_o_que_foi_visto(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    with pytest.raises(ProcessoErro, match="o que você viu"):
        s.registrar_verificacao(e.id, "T1", "passou", "   ")


def test_verificacao_so_em_construcao(tmp_path):
    s = make_store(tmp_path)
    e = criar_proposta(s)
    with pytest.raises(TransicaoInvalida):
        s.registrar_verificacao(e.id, "T1", "passou", "viu")


def test_reabrir_tarefa_exige_motivo_e_dono(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    s.complete_task(e.id, "T1")
    with pytest.raises(PermissaoNegada):
        s.reabrir_tarefa(e.id, "T1", "motivo", ator=ASSISTENTE)
    with pytest.raises(ProcessoErro, match="motivo"):
        s.reabrir_tarefa(e.id, "T1", " ")


def test_reabrir_tarefa_recusa_se_outra_feita_depende_dela(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    s.definir_dependencia_tarefa(e.id, "T2", ["T1"])
    s.complete_task(e.id, "T1")
    s.complete_task(e.id, "T2")
    with pytest.raises(TransicaoInvalida, match="pré-requisito"):
        s.reabrir_tarefa(e.id, "T1", "errei")
    t = s.reabrir_tarefa(e.id, "T2", "errei na T2")
    assert not t.feito
    assert s.reabrir_tarefa(e.id, "T1", "errei").feito is False


def test_tarefa_inexistente_e_recusada(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    with pytest.raises(ProcessoErro, match="não existe"):
        s.complete_task(e.id, "T99")


def test_corrigir_texto_de_tarefa_grava_o_antigo_e_o_novo_no_historico(tmp_path):
    s = make_store(tmp_path)
    em_construcao(s)
    s.corrigir_texto_tarefa("E01", "T1", "  texto novo  ", "erro de digitação")
    assert s.load("E01").tarefas[0].texto == "texto novo"
    evento = [ev for ev in s.history("E01") if ev.evento == "tarefa_texto_corrigido"][-1]
    assert "'tarefa A' -> 'texto novo'" in evento.detalhe and "erro de digitação" in evento.detalhe


def test_corrigir_texto_exige_motivo_e_texto_nao_vazio(tmp_path):
    import pytest
    from devpanel.store import ProcessoErro
    s = make_store(tmp_path)
    em_construcao(s)
    with pytest.raises(ProcessoErro, match="motivo"):
        s.corrigir_texto_tarefa("E01", "T1", "novo", "  ")
    with pytest.raises(ProcessoErro, match="vazio"):
        s.corrigir_texto_tarefa("E01", "T1", " ", "motivo")


def test_corrigir_texto_nao_vale_em_etapa_aprovada(tmp_path):
    import pytest
    from devpanel.store import TransicaoInvalida
    s = make_store(tmp_path)
    e = em_construcao(s)
    pronta_para_entrega(s, e.id)
    s.pedir_aprovacao_entrega(e.id)
    s.aprovar_entrega(e.id)
    with pytest.raises(TransicaoInvalida):
        s.corrigir_texto_tarefa("E01", "T1", "novo", "motivo")
