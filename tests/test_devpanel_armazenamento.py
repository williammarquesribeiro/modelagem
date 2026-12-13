"""Armazenamento: escrita atômica das etapas e histórico somente de acréscimo."""
from devpanel.store import ProcessoErro
from tests.devpanel_helpers import criar_proposta, make_store


def test_salvar_grava_yaml_sem_arquivo_temporario_sobrando(tmp_path):
    s = make_store(tmp_path)
    e = criar_proposta(s)
    arquivos = sorted(p.name for p in s.etapas_dir.iterdir())
    assert arquivos == [f"{e.id}-etapa-de-teste.yaml"]
    assert s.load(e.id).titulo == "Etapa de teste"


def test_historico_so_acrescenta(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    antes = s.historico_path.read_text(encoding="utf-8").splitlines()
    s.aprovar_escopo("E01")
    depois = s.historico_path.read_text(encoding="utf-8").splitlines()
    assert depois[:len(antes)] == antes
    assert len(depois) == len(antes) + 1


def test_historico_ignora_linha_quebrada(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    with s.historico_path.open("a", encoding="utf-8") as fh:
        fh.write("isto não é json\n")
    eventos = s.history()
    assert eventos and all(ev.etapa == "E01" for ev in eventos)


def test_assinatura_do_disco_muda_quando_a_etapa_muda(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    antes = s.disk_signature()
    s.set_doc("E01", texto="algo novo")
    assert s.disk_signature() != antes


def test_path_for_etapa_inexistente_devolve_none(tmp_path):
    s = make_store(tmp_path)
    assert s.path_for("E09") is None


def test_dois_arquivos_para_o_mesmo_id_sao_recusados(tmp_path):
    s = make_store(tmp_path)
    criar_proposta(s)
    (s.etapas_dir / "E01-copia.yaml").write_text((s.etapas_dir / "E01-etapa-de-teste.yaml").read_text(), encoding="utf-8")
    try:
        s.load("E01")
    except ProcessoErro as exc:
        assert "mais de um arquivo" in str(exc)
    else:
        raise AssertionError("deveria recusar dois arquivos para o mesmo id")
