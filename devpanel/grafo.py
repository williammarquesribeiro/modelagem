"""Grafo de dependências: detecção de ciclos e diagrama em Mermaid."""
from typing import Dict, List, Optional


def achar_ciclo(grafo: Dict[str, List[str]]) -> Optional[List[str]]:
    """Devolve um ciclo (lista de nós, fechando no primeiro) se existir; senão None. Arestas: nó -> dependências."""
    visitado: Dict[str, int] = {}     # 0 = em visita, 1 = concluído
    pilha: List[str] = []

    def visita(n: str) -> Optional[List[str]]:
        visitado[n] = 0
        pilha.append(n)
        for m in grafo.get(n, []):
            if m not in grafo:
                continue
            if visitado.get(m) == 0:
                return pilha[pilha.index(m):] + [m]
            if m not in visitado:
                achado = visita(m)
                if achado:
                    return achado
        pilha.pop()
        visitado[n] = 1
        return None

    for n in grafo:
        if n not in visitado:
            achado = visita(n)
            if achado:
                return achado
    return None


def mermaid(nos: Dict[str, str], arestas: List[tuple]) -> str:
    """Diagrama em Mermaid. `nos`: id -> rótulo. `arestas`: (de, para), a seta vai de quem precisa para quem depende."""
    linhas = ["graph LR"]
    for nid, rotulo in nos.items():
        seguro = rotulo.replace('"', "'")
        linhas.append(f'    {nid}["{nid} · {seguro}"]')
    for de, para in arestas:
        linhas.append(f"    {para} --> {de}")
    return "\n".join(linhas)
