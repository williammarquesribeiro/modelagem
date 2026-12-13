"""Modelos e regras do processo de desenvolvimento por etapas.

Fluxo (as aprovações são SEMPRE do dono, pela tela; o assistente nunca as registra):

  backlog -> proposta -> [APROVA ESCOPO] -> escopo_aprovado -> em_construcao -> em_teste
          -> aguardando_aprovacao -> [APROVA ENTREGA] -> aprovada
                                  -> [REPROVA]        -> reprovada -> em_construcao (nova revisão)
  aprovada --reabrir--> proposta (nova revisão)
  em_construcao/em_teste --bloquear--> bloqueada --retomar--> em_construcao
  qualquer (exceto cancelada) --cancelar--> cancelada (só o dono)
"""
from typing import Dict, List, Literal, Optional, Set, Tuple

from pydantic import BaseModel, Field

ESTADOS = ["backlog", "proposta", "escopo_aprovado", "em_construcao", "em_teste", "bloqueada",
           "aguardando_aprovacao", "aprovada", "reprovada", "cancelada"]

ROTULOS = {
    "backlog": "Backlog (ideia, ainda não discutida)",
    "proposta": "Proposta (aguardando aprovação do escopo)",
    "escopo_aprovado": "Escopo aprovado",
    "em_construcao": "Em construção",
    "em_teste": "Em teste",
    "bloqueada": "Bloqueada (desenvolvida, aguardando o que a libera)",
    "aguardando_aprovacao": "Aguardando aprovação da entrega",
    "aprovada": "Aprovada",
    "reprovada": "Reprovada (volta para construção)",
    "cancelada": "Cancelada",
}

USUARIO = "usuario"      # o dono do projeto: único que aprova, reprova, cancela e resolve bloqueio externo
ASSISTENTE = "claude"    # o assistente, pelo CLI
SISTEMA = "sistema"      # ações automáticas (execução de testes)

# (de, para) -> quem pode fazer. Os portões (aprovações) só aceitam o USUARIO.
TRANSICOES: Dict[Tuple[str, str], Set[str]] = {
    ("backlog", "proposta"): {ASSISTENTE},
    ("proposta", "escopo_aprovado"): {USUARIO},                 # PORTÃO 1
    ("escopo_aprovado", "em_construcao"): {ASSISTENTE},
    ("em_construcao", "em_teste"): {ASSISTENTE},
    ("em_teste", "em_construcao"): {ASSISTENTE},
    ("em_construcao", "bloqueada"): {ASSISTENTE},               # só pelo comando `bloquear`
    ("em_teste", "bloqueada"): {ASSISTENTE},
    ("bloqueada", "em_construcao"): {ASSISTENTE},               # só pelo comando `retomar`
    ("em_teste", "aguardando_aprovacao"): {ASSISTENTE},
    ("aguardando_aprovacao", "aprovada"): {USUARIO},            # PORTÃO 2
    ("aguardando_aprovacao", "reprovada"): {USUARIO},
    ("reprovada", "em_construcao"): {ASSISTENTE},
    ("aprovada", "proposta"): {ASSISTENTE},                     # reabrir (nova revisão)
}
for _de in ESTADOS:
    if _de != "cancelada":
        TRANSICOES[(_de, "cancelada")] = {USUARIO}              # cancelar: só o dono, com motivo

PORTOES = {("proposta", "escopo_aprovado"), ("aguardando_aprovacao", "aprovada"), ("aguardando_aprovacao", "reprovada")}

# Estados em que o escopo já foi aprovado pelo dono.
COM_ESCOPO_APROVADO = {"escopo_aprovado", "em_construcao", "em_teste", "bloqueada", "aguardando_aprovacao",
                       "aprovada", "reprovada"}


class Verificacao(BaseModel):
    """Verificação manual de uma tarefa feita pelo dono (ele vê o que a tarefa pede e registra o que viu)."""
    quando: str
    resultado: Literal["passou", "falhou", "reaberta"]
    observacao: str = ""
    por: str = USUARIO


class Tarefa(BaseModel):
    id: str
    texto: str
    feito: bool = False
    concluida_em: Optional[str] = None
    depende_de: List[str] = Field(default_factory=list)     # tarefas DA MESMA etapa que precisam estar feitas antes
    feita_por: str = ""
    verificacoes: List[Verificacao] = Field(default_factory=list)


class BloqueioExterno(BaseModel):
    """Algo de fora do projeto de que etapas dependem (ex.: aprovação de uma conta). Só o dono o resolve."""
    id: str
    titulo: str
    descricao: str = ""
    resolvido: bool = False
    resolvido_em: Optional[str] = None
    resolvido_por: Optional[str] = None
    comentario: str = ""


class Bloqueio(BaseModel):
    """Por que uma etapa já desenvolvida está parada e o que a libera.
    `aguardando` mistura bloqueios externos (X01), etapas que precisam estar aprovadas (E02) e tarefas (T3)."""
    motivo: str
    aguardando: List[str] = Field(default_factory=list)
    desde: str = ""
    de: str = "em_construcao"


class Decisao(BaseModel):
    id: str
    texto: str
    motivo: str = ""
    data: str = ""
    quem: str = "conversa"


class Escopo(BaseModel):
    entra: List[str] = Field(default_factory=list)
    nao_entra: List[str] = Field(default_factory=list)


class ExecucaoTeste(BaseModel):
    quando: str
    tipo: Literal["automatico", "manual"] = "automatico"
    descricao: str = ""
    resultado: Literal["passou", "falhou"] = "passou"
    total: int = 0
    passaram: int = 0
    falharam: int = 0
    duracao_s: float = 0.0
    commit: str = ""
    sujo: bool = False                      # havia alterações não commitadas na hora do teste
    revisao: int = 1
    arquivos: List[str] = Field(default_factory=list)
    observacao: str = ""


class Testes(BaseModel):
    arquivos: List[str] = Field(default_factory=list)
    execucoes: List[ExecucaoTeste] = Field(default_factory=list)


class Documentacao(BaseModel):
    texto: str = ""
    arquivos: List[str] = Field(default_factory=list)
    readme: List[str] = Field(default_factory=list)


class Commit(BaseModel):
    hash: str
    repo: str = "modelagem"
    mensagem: str = ""
    data: str = ""


class Aprovacao(BaseModel):
    por: str
    em: str
    comentario: str = ""
    retroativa: bool = False


class Aprovacoes(BaseModel):
    escopo: Optional[Aprovacao] = None
    entrega: Optional[Aprovacao] = None


class Reprovacao(BaseModel):
    em: str
    motivo: str
    revisao: int


class Invariante(BaseModel):
    """Algo que a etapa NÃO pode quebrar, ligado ao teste que prova que continua valendo (`tests/arquivo.py::nome`)."""
    texto: str
    teste: str = ""


class Etapa(BaseModel):
    id: str
    titulo: str
    resumo: str = ""
    estado: Literal["backlog", "proposta", "escopo_aprovado", "em_construcao", "em_teste", "bloqueada",
                    "aguardando_aprovacao", "aprovada", "reprovada", "cancelada"] = "backlog"
    revisao: int = 1
    retroativa: bool = False
    criada_em: str = ""
    atualizada_em: str = ""
    objetivo: str = ""
    escopo: Escopo = Field(default_factory=Escopo)
    criterios_aceite: List[str] = Field(default_factory=list)
    riscos: List[str] = Field(default_factory=list)
    tarefas: List[Tarefa] = Field(default_factory=list)
    ultimo_id_tarefa: int = 0                # contador: ids de tarefas removidas nunca são reaproveitados
    decisoes: List[Decisao] = Field(default_factory=list)
    testes: Testes = Field(default_factory=Testes)
    documentacao: Documentacao = Field(default_factory=Documentacao)
    commits: List[Commit] = Field(default_factory=list)
    aprovacoes: Aprovacoes = Field(default_factory=Aprovacoes)
    reprovacoes: List[Reprovacao] = Field(default_factory=list)
    aprovacoes_anteriores: List[dict] = Field(default_factory=list)
    depende_de: List[str] = Field(default_factory=list)     # etapas que precisam estar aprovadas
    externos: List[str] = Field(default_factory=list)       # bloqueios externos que precisam estar resolvidos
    bloqueio: Optional[Bloqueio] = None
    invariantes: List[Invariante] = Field(default_factory=list)


class Evento(BaseModel):
    ts: str
    etapa: str
    evento: str
    ator: str
    detalhe: str = ""
    revisao: Optional[int] = None
