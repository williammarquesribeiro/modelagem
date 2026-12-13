"""Regras que o painel não pode quebrar, com o teste que prova que continuam valendo (invariantes)."""
import re
from pathlib import Path

from devpanel import config, cli
import typer.main

RAIZ = Path(__file__).resolve().parents[1]


def test_painel_nunca_escuta_fora_do_loopback():
    assert config.HOST == "127.0.0.1"


def test_painel_nao_importa_codigo_de_produto():
    for arq in (RAIZ / "devpanel").rglob("*.py"):
        texto = arq.read_text(encoding="utf-8")
        assert not re.search(r"^\s*(from|import)\s+(src|backend|frontend)\b", texto, re.MULTILINE), arq


def test_codigo_de_produto_nao_importa_o_painel():
    for pasta in ("backend", "frontend"):
        for arq in (RAIZ / pasta).rglob("*.py"):
            if ".venv" in arq.parts:
                continue
            assert "devpanel" not in arq.read_text(encoding="utf-8"), arq


def test_assistente_nao_tem_comando_de_aprovacao():
    nomes = set(typer.main.get_command(cli.app).commands)
    assert not any(n.startswith(("aprov", "reprov", "resolv")) for n in nomes)


def test_gitignore_protege_os_env_e_os_artefatos_do_painel():
    texto = (RAIZ / ".gitignore").read_text(encoding="utf-8")
    for padrao in (".env", "backend/.env", "frontend/.env", ".venv-dev/", "storage/verificacao/"):
        assert padrao in texto
