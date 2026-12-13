"""Auxiliares dos testes do painel de desenvolvimento. Tudo roda num diretório temporário, nunca nas etapas reais."""
import itertools
from pathlib import Path

from devpanel.store import Store

SPEC = {
    "objetivo": "Objetivo de teste",
    "escopo": {"entra": ["item de teste"], "nao_entra": ["fora do escopo"]},
    "criterios_aceite": ["critério de teste"],
    "tarefas": ["tarefa A", "tarefa B"],
}


def relogio():
    contador = itertools.count(1)
    return lambda: f"2026-01-01T10:{next(contador):02d}:00"


def make_store(tmp_path: Path, verificacao=None) -> Store:
    """Store isolado: raiz temporária, relógio determinístico e verificação completa controlada pelo teste."""
    return Store(root=tmp_path, clock=relogio(), verificacao=verificacao or (lambda: []))


def criar_proposta(store: Store, titulo: str = "Etapa de teste", spec: dict = None):
    return store.create(titulo, estado="proposta", spec=dict(SPEC) if spec is None else spec)


def em_construcao(store: Store, titulo: str = "Etapa de teste", spec: dict = None):
    e = criar_proposta(store, titulo, spec)
    store.aprovar_escopo(e.id)
    return store.iniciar_construcao(e.id)


def pronta_para_entrega(store: Store, eid: str):
    """Leva a etapa até em_teste com tarefas feitas, teste passando e documentação escrita."""
    e = store.load(eid)
    for t in e.tarefas:
        if not t.feito:
            store.complete_task(eid, t.id)
    store.registrar_teste_manual(eid, "suite de teste", "passou")
    store.set_doc(eid, texto="documentação de teste")
    return store.enviar_para_teste(eid)


def escrever_teste(root: Path, caminho: str, conteudo: str) -> str:
    alvo = root / caminho
    alvo.parent.mkdir(parents=True, exist_ok=True)
    alvo.write_text(conteudo, encoding="utf-8")
    return caminho
