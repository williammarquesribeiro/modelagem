#!/usr/bin/env python3
"""Painel de desenvolvimento (independente do sistema). Sem argumentos, abre a interface em http://127.0.0.1:8800."""
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
VENV_PYTHON = BASE_DIR / ".venv-dev" / "bin" / "python"

# Usa sempre o venv de desenvolvimento do painel, se existir (o do sistema pode não ter as dependências).
if VENV_PYTHON.exists() and Path(sys.prefix).resolve() != (BASE_DIR / ".venv-dev").resolve():
    os.execv(str(VENV_PYTHON), [str(VENV_PYTHON)] + sys.argv)

sys.path.insert(0, str(BASE_DIR))

from devpanel.cli import app  # noqa: E402

if __name__ == "__main__":
    app()
