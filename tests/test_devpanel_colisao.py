"""Dois desenvolvedores, dois clones de um remoto de verdade: IDs não se repetem, o histórico junta sem conflito
e o pre-push recusa um processo com ID duplicado (E02)."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

from devpanel import config
from devpanel.store import Store

RAIZ = Path(__file__).resolve().parents[1]
IDENTIDADE = ["-c", "user.name=teste", "-c", "user.email=teste@example.invalid"]


def git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", *IDENTIDADE, *args], cwd=cwd, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} falhou: {r.stderr}")
    return r


def preparar_remoto(tmp_path: Path) -> Path:
    """Remoto bare com o .gitattributes do projeto e um histórico inicial."""
    bare = tmp_path / "remoto.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(bare))
    semente = tmp_path / "semente"
    git(tmp_path, "init", "-q", "-b", "main", str(semente))
    git(semente, "remote", "add", "origin", str(bare))
    shutil.copy(RAIZ / ".gitattributes", semente / ".gitattributes")
    (semente / "docs/dev/etapas").mkdir(parents=True)
    (semente / "docs/dev/historico.jsonl").write_text('{"evento": "inicio"}\n', encoding="utf-8")
    git(semente, "add", "-A")
    git(semente, "commit", "-qm", "inicial")
    git(semente, "push", "-q", "origin", "main")
    return bare


def clonar(bare: Path, tmp_path: Path, nome: str) -> Path:
    destino = tmp_path / nome
    git(tmp_path, "clone", "-q", str(bare), str(destino))
    return destino


def publicar(clone: Path, mensagem: str) -> None:
    git(clone, "add", "docs/dev")
    git(clone, "commit", "-qm", mensagem)
    git(clone, "push", "-q", "origin", "HEAD:main")


def test_merge_driver_do_historico_esta_versionado():
    assert "docs/dev/historico.jsonl merge=union" in (RAIZ / ".gitattributes").read_text(encoding="utf-8")


def test_novo_card_numera_depois_do_que_ja_foi_publicado(tmp_path):
    bare = preparar_remoto(tmp_path)
    ana = clonar(bare, tmp_path, "ana")
    bruno = clonar(bare, tmp_path, "bruno")  # clonou antes de Ana publicar
    Store(root=ana).create("Primeira etapa")
    publicar(ana, "card de ana")
    assert Store(root=bruno).create("Segunda etapa").id == "E02"


def test_ids_iguais_antes_de_publicar_viram_duplicado_que_o_validar_aponta(tmp_path):
    bare = preparar_remoto(tmp_path)
    ana = clonar(bare, tmp_path, "ana")
    bruno = clonar(bare, tmp_path, "bruno")
    Store(root=ana).create("Relatório da Ana")
    publicar(ana, "card de ana")
    # Bruno criou antes de saber do card da Ana: a janela de corrida que o pre-push cobre.
    Store(root=bruno).create("Relatório do Bruno", etapa_id="E01")
    git(bruno, "add", "docs/dev")
    git(bruno, "commit", "-qm", "card de bruno")
    assert git(bruno, "pull", "-q", "--no-rebase", "origin", "main", check=False).returncode == 0
    problemas = Store(root=bruno).validate()
    assert any("E01: id duplicado" in p for p in problemas)


def test_historico_junta_sem_conflito_quando_os_dois_acrescentam_linhas(tmp_path):
    bare = preparar_remoto(tmp_path)
    ana = clonar(bare, tmp_path, "ana")
    bruno = clonar(bare, tmp_path, "bruno")
    Store(root=ana).create("Etapa da Ana", etapa_id="E10")
    publicar(ana, "ana")
    Store(root=bruno).create("Etapa do Bruno", etapa_id="E11")
    git(bruno, "add", "docs/dev")
    git(bruno, "commit", "-qm", "bruno")
    r = git(bruno, "pull", "--no-rebase", "-q", "origin", "main", check=False)
    assert r.returncode == 0, r.stdout + r.stderr
    linhas = (bruno / config.ARQUIVO_HISTORICO).read_text(encoding="utf-8")
    assert '"etapa": "E10"' in linhas and '"etapa": "E11"' in linhas
    assert "<<<<<<<" not in linhas


def test_sem_remoto_numera_so_com_a_pasta_local(tmp_path):
    sozinho = tmp_path / "sozinho"
    sozinho.mkdir()
    store = Store(root=sozinho)
    assert store.create("Primeira").id == "E01"
    assert store.avisos == []


def test_remoto_fora_do_ar_avisa_e_usa_a_pasta_local(tmp_path):
    bare = preparar_remoto(tmp_path)
    ana = clonar(bare, tmp_path, "ana")
    git(ana, "remote", "set-url", "origin", str(tmp_path / "nao-existe.git"))
    store = Store(root=ana)
    assert store.create("Sem rede").id == "E01"
    assert any("não foi possível buscar o remoto" in a for a in store.avisos)


def test_pre_push_recusa_processo_com_id_duplicado_e_aceita_o_limpo(tmp_path):
    bare = preparar_remoto(tmp_path)
    ana = clonar(bare, tmp_path, "ana")
    bruno = clonar(bare, tmp_path, "bruno")
    Store(root=ana).create("Relatório da Ana")
    publicar(ana, "card de ana")
    Store(root=bruno).create("Relatório do Bruno", etapa_id="E01")
    git(bruno, "add", "docs/dev")
    git(bruno, "commit", "-qm", "card de bruno")
    git(bruno, "pull", "-q", "--no-rebase", "origin", "main", check=False)
    # o hook roda o painel do próprio clone
    shutil.copy(RAIZ / "painel-dev.py", bruno / "painel-dev.py")
    shutil.copytree(RAIZ / "devpanel", bruno / "devpanel", ignore=shutil.ignore_patterns("__pycache__"))
    (bruno / "scripts/hooks").mkdir(parents=True, exist_ok=True)
    shutil.copy(RAIZ / "scripts/hooks/pre-push", bruno / "scripts/hooks/pre-push")
    ambiente = {**os.environ, "PAINEL_PYTHON": sys.executable}
    recusado = subprocess.run(["sh", "scripts/hooks/pre-push"], cwd=bruno, env=ambiente, capture_output=True, text=True)
    assert recusado.returncode == 1 and "push recusado" in recusado.stderr

    # Bruno renumera o card dele: o processo volta a ser válido e o hook aceita.
    arquivos = sorted(p for p in (bruno / "docs/dev/etapas").glob("E01-*.yaml") if "bruno" in p.name)
    assert arquivos, "o card do Bruno deveria existir"
    nome_novo = arquivos[0].name.replace("E01-", "E02-", 1)
    arquivos[0].rename(bruno / "docs/dev/etapas" / nome_novo)
    texto = (bruno / "docs/dev/etapas" / nome_novo).read_text(encoding="utf-8").replace("id: E01", "id: E02", 1)
    (bruno / "docs/dev/etapas" / nome_novo).write_text(texto, encoding="utf-8")
    aceito = subprocess.run(["sh", "scripts/hooks/pre-push"], cwd=bruno, env=ambiente, capture_output=True, text=True)
    assert aceito.returncode == 0, aceito.stdout + aceito.stderr
