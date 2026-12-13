"""Casos de borda das telas: erros que a interface mostra como aviso, estados raros e textos condicionais."""
import asyncio
import sys

from devpanel import store as store_mod
from devpanel.models import USUARIO
from devpanel.ui import common, pages
from tests.devpanel_helpers import criar_proposta, em_construcao, escrever_teste, make_store, pronta_para_entrega
from tests.test_devpanel_ui import raiz  # noqa: F401  (fixture compartilhada)
from nicegui import ui


def test_fmt_dt_devolve_o_texto_quando_nao_e_data():
    assert common.fmt_dt("nao-e-data") == "nao-e-data"
    assert common.fmt_dt("") == ""
    assert common.fmt_dt("2026-01-01T10:00:00") == "01/01/2026 10:00"


def test_rotulo_de_estado_desconhecido_volta_como_esta():
    assert common.rotulo_estado("em_construcao") == "Em construção"
    assert common.rotulo_estado("estado_novo") == "estado_novo"


def test_acao_de_externo_inexistente_mostra_aviso(raiz, monkeypatch):
    s = make_store(raiz)
    avisos = []
    monkeypatch.setattr(pages, "_aviso", lambda msg, tipo="negative": avisos.append(msg))
    pages._reabrir_externo(s, "X99", _Corpo())("motivo")
    pages._resolver_externo(s, "X99", _Corpo())("")
    assert len(avisos) == 2


def test_acao_de_tarefa_que_mudou_por_fora_mostra_aviso(raiz, monkeypatch):
    s = make_store(raiz)
    em_construcao(s)
    avisos = []
    monkeypatch.setattr(pages, "_aviso", lambda msg, tipo="negative": avisos.append(msg))
    executado = []

    def executar(fn, sucesso):
        try:
            fn()
        except store_mod.ProcessoErro as exc:
            avisos.append(str(exc))
            return False
        executado.append(sucesso)
        return True
    pages._reabrir_tarefa(s, "E01", "T1", executar)("de novo")  # T1 ainda não foi feita: o store recusa
    assert executado == [] and avisos


class _Corpo:
    def refresh(self):
        pass


async def test_etapa_com_documentacao_arquivos_e_decisao_com_motivo(user, raiz):
    s = make_store(raiz)
    e = em_construcao(s)
    s.set_doc(e.id, texto="## Como funciona", arquivos=["devpanel/store.py"])
    await user.open("/etapa/E01")
    user.find(kind=ui.tab, content="Documentação").click()
    await user.should_see("Como funciona")
    await user.should_see("Arquivos: devpanel/store.py")


async def test_etapa_sem_documentacao_avisa(user, raiz):
    s = make_store(raiz)
    em_construcao(s)
    await user.open("/etapa/E01")
    user.find(kind=ui.tab, content="Documentação").click()
    await user.should_see("Sem documentação ainda")


async def test_etapa_sem_tarefas_avisa(user, raiz):
    s = make_store(raiz)
    s.create("Sem tarefas", estado="backlog")
    await user.open("/etapa/E01")
    user.find(kind=ui.tab, content="Tarefas").click()
    await user.should_see("Nenhuma tarefa")


async def test_tarefa_aguardando_outra_fica_com_o_botao_desligado(user, raiz):
    s = make_store(raiz)
    em_construcao(s)
    s.definir_dependencia_tarefa("E01", "T2", ["T1"])
    await user.open("/etapa/E01")
    await user.should_see("aguarda T1")
    assert not user.find(marker="verificar-T2").elements.pop().enabled


async def test_dependencia_pendente_aparece_na_aba_geral(user, raiz):
    s = make_store(raiz)
    criar_proposta(s)
    criar_proposta(s, "Dependente")
    s.definir_dependencias("E02", ["E01"])
    await user.open("/etapa/E02")
    await user.should_see("Dependências pendentes")
    await user.should_see("E01 · Etapa de teste (proposta)")


async def test_entrega_pronta_mostra_que_espera_a_aprovacao(user, raiz, monkeypatch):
    s = make_store(raiz)
    e = em_construcao(s)
    pronta_para_entrega(s, e.id)
    monkeypatch.setattr(store_mod.Store, "_verificacao_padrao", lambda self: [])  # a tela usa a verificação real do repositório
    await user.open("/etapa/E01")
    user.find(kind=ui.tab, content="Aprovações").click()
    await user.should_see("Pronta para a sua aprovação da entrega")


async def test_entrega_com_pendencias_lista_o_que_falta(user, raiz):
    s = make_store(raiz)
    em_construcao(s)
    await user.open("/etapa/E01")
    user.find(kind=ui.tab, content="Aprovações").click()
    await user.should_see("Escopo: aprovado por usuario")


async def test_aprovacao_recusada_pelo_store_mostra_aviso(user, raiz):
    s = make_store(raiz)
    e = em_construcao(s)
    pronta_para_entrega(s, e.id)
    s.pedir_aprovacao_entrega(e.id)
    await user.open("/etapa/E01")
    s.reprovar_entrega(e.id, "mudou por fora", ator=USUARIO)  # o estado muda enquanto a tela está aberta
    user.find(marker="aprovar-entrega").click()
    user.find(marker="confirmar").click()
    await user.should_see("não é possível", retries=20)


async def test_overview_com_bloqueio_liberado_oferece_retomar(user, raiz):
    s = make_store(raiz)
    e = em_construcao(s)
    x = s.criar_externo("Conta")
    s.bloquear(e.id, "espera a conta", [x.id])
    s.resolver_externo(x.id)
    await user.open("/")
    await user.should_see("Prontas para começar")
    await user.should_see("liberada: pode retomar o desenvolvimento")


async def test_dependencias_com_externo_ligam_a_etapa_ao_bloqueio(user, raiz):
    s = make_store(raiz)
    criar_proposta(s)
    x = s.criar_externo("Conta do provedor")
    s.definir_dependencias("E01", [], externos=[x.id])
    await user.open("/dependencias")
    await user.should_see("depende de " + x.id)


async def test_editar_escopo_com_erro_do_store_mostra_aviso(user, raiz, monkeypatch):
    s = make_store(raiz)
    criar_proposta(s)

    def recusou(*args, **kwargs):
        raise store_mod.ProcessoErro("E01: escopo travado")
    monkeypatch.setattr(store_mod.Store, "editar_escopo", recusou)
    await user.open("/etapa/E01")
    user.find(marker="editar-escopo").click()
    user.find(marker="salvar-escopo").click()
    await user.should_see("escopo travado")


async def test_testes_que_nao_rodam_mostram_erro(user, raiz, monkeypatch):
    s = make_store(raiz)
    em_construcao(s)
    escrever_teste(raiz, "tests/test_qualquer.py", "def test_q():\n    pass\n")
    s.definir_testes("E01", ["tests/test_qualquer.py"])

    def quebrou(*args, **kwargs):
        raise RuntimeError("pytest indisponível")
    avisos = []
    # A tela usa o módulo que está em sys.modules agora: o importado no topo do arquivo pode ser outro objeto.
    tela = sys.modules["devpanel.ui.pages"]
    monkeypatch.setattr(tela, "run_tests", quebrou)
    monkeypatch.setattr(tela, "_aviso", lambda msg, tipo="negative": avisos.append(msg))
    await user.open("/etapa/E01")
    user.find(kind=ui.tab, content="Testes").click()
    await user.should_see("Rodar testes da etapa")
    user.find(marker="rodar-testes").click()
    for _ in range(300):
        if avisos:
            break
        await asyncio.sleep(0.05)
    assert avisos and "Não foi possível rodar os testes" in avisos[0]
