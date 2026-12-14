#!/usr/bin/env python3
"""Verificação obrigatória do painel de desenvolvimento.

Uso:  .venv-dev/bin/python scripts/verificar.py rapido     # commit: configuração, arquivos .env e testes sem a marca `lento`
      .venv-dev/bin/python scripts/verificar.py completo   # entrega: configuração, .env, suíte inteira com cobertura (piso por
                                                           # módulo) e build do frontend, se existir

O modo completo grava storage/verificacao/completa.json com o commit verificado, o resultado e a hora. O painel só leva uma
etapa a "aguardando aprovação" se esse registro é do commit atual (ou de um commit anterior que não mudou os arquivos
vigiados), passou e não há alteração não commitada nesses arquivos. Sai com 0 (ok) ou 1 (falhou).
"""
import json
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from devpanel import config  # noqa: E402

PYTHON = RAIZ / config.PYTHON_TESTES if (RAIZ / config.PYTHON_TESTES).exists() else Path(sys.executable)


def env_versionados(arquivos: List[str]) -> List[str]:
    """Arquivos `.env` (ou `.env.*`, exceto `.env.example`) que estão no índice do git."""
    achados = []
    for arq in arquivos:
        nome = Path(arq).name
        if nome == ".env" or (nome.startswith(".env.") and nome != ".env.example"):
            achados.append(arq)
    return achados


def arquivos_no_indice() -> List[str]:
    res = subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True, timeout=60)
    return res.stdout.splitlines() if res.returncode == 0 else []


def registro(caminho: Path, commit: str, passou: bool, modo: str, detalhe: Dict) -> Dict:
    """Grava o resultado da verificação completa (usado pelo painel para liberar a entrega)."""
    dados = {"modo": modo, "commit": commit, "passou": passou, "quando": datetime.now().isoformat(timespec="seconds"),
             **detalhe}
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(caminho)
    return dados


def _commit_atual() -> str:
    res = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=RAIZ, capture_output=True, text=True, timeout=30)
    return res.stdout.strip() if res.returncode == 0 else ""


def _passo(nome: str, comando: List[str], cwd: Path = RAIZ) -> bool:
    print(f"\n▸ {nome}")
    inicio = time.time()
    try:
        ok = subprocess.run(comando, cwd=cwd).returncode == 0
    except OSError as exc:  # ferramenta ausente (ex.: yarn): o passo falha e a verificação registra isso
        print(f"  não foi possível executar {comando[0]}: {exc}")
        ok = False
    print(f"{'✓' if ok else '✗'} {nome} ({time.time() - inicio:.1f} s)")
    return ok


def _comando_yarn(frontend: Path) -> List[str]:
    """O frontend usa yarn (yarn.lock e packageManager no package.json). Sem yarn instalado, usa o corepack
    com a versão declarada em packageManager, sem instalar nada global. Sem nenhum dos dois, devolve 'yarn' e o passo falha.
    Usa o caminho completo achado pelo which: no Windows eles são .cmd, que o subprocess só acha pelo caminho."""
    yarn = shutil.which("yarn")
    if yarn:
        return [yarn]
    try:
        declarado = json.loads((frontend / "package.json").read_text(encoding="utf-8")).get("packageManager", "")
    except (OSError, ValueError):
        declarado = ""
    versao = declarado.split("+")[0] if declarado.startswith("yarn@") else ""
    corepack = shutil.which("corepack")
    if corepack and versao:
        return [corepack, versao]
    return ["yarn"]


def _configuracao() -> bool:
    print("\n▸ configuração do painel")
    from devpanel.store import Store
    problemas = Store().validate()
    for p in problemas:
        print(f"  ✗ {p}")
    print(f"{'✓' if not problemas else '✗'} painel-dev validar")
    return not problemas


def _env() -> bool:
    print("\n▸ arquivos .env fora do git")
    achados = env_versionados(arquivos_no_indice())
    for a in achados:
        print(f"  ✗ {a} está no índice do git: rode `git rm --cached {a}` e mantenha-o no .gitignore")
    print(f"{'✓' if not achados else '✗'} nenhum .env versionado")
    return not achados


def modo_rapido() -> int:
    ok = _configuracao() and _env()
    ok = _passo("testes rápidos (sem a marca lento)",
                [str(PYTHON), "-m", "pytest", "-q", "-m", "not lento"]) and ok
    return 0 if ok else 1


def _cobertura_por_modulo(json_path: Path) -> List[str]:
    dados = json.loads(json_path.read_text(encoding="utf-8"))
    abaixo = []
    for arq, info in dados.get("files", {}).items():
        if not arq.startswith("devpanel/"):
            continue
        pct = info["summary"]["percent_covered"]
        if pct < config.PISO_COBERTURA:
            abaixo.append(f"{arq}: {pct:.1f}% (piso {config.PISO_COBERTURA}%)")
    return abaixo


def modo_completo() -> int:
    commit = _commit_atual()
    print(f"Verificação completa do commit {commit or '(sem git)'}")
    detalhe: Dict = {}
    ok = _configuracao() and _env()
    json_path = RAIZ / "storage" / "verificacao" / "cobertura.json"
    ok_testes = _passo("suíte inteira com cobertura",
                       [str(PYTHON), "-m", "pytest", "-q", "--cov=devpanel", f"--cov-report=json:{json_path}"])
    ok = ok and ok_testes
    if json_path.exists():
        abaixo = _cobertura_por_modulo(json_path)
        for linha in abaixo:
            print(f"  ✗ {linha}")
        detalhe["cobertura_abaixo_do_piso"] = abaixo
        ok = ok and not abaixo
    frontend = RAIZ / "frontend"
    if (frontend / "package.json").exists() and (frontend / "node_modules").exists():
        ok = _passo("build do frontend", _comando_yarn(frontend) + ["build"], cwd=frontend) and ok
    detalhe["testes_passaram"] = ok_testes
    registro(RAIZ / config.ARQUIVO_VERIFICACAO, commit, ok, "completo", detalhe)
    print(f"\n{'✓ verificação completa passou' if ok else '✗ verificação completa FALHOU'} (registrada para o commit {commit})")
    return 0 if ok else 1


def main(argv: List[str]) -> int:
    modo = argv[1] if len(argv) > 1 else "rapido"
    if modo == "rapido":
        return modo_rapido()
    if modo == "completo":
        return modo_completo()
    print("uso: verificar.py rapido|completo")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
