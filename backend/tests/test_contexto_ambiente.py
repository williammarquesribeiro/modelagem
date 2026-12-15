"""E12: contexto fixo do ambiente do banco no prompt do agente de análise (começa pelo mTLS só no app mobile)."""
import analise_agente as aa
from test_analise_agente import _logado, _projeto, _resposta


def test_arquivo_versionado_traz_o_fato_do_mtls():
    fatos = aa.carregar_contexto()
    assert any("mTLS" in f and "app mobile" in f for f in fatos)
    assert not any(f.startswith("#") for f in fatos)


def test_ignora_comentarios_e_linhas_vazias(tmp_path, monkeypatch):
    arq = tmp_path / "contexto.md"
    arq.write_text("# comentário\n\n  Fato um.  \n# outro\nFato dois.\n", encoding="utf-8")
    monkeypatch.setenv("CONTEXTO_AMBIENTE_ARQUIVO", str(arq))
    assert aa.carregar_contexto() == ["Fato um.", "Fato dois."]


def test_sem_arquivo_a_analise_segue_sem_o_bloco(tmp_path, monkeypatch):
    monkeypatch.setenv("CONTEXTO_AMBIENTE_ARQUIVO", str(tmp_path / "nao-existe.md"))
    entradas = aa.montar_entradas({"name": "X"})
    assert entradas["contexto_ambiente"] == []
    assert "<contexto_do_ambiente>" not in aa._texto_da_entrada(entradas, {})


def test_bloco_vai_no_texto_antes_do_projeto(tmp_path, monkeypatch):
    arq = tmp_path / "contexto.md"
    arq.write_text("O mTLS só está aplicado no app mobile do cliente.\n", encoding="utf-8")
    monkeypatch.setenv("CONTEXTO_AMBIENTE_ARQUIVO", str(arq))
    texto = aa._texto_da_entrada(aa.montar_entradas({"name": "X"}), {})
    assert "<contexto_do_ambiente>" in texto and "app mobile" in texto
    assert texto.index("<contexto_do_ambiente>") < texto.index("<projeto>")


def test_prompt_manda_nao_tratar_controle_ausente_como_existente():
    assert "<contexto_do_ambiente>" in aa._SISTEMA
    assert "controle novo a implantar" in aa._SISTEMA
    assert aa.VERSAO_PROMPT == "analise-v2"


def test_analise_registra_o_contexto_nas_entradas_e_a_versao_v2(servidor_ia, ia_simulada):
    _, cli = _logado(servidor_ia)
    pid = _projeto(cli)
    ia_simulada.responder(analise=_resposta())
    assert cli.call("POST", f"/projects/{pid}/analyze").status == 200
    p = cli.call("GET", f"/projects/{pid}").json
    assert p["analise_meta"]["versao_prompt"] == "analise-v2"
    registro = servidor_ia.db.analises_entradas.find_one({"id": p["analise_meta"]["entradas_id"]})
    assert any("mTLS" in f for f in registro["entradas"]["contexto_ambiente"])
