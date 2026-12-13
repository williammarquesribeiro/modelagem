"""Documentação, decisões, commits e invariantes."""
import pytest

from devpanel.models import Commit
from devpanel.store import ProcessoErro
from devpanel.store import invariante_sem_teste
from tests.devpanel_helpers import criar_proposta, escrever_teste, make_store


def test_decisoes_ganham_id_sequencial_e_motivo(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    d1 = s.add_decision("E01", "usar YAML", motivo="legível no git")
    d2 = s.add_decision("E01", "sem banco", motivo="sem servidor extra")
    assert (d1.id, d2.id) == ("D01", "D02")
    assert s.load("E01").decisoes[0].motivo == "legível no git"


def test_decisao_vazia_recusada(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    with pytest.raises(ProcessoErro):
        s.add_decision("E01", " ")


def test_documentacao_grava_texto_e_arquivos(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    e = s.set_doc("E01", texto="texto", arquivos=["devpanel/store.py"], readme=["Painel"])
    assert e.documentacao.texto == "texto"
    assert e.documentacao.arquivos == ["devpanel/store.py"]
    assert e.documentacao.readme == ["Painel"]


def test_commit_com_hash_valido_e_registrado(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    s.add_commit("E01", Commit(hash="abc1234", mensagem="feat: painel"))
    assert s.load("E01").commits[-1].hash == "abc1234"


def test_commit_com_hash_invalido_recusado(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    with pytest.raises(ProcessoErro, match="hash"):
        s.add_commit("E01", Commit(hash="não é hash"))


def test_invariante_exige_teste_que_existe(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    escrever_teste(tmp_path, "tests/test_x.py", "def test_protege():\n    assert True\n")
    inv = s.add_invariante("E01", "nunca aprova sozinho", "tests/test_x.py::test_protege")
    assert inv.teste == "tests/test_x.py::test_protege"
    with pytest.raises(ProcessoErro, match="função não encontrada"):
        s.add_invariante("E01", "outro", "tests/test_x.py::test_inexistente")
    with pytest.raises(ProcessoErro, match="arquivo não existe"):
        s.add_invariante("E01", "outro", "tests/sumiu.py::test_a")
    with pytest.raises(ProcessoErro, match="referência de teste inválida"):
        s.add_invariante("E01", "outro", "tests/test_x.py")


def test_referencia_de_teste_reconhece_funcao_assincrona(tmp_path):
    escrever_teste(tmp_path, "tests/test_async.py", "async def test_async():\n    pass\n")
    assert invariante_sem_teste("tests/test_async.py::test_async", tmp_path) == ""
