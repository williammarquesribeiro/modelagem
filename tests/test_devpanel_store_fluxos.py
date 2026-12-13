"""Caminhos de erro e casos de borda do Store, por funcionalidade."""
import pytest

from devpanel.models import ASSISTENTE, USUARIO, Commit
from devpanel.store import PermissaoNegada, ProcessoErro, Store, TransicaoInvalida
from tests.devpanel_helpers import criar_proposta, em_construcao, make_store, pronta_para_entrega


# ---- criação
def test_criar_com_titulo_vazio_recusado(tmp_path):
    with pytest.raises(ProcessoErro, match="título"):
        make_store(tmp_path).create("  ")


def test_criar_com_id_invalido_recusado(tmp_path):
    with pytest.raises(ProcessoErro, match="id de etapa inválido"):
        make_store(tmp_path).create("x", etapa_id="X1")


def test_criar_com_id_repetido_recusado(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    with pytest.raises(ProcessoErro, match="já existe"):
        s.create("outra", etapa_id="E01")


def test_etapa_nova_nao_pode_nascer_em_construcao(tmp_path):
    with pytest.raises(ProcessoErro, match="backlog ou proposta"):
        make_store(tmp_path).create("x", estado="em_construcao")


def test_ids_e_lista_vazios_sem_pasta(tmp_path):
    s = make_store(tmp_path)
    assert s.ids() == [] and s.all() == [] and s.history() == []


def test_historico_com_limite_devolve_so_os_ultimos(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    s.add_decision("E01", "um")
    s.add_decision("E01", "dois")
    assert len(s.history(limit=2)) == 2


# ---- escopo
def test_editar_todos_os_campos_do_escopo(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    s.editar_escopo("E01", {"resumo": "r", "nao_entra": ["x"], "criterios_aceite": ["c2"], "riscos": ["risco"]})
    e = s.load("E01")
    assert e.resumo == "r" and e.escopo.nao_entra == ["x"] and e.criterios_aceite == ["c2"] and e.riscos == ["risco"]


def test_editar_sem_mudanca_registra_sem_alteracoes(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    s.editar_escopo("E01", {"objetivo": "Objetivo de teste"})
    assert s.history("E01")[-1].detalhe == "sem alterações"


def test_conflito_com_snapshot_de_outro_campo_so_do_escopo(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    base = s.escopo_snapshot(s.load("E01"))
    base["riscos"] = ["algo que nunca existiu"]     # diferença falsa: o conflito deve aparecer
    from devpanel.store import ConflitoEdicao
    with pytest.raises(ConflitoEdicao):
        s.editar_escopo("E01", {"objetivo": "x"}, base=base)


# ---- tarefas
def test_adicionar_tarefa_com_texto_vazio_recusado(tmp_path):
    s = make_store(tmp_path)
    em_construcao(s)
    with pytest.raises(ProcessoErro, match="texto da tarefa"):
        s.add_task("E01", "  ")


def test_concluir_tarefa_ja_feita_recusado(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    s.complete_task(e.id, "T1")
    with pytest.raises(ProcessoErro, match="já está feita"):
        s.complete_task(e.id, "T1")


def test_verificacao_passou_em_tarefa_ja_feita_recusada(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    s.complete_task(e.id, "T1")
    with pytest.raises(ProcessoErro, match="já está feita"):
        s.registrar_verificacao(e.id, "T1", "passou", "de novo")


def test_verificacao_passou_respeita_dependencia_de_tarefa(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    s.definir_dependencia_tarefa(e.id, "T2", ["T1"])
    with pytest.raises(TransicaoInvalida, match="depende de T1"):
        s.registrar_verificacao(e.id, "T2", "passou", "viu")


def test_verificacao_falhou_nao_precisa_de_dependencia_cumprida(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    s.definir_dependencia_tarefa(e.id, "T2", ["T1"])
    t = s.registrar_verificacao(e.id, "T2", "falhou", "quebrou")
    assert not t.feito


def test_verificacao_resultado_invalido_recusado(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    with pytest.raises(ProcessoErro, match="passou' ou 'falhou"):
        s.registrar_verificacao(e.id, "T1", "talvez", "viu")


def test_reabrir_tarefa_nao_feita_recusado(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    with pytest.raises(ProcessoErro, match="não está feita"):
        s.reabrir_tarefa(e.id, "T1", "motivo")


def test_reabrir_tarefa_fora_de_construcao_recusado(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    with pytest.raises(TransicaoInvalida):
        s.reabrir_tarefa("E01", "T1", "motivo")


def test_tarefa_bloqueada_por_lista_pendentes(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    s.definir_dependencia_tarefa(e.id, "T2", ["T1"])
    e = s.load(e.id)
    assert s.tarefa_bloqueada_por(e, e.tarefas[1]) == ["T1"]


def test_dependencia_de_tarefa_inexistente_recusada(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    with pytest.raises(ProcessoErro, match="não existe"):
        s.definir_dependencia_tarefa(e.id, "T9", [])


# ---- transições e bloqueio
def test_transicao_para_bloqueada_so_pelo_comando(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    with pytest.raises(TransicaoInvalida, match="bloquear e retomar"):
        s.transition(e.id, "bloqueada", ASSISTENTE)


def test_reabrir_aprovada_por_transicao_direta_exige_motivo(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    pronta_para_entrega(s, e.id)
    s.pedir_aprovacao_entrega(e.id)
    s.aprovar_entrega(e.id)
    with pytest.raises(ProcessoErro, match="motivo"):
        s.transition(e.id, "proposta", ASSISTENTE, "")


def test_bloquear_item_de_outra_etapa_inexistente(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    with pytest.raises(ProcessoErro, match="etapa inexistente"):
        s.bloquear(e.id, "espera", ["E77"])


def test_bloquear_externo_inexistente(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    with pytest.raises(ProcessoErro, match="bloqueio externo inexistente"):
        s.bloquear(e.id, "espera", ["X77"])


def test_retomar_etapa_que_nao_esta_bloqueada(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    with pytest.raises(TransicaoInvalida, match="não está bloqueada"):
        s.retomar(e.id)


def test_bloquear_por_etapa_ja_aprovada_e_recusado(tmp_path):
    s = make_store(tmp_path)
    base = criar_proposta(s, "Base")
    s.aprovar_escopo(base.id)
    s.iniciar_construcao(base.id)
    pronta_para_entrega(s, base.id)
    s.pedir_aprovacao_entrega(base.id)
    s.aprovar_entrega(base.id)
    e = em_construcao(s, "Dependente")
    with pytest.raises(ProcessoErro, match="já estão resolvidos"):
        s.bloquear(e.id, "espera a base", [base.id])


def test_bloqueio_por_etapa_so_libera_quando_ela_e_aprovada(tmp_path):
    s = make_store(tmp_path)
    base = criar_proposta(s, "Base")
    e = em_construcao(s, "Dependente")
    s.bloquear(e.id, "espera a base", [base.id])
    assert s.liberada(s.load(e.id)) is False
    s.aprovar_escopo(base.id)
    s.iniciar_construcao(base.id)
    pronta_para_entrega(s, base.id)
    s.pedir_aprovacao_entrega(base.id)
    s.aprovar_entrega(base.id)
    assert s.liberada(s.load(e.id)) is True


# ---- externos
def test_criar_externo_sem_titulo_recusado(tmp_path):
    with pytest.raises(ProcessoErro, match="título do bloqueio"):
        make_store(tmp_path).criar_externo(" ")


def test_resolver_externo_inexistente(tmp_path):
    with pytest.raises(ProcessoErro, match="não existe"):
        make_store(tmp_path).resolver_externo("X99")


def test_reabrir_externo_so_o_dono(tmp_path):
    s = make_store(tmp_path)
    x = s.criar_externo("Conta")
    with pytest.raises(PermissaoNegada):
        s.reabrir_externo(x.id, "motivo", ator=ASSISTENTE)


def test_listar_externos_sem_arquivo_devolve_vazio(tmp_path):
    assert make_store(tmp_path).externos() == []


# ---- registros e resumo
def test_comentario_registrado_no_historico(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    s.comentar("E01", "conferi com o time")
    assert s.history("E01")[-1].evento == "comentario"


def test_comentario_vazio_recusado(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    with pytest.raises(ProcessoErro, match="comentário"):
        s.comentar("E01", " ")


def test_commit_registrado_com_data(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    s.add_commit("E01", Commit(hash="abcdef1", mensagem="m"))
    assert s.load("E01").commits[-1].data


def test_invariante_sem_texto_recusado(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    with pytest.raises(ProcessoErro, match="texto do invariante"):
        s.add_invariante("E01", " ")


def test_progresso_e_resumo_da_visao_geral(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    s.complete_task(e.id, "T1")
    p = s.progress(s.load(e.id))
    assert p == {"tarefas_feitas": 1, "tarefas_total": 2, "teste_passou": False,
                 "documentacao": False, "aprovada": False}
    ov = s.overview()
    assert ov["tarefas_feitas"] == 1 and ov["tarefas_total"] == 2 and ov["etapas"] == 1


def test_visao_geral_separa_prontas_bloqueadas_por_dependencia_e_para_retomar(tmp_path):
    s = make_store(tmp_path)
    base = criar_proposta(s, "Base")
    dep = criar_proposta(s, "Dependente")
    s.definir_dependencias(dep.id, [base.id])
    s.aprovar_escopo(dep.id)
    ov = s.overview()
    assert dep.id in ov["bloqueadas_dependencia"] and base.id in ov["aguardando_voce"]
    x = s.criar_externo("Liberação")
    e = em_construcao(s, "Esperando")
    s.bloquear(e.id, "espera", [x.id])
    s.resolver_externo(x.id)
    ov = s.overview()
    assert e.id in ov["bloqueadas"] and e.id in ov["para_retomar"]


def test_pendencias_de_entrega_listam_o_que_falta(tmp_path):
    s = make_store(tmp_path)
    e = em_construcao(s)
    faltas = s.pendencias_entrega(s.load(e.id))
    assert any("tarefas" in f for f in faltas)


def test_verificacao_com_git_quebrado_vira_problema(tmp_path, monkeypatch):
    s = Store(root=tmp_path)
    s.verificacao_path.parent.mkdir(parents=True, exist_ok=True)
    s.verificacao_path.write_text('{"commit": "abc", "passou": true}', encoding="utf-8")

    def git_quebrado(args):
        raise ProcessoErro("git falhou: sem repositório")
    monkeypatch.setattr(s, "_git", git_quebrado)
    assert s._verificacao_padrao() == ["git falhou: sem repositório"]


def test_verificacao_com_registro_ilegivel_vira_problema(tmp_path):
    s = Store(root=tmp_path)
    s.verificacao_path.parent.mkdir(parents=True, exist_ok=True)
    s.verificacao_path.write_text("não é json", encoding="utf-8")
    assert any("não foi possível ler" in p for p in s._verificacao_padrao())


def test_git_real_em_pasta_sem_repositorio_recusa(tmp_path):
    s = Store(root=tmp_path)
    with pytest.raises(ProcessoErro):
        s._git(["rev-parse", "HEAD"])


def test_salvar_etapa_nova_cria_arquivo_com_slug_do_titulo(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s, "Título Com Acentos & Símbolos!")
    nomes = [p.name for p in s.etapas_dir.glob("*.yaml")]
    assert nomes == ["E01-titulo-com-acentos-simbolos.yaml"]
