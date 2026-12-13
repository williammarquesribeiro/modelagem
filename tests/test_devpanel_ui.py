"""Telas do painel: o que aparece e o que cada botão do dono faz (pelo simulador de usuário do NiceGUI)."""
import pytest
from nicegui import ui

from devpanel.models import USUARIO
from tests.devpanel_helpers import criar_proposta, em_construcao, make_store, pronta_para_entrega


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    monkeypatch.setenv("DEVPANEL_ROOT", str(tmp_path))
    return tmp_path


async def test_visao_geral_mostra_colunas_do_roadmap(user, raiz):
    s = make_store(raiz)
    criar_proposta(s)
    await user.open("/")
    for titulo in ("Backlog", "Propostas", "Em andamento", "Bloqueado", "Aguardando aprovação", "Aprovadas"):
        await user.should_see(titulo)
    await user.should_see("Aguardando você")


async def test_pagina_da_etapa_mostra_estado_e_tarefas(user, raiz):
    s = make_store(raiz)
    em_construcao(s)
    await user.open("/etapa/E01")
    await user.should_see("E01")
    await user.should_see("Em construção")
    await user.should_see("tarefa A")


async def test_botao_aprovar_escopo_so_aparece_em_proposta_e_registra_o_dono(user, raiz):
    s = make_store(raiz)
    criar_proposta(s)
    await user.open("/etapa/E01")
    user.find(marker="aprovar-escopo").click()
    user.find(marker="confirmar").click()
    await user.should_see("Escopo aprovado")
    e = s.load("E01")
    assert e.estado == "escopo_aprovado" and e.aprovacoes.escopo.por == USUARIO


async def test_reprovar_exige_motivo_e_depois_reprova(user, raiz):
    s = make_store(raiz)
    e = em_construcao(s)
    pronta_para_entrega(s, e.id)
    s.pedir_aprovacao_entrega(e.id)
    await user.open("/etapa/E01")
    user.find(marker="reprovar").click()
    user.find(marker="confirmar-texto").click()          # sem motivo: não confirma
    await user.should_see("Escreva o motivo")
    assert s.load("E01").estado == "aguardando_aprovacao"
    user.find(kind=ui.textarea).type("faltou o caso de borda")
    user.find(marker="confirmar-texto").click()
    assert s.load("E01").estado == "reprovada"


async def test_aprovar_entrega_pelo_botao(user, raiz):
    s = make_store(raiz)
    e = em_construcao(s)
    pronta_para_entrega(s, e.id)
    s.pedir_aprovacao_entrega(e.id)
    await user.open("/etapa/E01")
    user.find(marker="aprovar-entrega").click()
    user.find(marker="confirmar").click()
    assert s.load("E01").estado == "aprovada"


async def test_cancelar_pelo_botao_com_motivo(user, raiz):
    s = make_store(raiz)
    criar_proposta(s)
    await user.open("/etapa/E01")
    user.find(marker="cancelar").click()
    user.find(kind=ui.textarea).type("não vale mais")
    user.find(marker="confirmar-texto").click()
    assert s.load("E01").estado == "cancelada"


async def test_registrar_verificacao_de_tarefa_pela_tela(user, raiz):
    s = make_store(raiz)
    em_construcao(s)
    await user.open("/etapa/E01")
    user.find(marker="verificar-T1").click()
    user.find(kind=ui.textarea).type("tempo de 2 s")
    user.find(marker="registrar-verificacao").click()
    t1 = next(t for t in s.load("E01").tarefas if t.id == "T1")
    assert t1.feito and t1.feita_por == USUARIO


async def test_resolver_bloqueio_externo_pela_tela(user, raiz):
    s = make_store(raiz)
    x = s.criar_externo("Aprovação do parceiro")
    await user.open("/dependencias")
    user.find(marker=f"resolver-{x.id}").click()
    user.find(marker="confirmar-texto").click()
    assert s.externos()[0].resolvido is True


async def test_rodar_testes_sem_arquivos_mostra_aviso(user, raiz):
    s = make_store(raiz)
    em_construcao(s)
    await user.open("/etapa/E01")
    await user.should_see("não tem arquivos de teste definidos")


async def test_decisoes_e_historico_listam_o_registro(user, raiz):
    s = make_store(raiz)
    criar_proposta(s)
    s.add_decision("E01", "usar YAML", motivo="legível")
    await user.open("/decisoes")
    await user.should_see("usar YAML")
    await user.open("/historico")
    await user.should_see("Etapa criada")


async def test_processo_mostra_o_guia(user, raiz):
    guia = raiz / "docs" / "dev" / "README.md"
    guia.parent.mkdir(parents=True, exist_ok=True)
    guia.write_text("# Guia do processo\n\nTexto do guia.", encoding="utf-8")
    await user.open("/processo")
    await user.should_see("Guia do processo")
