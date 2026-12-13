"""Caminhos e parâmetros do painel de desenvolvimento deste projeto (Modelagem de Ameaças BMG).

Todos os caminhos são relativos à raiz do repositório. Os testes trocam a raiz por um diretório temporário.
"""
from pathlib import Path

NOME_DO_PROJETO = "Modelagem de Ameaças (BMG)"
PORTA_PAINEL = 8800
HOST = "127.0.0.1"   # fixo: o painel grava aprovações e executa testes; nunca fica exposto na rede

PASTA_ETAPAS = "docs/dev/etapas"
# Ref do remoto onde se conferem os IDs já publicados antes de numerar uma etapa nova.
REF_REMOTO = "origin/main"
ARQUIVO_HISTORICO = "docs/dev/historico.jsonl"
ARQUIVO_EXTERNOS = "docs/dev/externos.yaml"
CAMINHO_GUIA = "docs/dev/README.md"
ARQUIVO_VERIFICACAO = "storage/verificacao/completa.json"

# Alterações nestes caminhos exigem uma verificação completa nova (commits só de docs/ ou README não invalidam).
ARQUIVOS_QUE_DISPARAM_VERIFICACAO = ["backend", "frontend/src", "devpanel", "scripts", "tests", "painel-dev.py"]

PISO_COBERTURA = 95          # % por módulo novo (verificação completa)

# Python usado para rodar a suíte das etapas: o venv de desenvolvimento do painel.
PYTHON_TESTES = ".venv-dev/bin/python"


def raiz_padrao() -> Path:
    return Path(__file__).resolve().parent.parent
