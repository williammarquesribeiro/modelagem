"""Telas secundárias e botões do dono: escopo, dependências, externos, tarefas, testes, processo."""
from devpanel.models import USUARIO
from tests.devpanel_helpers import criar_proposta, em_construcao, make_store, pronta_para_entrega, escrever_teste
from tests.test_devpanel_ui import raiz  # noqa: F401  (fixture compartilhada)


async def test_editar_escopo_salva_sem_mudar_o_estado(user, raiz):
    s = make_store(raiz)
    criar_proposta(s)
    await user.open("/etapa/E01")
    user.find(marker="editar-escopo").click()
    user.find(kind=__import__("nicegui").ui.textarea).type  # garante que o diálogo abriu
    await user.should_see("Editar escopo de E01")
    user.find(marker="salvar-escopo").click()
    await user.should_see("Escopo salvo")
    assert s.load("E01").estado == "proposta"


async def test_editar_escopo_com_conflito_pede_confirmacao(user, raiz):
    s = make_store(raiz)
    criar_proposta(s)
    await user.open("/etapa/E01")
    user.find(marker="editar-escopo").click()
    # o assistente muda a etapa por fora, depois do dono abrir o diálogo
    s.editar_escopo("E01", {"objetivo": "mudou por fora"}, base=None, forcar=True)
    user.find(marker="salvar-escopo").click()
    await user.should_see("A etapa mudou desde que você abriu")
    user.find(marker="confirmar").click()
    await user.should_see("Escopo salvo")


async def test_cancelar_etapa_exige_motivo(user, raiz):
    s = make_store(raiz)
    criar_proposta(s)
    await user.open("/etapa/E01")
    user.find(marker="cancelar").click()
    user.find(marker="confirmar-texto").click()
    await user.should_see("Escreva o motivo")
    user.find(kind=__import__("nicegui").ui.textarea).type("não vai mais")
    user.find(marker="confirmar-texto").click()
    await user.should_see("Etapa cancelada")
    assert s.load("E01").estado == "cancelada"


async def test_verificar_tarefa_pela_tela_registra_o_que_foi_visto(user, raiz):
    s = make_store(raiz)
    em_construcao(s)
    await user.open("/etapa/E01")
    user.find(marker="verificar-T1").click()
    user.find(marker="registrar-verificacao").click()
    await user.should_see("Escreva o que você viu")
    user.find(kind=__import__("nicegui").ui.textarea).type("abriu e funcionou")
    user.find(marker="registrar-verificacao").click()
    await user.should_see("Verificação registrada")
    assert s.load("E01").tarefas[0].verificacoes[-1].observacao == "abriu e funcionou"


async def test_reabrir_tarefa_feita_pela_tela(user, raiz):
    s = make_store(raiz)
    em_construcao(s)
    s.complete_task("E01", "T1")
    await user.open("/etapa/E01")
    user.find(marker="reabrir-T1").click()
    user.find(kind=__import__("nicegui").ui.textarea).type("ficou errado")
    user.find(marker="confirmar-texto").click()
    await user.should_see("Tarefa reaberta")
    assert not s.load("E01").tarefas[0].feito


async def test_rodar_testes_da_etapa_pela_tela(user, raiz):
    s = make_store(raiz)
    em_construcao(s)
    escrever_teste(raiz, "tests/test_ok_tela.py", "def test_ok():\n    assert True\n")
    s.definir_testes("E01", ["tests/test_ok_tela.py"])
    await user.open("/etapa/E01")
    user.find(marker="rodar-testes").click()
    await user.should_see("Testes passaram", retries=200)  # o pytest roda num subprocesso
    assert s.load("E01").testes.execucoes[-1].resultado == "passou"


async def test_etapa_sem_arquivos_de_teste_mostra_aviso(user, raiz):
    s = make_store(raiz)
    criar_proposta(s)
    await user.open("/etapa/E01")
    await user.should_see("ainda não tem arquivos de teste definidos")


async def test_pagina_de_etapa_inexistente(user, raiz):
    await user.open("/etapa/E99")
    await user.should_see("Etapa não encontrada")


async def test_aprovada_mostra_a_dica_de_reabrir_pelo_cli(user, raiz):
    s = make_store(raiz)
    e = em_construcao(s)
    pronta_para_entrega(s, e.id)
    s.pedir_aprovacao_entrega(e.id)
    s.aprovar_entrega(e.id)
    await user.open("/etapa/E01")
    await user.should_see("peça ao assistente pelo CLI")
    await user.should_see("Aprovada")


async def test_aba_aprovacoes_lista_o_que_falta_para_a_entrega(user, raiz):
    s = make_store(raiz)
    em_construcao(s)
    await user.open("/etapa/E01")
    await user.should_see("Escopo: aprovado por usuario")
    await user.should_see("Entrega: ainda não aprovado")


async def test_pagina_de_dependencias_mostra_externo_e_permite_resolver(user, raiz):
    s = make_store(raiz)
    criar_proposta(s)
    x = s.criar_externo("Conta do provedor")
    await user.open("/dependencias")
    await user.should_see("Conta do provedor")
    user.find(marker=f"resolver-{x.id}").click()
    user.find(marker="confirmar-texto").click()
    await user.should_see("resolvido")
    assert s.externos()[0].resolvido


async def test_externo_resolvido_pode_ser_reaberto_com_motivo(user, raiz):
    s = make_store(raiz)
    x = s.criar_externo("Conta")
    s.resolver_externo(x.id)
    await user.open("/dependencias")
    user.find(kind=__import__("nicegui").ui.button, content="Reabrir").click()
    user.find(kind=__import__("nicegui").ui.textarea).type("voltou a faltar")
    user.find(marker="confirmar-texto").click()
    await user.should_see("pendente")
    assert not s.externos()[0].resolvido


async def test_dependencias_mostram_quem_depende_de_quem(user, raiz):
    s = make_store(raiz)
    criar_proposta(s)
    criar_proposta(s, "Dependente")
    s.definir_dependencias("E02", ["E01"])
    await user.open("/dependencias")
    await user.should_see("depende de E01")
    await user.should_see("pendente: E01")


async def test_visao_geral_mostra_prontas_e_bloqueadas_por_dependencia(user, raiz):
    s = make_store(raiz)
    criar_proposta(s)
    s.aprovar_escopo("E01")
    criar_proposta(s, "Dependente")
    s.aprovar_escopo("E02")
    s.definir_dependencias("E02", ["E01"])
    await user.open("/")
    await user.should_see("Prontas para começar")
    await user.should_see("Bloqueadas por dependência")


async def test_decisoes_e_historico_listam_os_registros(user, raiz):
    s = make_store(raiz)
    e = em_construcao(s)
    s.add_decision(e.id, "usar YAML", motivo="legível")
    await user.open("/decisoes")
    await user.should_see("usar YAML")
    await user.should_see("Motivo: legível")
    await user.open("/historico")
    await user.should_see("Etapa criada")


async def test_decisoes_vazias(user, raiz):
    make_store(raiz)
    await user.open("/decisoes")
    await user.should_see("Nenhuma decisão registrada")


async def test_processo_sem_guia_avisa(user, raiz):
    make_store(raiz)
    await user.open("/processo")
    await user.should_see("Guia ainda não escrito")


async def test_processo_com_guia_mostra_o_texto(user, raiz):
    make_store(raiz)
    (raiz / "docs" / "dev").mkdir(parents=True, exist_ok=True)
    (raiz / "docs" / "dev" / "README.md").write_text("# Guia do processo\n\nTexto do guia.", encoding="utf-8")
    await user.open("/processo")
    await user.should_see("Texto do guia")


async def test_bloqueio_e_liberacao_aparecem_na_aba_geral(user, raiz):
    s = make_store(raiz)
    e = em_construcao(s)
    x = s.criar_externo("Conta")
    s.bloquear(e.id, "espera a conta", [x.id])
    await user.open("/etapa/E01")
    await user.should_see("Motivo: espera a conta")
    s.resolver_externo(x.id)
    await user.open("/etapa/E01")
    await user.should_see("liberada: o assistente pode retomar")


async def test_invariante_aparece_na_aba_geral(user, raiz):
    s = make_store(raiz)
    em_construcao(s)
    s.add_invariante("E01", "nunca aprova sozinho")
    await user.open("/etapa/E01")
    await user.should_see("O que não pode quebrar")
    await user.should_see("nunca aprova sozinho")


async def test_busca_nas_aprovadas_e_mostrar_todas(user, raiz):
    s = make_store(raiz)
    for i in range(22):
        e = criar_proposta(s, f"Etapa {i}")
        s.aprovar_escopo(e.id)
        s.iniciar_construcao(e.id)
        pronta_para_entrega(s, e.id)
        s.pedir_aprovacao_entrega(e.id)
        s.aprovar_entrega(e.id)
    await user.open("/")
    user.find(kind=__import__("nicegui").ui.button, content="Mostrar todas").click()
    await user.should_see("Etapa 0")
