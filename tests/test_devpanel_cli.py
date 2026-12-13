"""CLI do assistente: cada comando, e a garantia de que nenhum comando aprova, reprova ou resolve."""
import pytest
from typer.testing import CliRunner

from devpanel import cli
from tests.devpanel_helpers import SPEC, criar_proposta, em_construcao, make_store

runner = CliRunner()


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    monkeypatch.setenv("DEVPANEL_ROOT", str(tmp_path))
    return tmp_path


def invocar(*args):
    return runner.invoke(cli.app, list(args))


def test_novo_cria_proposta_a_partir_de_arquivo(raiz, tmp_path):
    spec = tmp_path / "spec.yaml"
    spec.write_text(
        "objetivo: teste\nescopo:\n  entra: [a]\ncriterios_aceite: [c]\ntarefas: ['tarefa um', 'tarefa dois']\n",
        encoding="utf-8")
    r = invocar("novo", "Nova etapa", "--estado", "proposta", "--arquivo", str(spec))
    assert r.exit_code == 0, r.output
    assert "E01 criada como proposta" in r.output


def test_novo_proposta_incompleta_sai_com_erro(raiz):
    r = invocar("novo", "Vazia", "--estado", "proposta")
    assert r.exit_code == 1
    assert "proposta incompleta" in r.output


def test_list_mostra_o_que_aguarda_o_dono(raiz):
    s = make_store(raiz)
    criar_proposta(s)
    r = invocar("list")
    assert r.exit_code == 0
    assert "Aguardando você: E01" in r.output


def test_show_mostra_tarefas(raiz):
    s = make_store(raiz)
    criar_proposta(s)
    r = invocar("show", "E01")
    assert r.exit_code == 0 and "T1 tarefa A" in r.output


def test_assistente_nao_consegue_avancar_para_aprovada(raiz):
    s = make_store(raiz)
    em_construcao(s)
    r = invocar("avancar", "E01", "aprovada")
    assert r.exit_code == 1
    assert "só do dono" in r.output


def test_comandos_de_aprovacao_nao_existem(raiz):
    r = invocar("aprovar", "E01")
    assert r.exit_code != 0
    r = invocar("reprovar", "E01", "--motivo", "x")
    assert r.exit_code != 0


def test_tarefa_feita_pela_cli(raiz):
    s = make_store(raiz)
    em_construcao(s)
    r = invocar("tarefa", "feita", "E01", "T1")
    assert r.exit_code == 0 and "T1 feita" in r.output


def test_bloquear_e_retomar_pela_cli(raiz):
    s = make_store(raiz)
    em_construcao(s)
    x = s.criar_externo("Conta")
    r = invocar("bloquear", "E01", "--motivo", "espera conta", "--aguardando", x.id)
    assert r.exit_code == 0, r.output
    r = invocar("retomar", "E01")
    assert r.exit_code == 1 and "ainda há o que a libera" in r.output
    s.resolver_externo(x.id)
    assert invocar("retomar", "E01").exit_code == 0


def test_externo_novo_e_listar(raiz):
    assert invocar("externo", "novo", "Aprovação do parceiro").exit_code == 0
    r = invocar("externo", "listar")
    assert "X01" in r.output and "pendente" in r.output


def test_dependencia_pela_cli(raiz):
    s = make_store(raiz)
    criar_proposta(s)
    criar_proposta(s, "Dependente")
    r = invocar("dependencia", "definir", "E02", "--etapa", "E01")
    assert r.exit_code == 0, r.output
    assert s.load("E02").depende_de == ["E01"]


def test_validar_sai_zero_quando_tudo_certo(raiz):
    s = make_store(raiz)
    criar_proposta(s)
    assert invocar("validar").exit_code == 0


def test_testes_rodar_sem_arquivos_definidos_recusa(raiz):
    s = make_store(raiz)
    em_construcao(s)
    r = invocar("testes", "rodar", "E01")
    assert r.exit_code == 1 and "não tem arquivos de teste" in r.output


def test_escopo_ajustar_so_em_proposta(raiz, tmp_path):
    s = make_store(raiz)
    criar_proposta(s)
    ajuste = tmp_path / "ajuste.yaml"
    ajuste.write_text("objetivo: novo objetivo\n", encoding="utf-8")
    r = invocar("escopo", "ajustar", "E01", "--arquivo", str(ajuste))
    assert r.exit_code == 0, r.output
    assert s.load("E01").objetivo == "novo objetivo"


def test_avancar_para_entrega_pela_cli_recusa_sem_teste(raiz):
    s = make_store(raiz)
    em_construcao(s)
    r = invocar("avancar", "E01", "aguardando_aprovacao")
    assert r.exit_code == 1


def test_comando_de_verificacao_rejeita_modo_desconhecido(raiz):
    r = invocar("verificar", "qualquer")
    assert r.exit_code == 2


def test_show_mostra_bloqueio_e_dependencias_pendentes(raiz):
    s = make_store(raiz)
    criar_proposta(s)
    criar_proposta(s, "Dependente")
    s.definir_dependencias("E02", ["E01"])
    e = em_construcao(s, "Terceira")
    x = s.criar_externo("Conta")
    s.bloquear(e.id, "espera a conta", [x.id])
    r = invocar("show", "E02")
    assert "Dependências pendentes: E01" in r.output
    r = invocar("show", "E03")
    assert "Bloqueada: espera a conta" in r.output


def test_show_de_etapa_inexistente_sai_com_erro(raiz):
    r = invocar("show", "E99")
    assert r.exit_code == 1 and "não existe" in r.output


def test_list_com_filtro_de_estado_e_estado_invalido(raiz):
    s = make_store(raiz)
    criar_proposta(s)
    assert "E01" in invocar("list", "--estado", "proposta").output
    assert invocar("list", "--estado", "nada").exit_code == 1


def test_list_sem_etapas(raiz):
    r = invocar("list")
    assert r.exit_code == 0 and "Nenhuma etapa" in r.output


def test_tarefa_add_e_decisao_pela_cli(raiz):
    s = make_store(raiz)
    em_construcao(s)
    assert "T3 criada" in invocar("tarefa", "add", "E01", "nova tarefa").output
    r = invocar("decisao", "E01", "usar YAML", "--motivo", "legível")
    assert r.exit_code == 0 and "D01" in r.output


def test_invariante_doc_e_commit_pela_cli(raiz, tmp_path):
    s = make_store(raiz)
    em_construcao(s)
    teste = raiz / "tests" / "test_x.py"
    teste.parent.mkdir(parents=True, exist_ok=True)
    teste.write_text("def test_protege():\n    pass\n", encoding="utf-8")
    assert invocar("invariante", "E01", "algo que não quebra", "--teste", "tests/test_x.py::test_protege").exit_code == 0
    doc = tmp_path / "doc.md"
    doc.write_text("# Doc", encoding="utf-8")
    assert invocar("doc", "E01", "--arquivo", str(doc), "--arquivos", "a.py,b.py", "--readme", "Painel").exit_code == 0
    assert s.load("E01").documentacao.arquivos == ["a.py", "b.py"]
    assert invocar("commit", "E01", "abc1234", "--mensagem", "feat").exit_code == 0
    assert invocar("commit", "E01", "não-hash").exit_code == 1


def test_testes_definir_e_manual_pela_cli(raiz):
    s = make_store(raiz)
    em_construcao(s)
    teste = raiz / "tests" / "test_y.py"
    teste.parent.mkdir(parents=True, exist_ok=True)
    teste.write_text("def test_y():\n    pass\n", encoding="utf-8")
    assert invocar("testes", "definir", "E01", "tests/test_y.py").exit_code == 0
    r = invocar("testes", "manual", "E01", "--descricao", "conferi", "--resultado", "passou")
    assert r.exit_code == 0 and "manual registrado" in r.output


def test_testes_rodar_com_arquivos_passa(raiz):
    s = make_store(raiz)
    em_construcao(s)
    teste = raiz / "tests" / "test_ok.py"
    teste.parent.mkdir(parents=True, exist_ok=True)
    teste.write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    s.definir_testes("E01", ["tests/test_ok.py"])
    r = invocar("testes", "rodar", "E01")
    assert r.exit_code == 0 and "1 ok" in r.output
    assert s.load("E01").testes.execucoes[-1].resultado == "passou"


def test_testes_rodar_falhando_sai_com_erro(raiz):
    s = make_store(raiz)
    em_construcao(s)
    teste = raiz / "tests" / "test_ruim.py"
    teste.parent.mkdir(parents=True, exist_ok=True)
    teste.write_text("def test_ruim():\n    assert False\n", encoding="utf-8")
    s.definir_testes("E01", ["tests/test_ruim.py"])
    assert invocar("testes", "rodar", "E01").exit_code == 1


def test_avancar_para_teste_pela_cli_quando_tudo_esta_pronto(raiz):
    s = make_store(raiz)
    em_construcao(s)
    assert invocar("tarefa", "feita", "E01", "T1").exit_code == 0
    assert invocar("tarefa", "feita", "E01", "T2").exit_code == 0
    assert invocar("avancar", "E01", "em_teste").exit_code == 0
    assert s.load("E01").estado == "em_teste"


def test_avancar_para_construcao_recusado_sem_escopo_aprovado(raiz):
    s = make_store(raiz)
    criar_proposta(s)
    r = invocar("avancar", "E01", "em_construcao")
    assert r.exit_code == 1


def test_reabrir_pela_cli_exige_aprovada(raiz):
    s = make_store(raiz)
    criar_proposta(s)
    r = invocar("reabrir", "E01", "--motivo", "mudou")
    assert r.exit_code == 1


def test_dependencia_tarefa_pela_cli(raiz):
    s = make_store(raiz)
    em_construcao(s)
    r = invocar("dependencia", "tarefa", "E01", "T2", "--depende", "T1")
    assert r.exit_code == 0 and "T2 de E01 depende de T1" in r.output


def test_externo_listar_mostra_resolvido(raiz):
    s = make_store(raiz)
    x = s.criar_externo("Conta")
    s.resolver_externo(x.id)
    assert "resolvido" in invocar("externo", "listar").output


def test_validar_com_problema_sai_com_erro(raiz):
    s = make_store(raiz)
    criar_proposta(s)
    with s.historico_path.open("a", encoding="utf-8") as fh:
        fh.write('{"ts": "t", "etapa": "E77", "evento": "x", "ator": "claude"}\n')
    r = invocar("validar")
    assert r.exit_code == 1 and "E77" in r.output


def test_verificar_chama_o_script_do_modo_pedido(raiz, monkeypatch):
    chamadas = []

    class Resultado:
        returncode = 0

    def falso_run(comando, cwd=None):
        chamadas.append(comando)
        return Resultado()
    monkeypatch.setattr(cli.subprocess, "run", falso_run)
    r = invocar("verificar", "completo")
    assert r.exit_code == 0 and chamadas and chamadas[0][-1] == "completo"


def test_escopo_com_acao_desconhecida_recusada(raiz, tmp_path):
    ajuste = tmp_path / "a.yaml"
    ajuste.write_text("objetivo: x\n", encoding="utf-8")
    r = invocar("escopo", "remover", "E01", "--arquivo", str(ajuste))
    assert r.exit_code == 1 and "use 'escopo ajustar'" in r.output


def test_escopo_ajustar_com_todos_os_campos(raiz, tmp_path):
    s = make_store(raiz)
    criar_proposta(s)
    ajuste = tmp_path / "a.yaml"
    ajuste.write_text("resumo: r\ncriterios_aceite: [c1]\nriscos: [k]\nescopo:\n  entra: [e1]\n  nao_entra: [n1]\n"
                      "tarefas: [nova]\n", encoding="utf-8")
    assert invocar("escopo", "ajustar", "E01", "--arquivo", str(ajuste)).exit_code == 0
    e = s.load("E01")
    assert e.resumo == "r" and e.criterios_aceite == ["c1"] and e.riscos == ["k"]
    assert e.escopo.entra == ["e1"] and e.escopo.nao_entra == ["n1"]
    assert [t.texto for t in e.tarefas] == ["nova"]


def test_novo_com_id_explicito(raiz):
    r = invocar("novo", "Com id", "--id", "E07")
    assert r.exit_code == 0 and "E07 criada como backlog" in r.output


def test_tarefa_corrigir_pela_cli(raiz):
    s = make_store(raiz)
    em_construcao(s)
    r = invocar("tarefa", "corrigir", "E01", "T1", "--texto", "novo texto", "--motivo", "ajuste")
    assert r.exit_code == 0 and "T1 de E01 corrigida: novo texto" in r.output
    assert invocar("tarefa", "corrigir", "E01", "T1", "--texto", "x").exit_code != 0  # --motivo obrigatório
