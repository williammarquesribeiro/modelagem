"""Base visual do painel de desenvolvimento. Identidade própria (cabeçalho índigo + selo DESENVOLVIMENTO) para não ser
confundido com outro painel do projeto. Não importa código de produto."""
from contextlib import contextmanager
from typing import Callable

from nicegui import ui

from devpanel.models import ROTULOS, Etapa
from devpanel.store import Store

NAV = [("/", "Visão geral", "dashboard"), ("/dependencias", "Dependências", "account_tree"),
       ("/decisoes", "Decisões", "gavel"), ("/historico", "Histórico", "history"), ("/processo", "Processo", "rule")]

INTERVALO_VIGIA = 2.0   # segundos entre verificações do disco

# estado -> (ícone, rótulo curto, cor Quasar). O texto acompanha a cor: a cor nunca carrega o sentido sozinha.
ESTADO_VISUAL = {
    "backlog": ("inbox", "Backlog", "grey"),
    "proposta": ("lightbulb", "Proposta · aguarda você", "indigo"),
    "escopo_aprovado": ("flag", "Escopo aprovado", "blue-grey"),
    "em_construcao": ("construction", "Em construção", "blue-grey"),
    "em_teste": ("science", "Em teste", "blue-grey"),
    "bloqueada": ("pause_circle", "Bloqueada · espera algo de fora", "deep-orange"),
    "aguardando_aprovacao": ("hourglass_top", "Entrega aguarda você", "amber-9"),
    "aprovada": ("verified", "Aprovada", "green"),
    "reprovada": ("undo", "Reprovada · volta à construção", "deep-orange"),
    "cancelada": ("cancel", "Cancelada", "grey"),
}

# Colunas do roadmap, na ordem da tela. Cada estado aparece em exatamente uma coluna.
COLUNAS_ROADMAP = [
    ("Backlog", ("backlog",)),
    ("Propostas", ("proposta",)),
    ("Em andamento", ("escopo_aprovado", "em_construcao", "em_teste", "reprovada")),
    ("Bloqueado", ("bloqueada",)),
    ("Aguardando aprovação", ("aguardando_aprovacao",)),
    ("Aprovadas", ("aprovada",)),
]
LIMITE_APROVADAS = 20   # cartões da coluna Aprovadas por padrão (as mais recentes); o resto fica atrás de "Mostrar todas"


def chamar(fn: Callable, *args) -> Callable[[], None]:
    """Fábrica de callback sem parâmetros. O NiceGUI passa o evento para callbacks que aceitam argumentos, então
    callbacks com valores padrão (lambda x=valor: ...) receberiam o evento no lugar do valor."""
    def executa() -> None:
        fn(*args)
    return executa


def fmt_dt(ts: str) -> str:
    """ISO (2026-01-01T10:00:00) -> 01/01/2026 10:00. Texto vazio ou inválido volta como está."""
    try:
        from datetime import datetime
        return datetime.fromisoformat(ts).strftime("%d/%m/%Y %H:%M")
    except Exception:
        return ts or ""


def chip_estado(estado: str) -> None:
    icone, rotulo, cor = ESTADO_VISUAL.get(estado, ("help", estado, "grey"))
    with ui.row().classes("items-center gap-1 no-wrap"):
        ui.icon(icone).classes(f"text-{cor}-9" if cor != "grey" else "text-grey-7")
        ui.label(rotulo).classes("text-weight-medium").mark(f"estado-{estado}")


def medidor(feitas: int, total: int, rotulo: str) -> None:
    proporcao = (feitas / total) if total else 0.0
    with ui.column().classes("gap-0").style("min-width:130px"):
        ui.label(f"{rotulo}: {feitas}/{total}" if total else f"{rotulo}: —").classes("text-caption text-grey-8")
        ui.linear_progress(value=proporcao, show_value=False, size="6px").props("color=indigo-6 track-color=grey-3")


def selos_dependencia(store: Store, e: Etapa) -> None:
    """Um selo por dependência pendente (E = etapa, X = bloqueio externo). Some quando ela é resolvida."""
    for p in store.pendencias_dependencia(e):
        ui.badge(f"dep: {p['id']} · {p['titulo']}", color="deep-orange-2").props("outline")


@contextmanager
def frame(titulo: str, atual: str = ""):
    """Cabeçalho com a navegação e o conteúdo centralizado."""
    ui.colors(primary="#3730a3")
    with ui.header().classes("items-center justify-between q-px-md").style("background:#312e81"):
        with ui.row().classes("items-center gap-3"):
            ui.label("Painel de desenvolvimento").classes("text-lg text-weight-bold")
            ui.badge("DESENVOLVIMENTO", color="amber-9").props("outline").style("color:#fde68a; border-color:#fde68a")
        with ui.row().classes("items-center gap-1"):
            for caminho, rotulo, icone in NAV:
                ativo = caminho == atual
                ui.button(rotulo, icon=icone, on_click=chamar(ui.navigate.to, caminho)) \
                    .props(f"flat no-caps {'outline' if ativo else ''}").classes("text-white") \
                    .mark(f"nav-{caminho.strip('/') or 'inicio'}")
    with ui.column().classes("w-full q-pa-md gap-4").style("max-width:1600px; margin:0 auto"):
        ui.label(titulo).classes("text-h5 text-weight-bold").mark("titulo-pagina")
        yield


def vigiar_disco(store: Store, atualizar: Callable[[], None]) -> None:
    """Refaz a tela quando algo em docs/dev muda, sem F5."""
    estado = {"assinatura": store.disk_signature()}

    def checar() -> None:
        nova = store.disk_signature()
        if nova != estado["assinatura"]:
            estado["assinatura"] = nova
            atualizar()

    ui.timer(INTERVALO_VIGIA, checar)


def rotulo_estado(estado: str) -> str:
    return ROTULOS.get(estado, estado)

