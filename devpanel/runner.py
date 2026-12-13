"""Executa os testes de uma etapa (pytest) e transforma o resultado num registro com commit, data e contagens."""
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Optional, Tuple

from devpanel import config
from devpanel.models import ExecucaoTeste
from devpanel.store import agora

_CONTAGEM = re.compile(r"(\d+) (passed|failed|errors?|skipped|deselected|xfailed|xpassed)")


def git_info(repo: Path) -> Tuple[str, bool]:
    """(hash curto do HEAD, havia alterações não commitadas?). Fora de um repositório: ('', False)."""
    try:
        head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=repo, capture_output=True, text=True, timeout=10)
        sujo = subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True, text=True, timeout=10)
        return (head.stdout.strip() if head.returncode == 0 else ""), bool(sujo.stdout.strip())
    except Exception:
        return "", False


def parse_summary(saida: str) -> dict:
    """Lê a linha final do pytest (ex.: '1 failed, 263 passed in 39.1s')."""
    contagens = {"passed": 0, "failed": 0, "errors": 0, "skipped": 0}
    linha = next((l for l in reversed(saida.strip().splitlines()) if _CONTAGEM.search(l) and " in " in l), "")
    for n, tipo in _CONTAGEM.findall(linha):
        chave = "errors" if tipo.startswith("error") else tipo
        if chave in contagens:
            contagens[chave] += int(n)
    m = re.search(r" in ([\d.]+)s", linha)
    return {**contagens, "duracao": float(m.group(1)) if m else 0.0, "linha": linha.strip()}


def run_tests(arquivos: Optional[List[str]] = None, repo: Optional[Path] = None, timeout: int = 900,
              descricao: Optional[str] = None) -> ExecucaoTeste:
    """Roda o pytest sobre `arquivos` (ou a suíte inteira, se a lista estiver vazia)."""
    repo = repo or config.raiz_padrao()
    python = repo / config.PYTHON_TESTES
    if not python.exists():
        python = Path(sys.executable)
    alvo = list(arquivos or [])
    comando = [str(python), "-m", "pytest", "-q", "--no-header", *alvo]
    inicio = time.time()
    commit, sujo = git_info(repo)
    expirou = False
    try:
        res = subprocess.run(comando, cwd=repo, capture_output=True, text=True, timeout=timeout)
        saida = (res.stdout or "") + (res.stderr or "")
        codigo = res.returncode
    except subprocess.TimeoutExpired:
        saida, codigo, expirou = "", 1, True
    dados = parse_summary(saida)
    passou = codigo == 0 and dados["failed"] == 0 and dados["errors"] == 0
    total = dados["passed"] + dados["failed"] + dados["errors"] + dados["skipped"]
    return ExecucaoTeste(
        quando=agora(), tipo="automatico", descricao=descricao or " ".join(comando[1:]),
        resultado="passou" if passou else "falhou", total=total, passaram=dados["passed"],
        falharam=dados["failed"] + dados["errors"], duracao_s=round(time.time() - inicio, 2),
        commit=commit, sujo=sujo, arquivos=alvo,
        observacao="tempo esgotado" if expirou else dados["linha"][:300])
