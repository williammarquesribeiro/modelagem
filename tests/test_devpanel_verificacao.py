"""Gate da verificação completa: o registro do commit decide se a entrega pode ser pedida."""
import json

import pytest

from devpanel.store import Store, ProcessoErro
from tests.devpanel_helpers import em_construcao, make_store
from scripts import verificar


def _git_falso(respostas):
    """Devolve uma função que responde às consultas git conforme o dicionário (chave = primeiro argumento)."""
    def git(args):
        chave = args[0]
        valor = respostas.get(chave, "")
        if callable(valor):
            return valor(args)
        return valor
    return git


def _registro(root, **dados):
    caminho = root / "storage" / "verificacao" / "completa.json"
    caminho.parent.mkdir(parents=True, exist_ok=True)
    base = {"commit": "abc1234", "passou": True}
    base.update(dados)
    caminho.write_text(json.dumps(base), encoding="utf-8")


def test_sem_registro_o_gate_recusa(tmp_path):
    s = Store(root=tmp_path)
    problemas = s._verificacao_padrao()
    assert problemas and "não há verificação completa" in problemas[0]


def test_registro_de_verificacao_falha_recusa(tmp_path, monkeypatch):
    s = Store(root=tmp_path)
    _registro(tmp_path, passou=False)
    monkeypatch.setattr(s, "_git", _git_falso({"rev-parse": "abc1234", "status": "", "diff": ""}))
    assert any("falhou" in p for p in s._verificacao_padrao())


def test_registro_do_commit_atual_sem_mudancas_passa(tmp_path, monkeypatch):
    s = Store(root=tmp_path)
    _registro(tmp_path)
    monkeypatch.setattr(s, "_git", _git_falso({"rev-parse": "abc1234", "status": "", "diff": ""}))
    assert s._verificacao_padrao() == []


def test_mudanca_de_codigo_depois_do_registro_recusa(tmp_path, monkeypatch):
    s = Store(root=tmp_path)
    _registro(tmp_path)
    monkeypatch.setattr(s, "_git", _git_falso({"rev-parse": "def5678", "status": "",
                                               "diff": "devpanel/store.py"}))
    problemas = s._verificacao_padrao()
    assert any("mudanças depois dele" in p for p in problemas)


def test_alteracao_nao_commitada_em_arquivo_vigiado_recusa(tmp_path, monkeypatch):
    s = Store(root=tmp_path)
    _registro(tmp_path)
    monkeypatch.setattr(s, "_git", _git_falso({"rev-parse": "abc1234", "status": " M devpanel/store.py",
                                               "diff": ""}))
    assert any("não commitadas" in p for p in s._verificacao_padrao())


def test_o_gate_so_recusa_a_entrega_quando_a_verificacao_esta_ruim(tmp_path):
    s = make_store(tmp_path, verificacao=lambda: ["a última verificação completa falhou"])
    e = em_construcao(s)
    from tests.devpanel_helpers import pronta_para_entrega
    pronta_para_entrega(s, e.id)
    with pytest.raises(ProcessoErro, match="verificação completa"):
        s.pedir_aprovacao_entrega(e.id)


def test_env_versionado_e_detectado():
    achados = verificar.env_versionados(["backend/.env", "frontend/.env.local", "app/.env.example", "src/main.py"])
    assert achados == ["backend/.env", "frontend/.env.local"]


def test_registro_da_verificacao_e_gravado_de_forma_atomica(tmp_path):
    caminho = tmp_path / "storage" / "verificacao" / "completa.json"
    dados = verificar.registro(caminho, "abc1234", True, "completo", {"testes_passaram": True})
    lido = json.loads(caminho.read_text(encoding="utf-8"))
    assert lido["commit"] == "abc1234" and lido["passou"] is True and dados["modo"] == "completo"
    assert not caminho.with_suffix(".tmp").exists()


def test_piso_de_cobertura_aponta_modulo_abaixo(tmp_path):
    cov = tmp_path / "cov.json"
    cov.write_text(json.dumps({"files": {
        "devpanel/store.py": {"summary": {"percent_covered": 80.0}},
        "devpanel/grafo.py": {"summary": {"percent_covered": 99.0}},
        "scripts/verificar.py": {"summary": {"percent_covered": 10.0}},
    }}), encoding="utf-8")
    abaixo = verificar._cobertura_por_modulo(cov)
    assert len(abaixo) == 1 and abaixo[0].startswith("devpanel/store.py")


def test_passo_com_ferramenta_ausente_falha_sem_derrubar_a_verificacao(capsys):
    import scripts.verificar as verificar
    assert verificar._passo("ferramenta inexistente", ["ferramenta-que-nao-existe-xyz"]) is False
    assert "não foi possível executar" in capsys.readouterr().out


def test_comando_do_yarn_usa_o_declarado_quando_yarn_nao_existe(tmp_path, monkeypatch):
    import json as _json
    import scripts.verificar as verificar
    (tmp_path / "package.json").write_text(_json.dumps({"packageManager": "yarn@1.22.22+sha512.abc"}), encoding="utf-8")
    monkeypatch.setattr(verificar.shutil, "which", lambda nome: "/usr/bin/corepack" if nome == "corepack" else None)
    assert verificar._comando_yarn(tmp_path) == ["/usr/bin/corepack", "yarn@1.22.22"]
    monkeypatch.setattr(verificar.shutil, "which", lambda nome: "/usr/bin/yarn" if nome == "yarn" else None)
    assert verificar._comando_yarn(tmp_path) == ["/usr/bin/yarn"]


def test_comando_do_yarn_usa_o_caminho_completo_no_windows(tmp_path, monkeypatch):
    """No Windows o corepack é um .cmd: o subprocess só o executa pelo caminho completo."""
    import json as _json
    import scripts.verificar as verificar
    (tmp_path / "package.json").write_text(_json.dumps({"packageManager": "yarn@1.22.22+sha512.abc"}), encoding="utf-8")
    cmd = r"C:\Program Files\nodejs\corepack.CMD"
    monkeypatch.setattr(verificar.shutil, "which", lambda nome: cmd if nome == "corepack" else None)
    assert verificar._comando_yarn(tmp_path) == [cmd, "yarn@1.22.22"]
    monkeypatch.setattr(verificar.shutil, "which", lambda nome: None)
    assert verificar._comando_yarn(tmp_path) == ["yarn"]
