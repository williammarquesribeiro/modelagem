"""validar: confere as regras do processo em todas as etapas, nos externos e no histórico."""
import yaml

from devpanel.store import Store
from tests.devpanel_helpers import criar_proposta, make_store


def _gravar_bruto(root, nome, dados):
    pasta = root / "docs" / "dev" / "etapas"
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / nome).write_text(yaml.safe_dump(dados, allow_unicode=True, sort_keys=False), encoding="utf-8")


def test_repositorio_limpo_passa(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    assert s.validate() == []


def test_nome_de_arquivo_que_nao_bate_com_o_id_e_apontado(tmp_path):
    s = make_store(tmp_path)
    _gravar_bruto(tmp_path, "E02-titulo.yaml", {"id": "E03", "titulo": "x", "estado": "backlog"})
    assert any("não bate com o id E03" in p for p in s.validate())


def test_aprovada_sem_entrega_e_apontada(tmp_path):
    s = make_store(tmp_path)
    _gravar_bruto(tmp_path, "E01-x.yaml", {"id": "E01", "titulo": "x", "estado": "aprovada",
                                           "aprovacoes": {"escopo": {"por": "usuario", "em": "d"}}})
    assert any("sem a aprovação da entrega" in p for p in s.validate())


def test_aprovacao_registrada_por_outro_e_apontada(tmp_path):
    s = make_store(tmp_path)
    _gravar_bruto(tmp_path, "E01-x.yaml", {"id": "E01", "titulo": "x", "estado": "escopo_aprovado",
                                           "aprovacoes": {"escopo": {"por": "claude", "em": "d"}}})
    assert any("só o dono aprova" in p for p in s.validate())


def test_bloqueada_sem_motivo_ou_sem_o_que_libera(tmp_path):
    s = make_store(tmp_path)
    _gravar_bruto(tmp_path, "E01-x.yaml", {"id": "E01", "titulo": "x", "estado": "bloqueada",
                                           "aprovacoes": {"escopo": {"por": "usuario", "em": "d"}}})
    problemas = s.validate()
    assert any("sem o motivo" in p for p in problemas)
    assert any("sem dizer o que a libera" in p for p in problemas)


def test_dependencia_para_etapa_inexistente_e_apontada(tmp_path):
    s = make_store(tmp_path)
    _gravar_bruto(tmp_path, "E01-x.yaml", {"id": "E01", "titulo": "x", "estado": "backlog", "depende_de": ["E09"]})
    assert any("depende da etapa E09, que não existe" in p for p in s.validate())


def test_dependencia_para_externo_inexistente_e_apontada(tmp_path):
    s = make_store(tmp_path)
    _gravar_bruto(tmp_path, "E01-x.yaml", {"id": "E01", "titulo": "x", "estado": "backlog", "externos": ["X07"]})
    assert any("X07" in p for p in s.validate())


def test_historico_com_item_inexistente_e_apontado(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    with s.historico_path.open("a", encoding="utf-8") as fh:
        fh.write('{"ts": "t", "etapa": "E77", "evento": "x", "ator": "claude"}\n')
    assert any("E77" in p for p in s.validate())


def test_os_arquivos_reais_da_etapa_do_repositorio_estao_validos():
    """Confere o estado REAL do repositório (só leitura): falha se alguma etapa real estiver inconsistente."""
    problemas = Store().validate()
    assert problemas == [], "\n".join(problemas)


def test_dependencia_circular_entre_etapas_e_apontada(tmp_path):
    s = make_store(tmp_path)
    _gravar_bruto(tmp_path, "E01-a.yaml", {"id": "E01", "titulo": "a", "estado": "backlog", "depende_de": ["E02"]})
    _gravar_bruto(tmp_path, "E02-b.yaml", {"id": "E02", "titulo": "b", "estado": "backlog", "depende_de": ["E01"]})
    assert any("dependência circular entre etapas" in p for p in s.validate())


def test_tarefa_que_depende_de_tarefa_inexistente_e_apontada(tmp_path):
    s = make_store(tmp_path)
    _gravar_bruto(tmp_path, "E01-x.yaml", {"id": "E01", "titulo": "x", "estado": "backlog",
                                           "tarefas": [{"id": "T1", "texto": "a", "depende_de": ["T9"]}]})
    assert any("T9, que não existe nesta etapa" in p for p in s.validate())


def test_ciclo_entre_tarefas_e_apontado(tmp_path):
    s = make_store(tmp_path)
    _gravar_bruto(tmp_path, "E01-x.yaml", {"id": "E01", "titulo": "x", "estado": "backlog",
                                           "tarefas": [{"id": "T1", "texto": "a", "depende_de": ["T2"]},
                                                       {"id": "T2", "texto": "b", "depende_de": ["T1"]}]})
    assert any("circular entre tarefas" in p for p in s.validate())


def test_estado_em_teste_com_tarefa_pendente_e_apontado(tmp_path):
    s = make_store(tmp_path)
    _gravar_bruto(tmp_path, "E01-x.yaml", {"id": "E01", "titulo": "x", "estado": "em_teste",
                                           "aprovacoes": {"escopo": {"por": "usuario", "em": "d"}},
                                           "tarefas": [{"id": "T1", "texto": "a", "feito": False}]})
    assert any("estado em_teste com tarefas pendentes" in p for p in s.validate())


def test_estado_com_escopo_sem_aprovacao_e_apontado(tmp_path):
    s = make_store(tmp_path)
    _gravar_bruto(tmp_path, "E01-x.yaml", {"id": "E01", "titulo": "x", "estado": "escopo_aprovado"})
    assert any("sem o escopo aprovado" in p for p in s.validate())


def test_dados_de_bloqueio_em_estado_que_nao_e_bloqueada_sao_apontados(tmp_path):
    s = make_store(tmp_path)
    _gravar_bruto(tmp_path, "E01-x.yaml", {"id": "E01", "titulo": "x", "estado": "backlog",
                                           "bloqueio": {"motivo": "m", "aguardando": ["X01"]}})
    assert any("tem dados de bloqueio" in p for p in s.validate())


def test_aguardando_aprovacao_sem_teste_ou_documentacao_e_apontada(tmp_path):
    s = make_store(tmp_path)
    _gravar_bruto(tmp_path, "E01-x.yaml", {"id": "E01", "titulo": "x", "estado": "aguardando_aprovacao",
                                           "aprovacoes": {"escopo": {"por": "usuario", "em": "d"}}})
    problemas = s.validate()
    assert any("sem teste aprovado" in p for p in problemas)
    assert any("sem documentação" in p for p in problemas)


def test_invariante_com_teste_inexistente_e_apontado(tmp_path):
    s = make_store(tmp_path)
    _gravar_bruto(tmp_path, "E01-x.yaml", {"id": "E01", "titulo": "x", "estado": "backlog",
                                           "invariantes": [{"texto": "nunca aprova sozinho", "teste": "tests/nao.py::t"}]})
    assert any("arquivo não existe" in p for p in s.validate())


def test_arquivo_de_etapa_invalido_e_apontado(tmp_path):
    s = make_store(tmp_path)
    pasta = tmp_path / "docs" / "dev" / "etapas"
    pasta.mkdir(parents=True)
    (pasta / "E01-x.yaml").write_text("id: [sem fechar", encoding="utf-8")
    assert any("arquivo inválido" in p for p in s.validate())


def test_externos_invalidos_sao_apontados(tmp_path):
    s = make_store(tmp_path)
    (tmp_path / "docs" / "dev").mkdir(parents=True)
    (tmp_path / "docs" / "dev" / "externos.yaml").write_text("externos: [sem fechar", encoding="utf-8")
    assert any("externos.yaml: arquivo inválido" in p for p in s.validate())


def test_aprovacao_de_entrega_sem_teste_e_apontada_quando_etapa_e_aprovada(tmp_path):
    s = make_store(tmp_path)
    _gravar_bruto(tmp_path, "E01-x.yaml", {"id": "E01", "titulo": "x", "estado": "aprovada",
                                           "aprovacoes": {"escopo": {"por": "usuario", "em": "d"},
                                                          "entrega": {"por": "usuario", "em": "d"}}})
    assert any("sem teste aprovado" in p for p in s.validate())


def test_texto_de_tarefa_com_cara_de_dicionario_e_apontado(tmp_path):
    s = make_store(tmp_path)
    _gravar_bruto(tmp_path, "E01-x.yaml", {"id": "E01", "titulo": "x", "estado": "backlog",
                                           "tarefas": [{"id": "T1", "texto": "{'Tarefas': 'criar'}"}]})
    assert any("parece dado mal formatado" in p for p in s.validate())
