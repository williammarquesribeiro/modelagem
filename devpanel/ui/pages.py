"""Telas do painel: visão geral (roadmap em colunas), etapa, dependências, decisões, histórico e processo.

Quem clica aqui é o dono do projeto. Por isso as telas são o único lugar em que aprovação, reprovação, cancelamento,
resolução de bloqueio externo e verificação manual de tarefa são feitas (com ator 'usuario').
"""
import os
from pathlib import Path
from typing import Callable, Dict, List, Optional

from nicegui import run, ui

from devpanel import config
from devpanel.grafo import mermaid
from devpanel.models import ROTULOS, USUARIO, Etapa
from devpanel.runner import run_tests
from devpanel.store import ConflitoEdicao, ProcessoErro, Store
from devpanel.ui.common import (COLUNAS_ROADMAP, LIMITE_APROVADAS, chamar, chip_estado, fmt_dt, frame, medidor,
                                selos_dependencia, vigiar_disco)

EVENTOS_HUMANOS = {
    "etapa_criada": "Etapa criada", "escopo_aprovado_bootstrap": "Escopo aprovado (bootstrap, no chat)",
    "escopo_editado": "Escopo editado", "dependencias_definidas": "Dependências definidas",
    "dependencia_tarefa_definida": "Dependência entre tarefas definida", "tarefa_criada": "Tarefa criada",
    "tarefa_feita": "Tarefa feita", "tarefa_reaberta": "Tarefa reaberta", "verificacao_passou": "Verificação: passou",
    "verificacao_falhou": "Verificação: falhou", "testes_definidos": "Arquivos de teste definidos",
    "testes_rodados": "Testes rodados", "documentacao_escrita": "Documentação escrita",
    "commit_registrado": "Commit registrado", "decisao": "Decisão registrada", "invariante": "Invariante registrado",
    "comentario": "Comentário", "externo_criado": "Bloqueio externo criado", "externo_resolvido": "Bloqueio externo resolvido",
    "externo_reaberto": "Bloqueio externo reaberto", "tarefa_criada_": "Tarefa criada",
    "estado_bloqueada": "Etapa bloqueada", "estado_em_construcao": "Etapa retomada",
    "estado_escopo_aprovado": "Escopo aprovado", "estado_em_teste": "Enviada para teste",
    "estado_aguardando_aprovacao": "Entrega pedida ao dono", "estado_aprovada": "Entrega aprovada",
    "estado_reprovada": "Entrega reprovada", "estado_cancelada": "Etapa cancelada", "estado_proposta": "Reaberta como proposta",
}


def humanize(evento: str) -> str:
    return EVENTOS_HUMANOS.get(evento, evento.replace("_", " ").capitalize())


# ------------------------------------------------------------------ funções puras (testadas sem a tela)
def agrupar_roadmap(etapas: List[Etapa]) -> List[tuple]:
    """Divide as etapas nas colunas do roadmap. Cada estado cai em exatamente uma coluna."""
    colunas = []
    for titulo, estados in COLUNAS_ROADMAP:
        colunas.append((titulo, [e for e in etapas if e.estado in estados]))
    return colunas


def filtrar_aprovadas(etapas: List[Etapa], busca: str = "", mostrar_todas: bool = False) -> List[Etapa]:
    """Coluna Aprovadas: as LIMITE_APROVADAS mais recentes, com busca por id ou título."""
    achadas = [e for e in etapas if not busca or busca.lower() in f"{e.id} {e.titulo}".lower()]
    achadas.sort(key=lambda e: e.atualizada_em or "", reverse=True)
    return achadas if mostrar_todas else achadas[:LIMITE_APROVADAS]


def _store() -> Store:
    raiz = os.environ.get("DEVPANEL_ROOT")
    return Store(root=Path(raiz) if raiz else None)


def _listas(texto: str) -> List[str]:
    return [linha.strip() for linha in (texto or "").splitlines() if linha.strip()]


def _aviso(msg: str, tipo: str = "negative") -> None:
    ui.notify(msg, type=tipo, multi_line=True, close_button=True, timeout=0 if tipo == "negative" else 4000)


def _confirmar(titulo: str, texto: str, ok: str, acao: Callable[[], None], cor: str = "primary") -> None:
    with ui.dialog() as dialogo, ui.card().style("min-width:360px"):
        ui.label(titulo).classes("text-h6")
        ui.label(texto).classes("text-body2")
        with ui.row().classes("justify-end w-full"):
            ui.button("Cancelar", on_click=dialogo.close).props("flat")
            ui.button(ok, color=cor, on_click=lambda: (dialogo.close(), acao())).mark("confirmar")
    dialogo.open()


def _pedir_texto(titulo: str, rotulo: str, ok: str, acao: Callable[[str], None], obrigatorio: bool = True,
                 cor: str = "primary") -> None:
    with ui.dialog() as dialogo, ui.card().style("min-width:420px"):
        ui.label(titulo).classes("text-h6")
        campo = ui.textarea(label=rotulo).props("outlined autogrow").classes("w-full").mark("texto-dialogo")

        def confirmar() -> None:
            if obrigatorio and not campo.value.strip():
                _aviso("Escreva o motivo para continuar.")
                return
            dialogo.close()
            acao(campo.value.strip())

        with ui.row().classes("justify-end w-full"):
            ui.button("Cancelar", on_click=dialogo.close).props("flat")
            ui.button(ok, color=cor, on_click=confirmar).mark("confirmar-texto")
    dialogo.open()


def _reabrir_tarefa(store: Store, eid: str, tid: str, executar) -> Callable[[str], None]:
    return lambda motivo: executar(lambda: store.reabrir_tarefa(eid, tid, motivo, ator=USUARIO), "Tarefa reaberta")


def _reabrir_externo(store: Store, xid: str, corpo) -> Callable[[str], None]:
    def acao(motivo: str) -> None:
        try:
            store.reabrir_externo(xid, motivo, ator=USUARIO)
        except ProcessoErro as exc:
            _aviso(str(exc))
            return
        corpo.refresh()
    return acao


def _resolver_externo(store: Store, xid: str, corpo) -> Callable[[str], None]:
    def acao(comentario: str) -> None:
        try:
            store.resolver_externo(xid, comentario, ator=USUARIO)
        except ProcessoErro as exc:
            _aviso(str(exc))
            return
        corpo.refresh()
    return acao


# ------------------------------------------------------------------ rotas
def register() -> None:

    # -------------------------------------------------------------- visão geral
    @ui.page("/")
    def pagina_visao():
        store = _store()

        @ui.refreshable
        def corpo():
            etapas = store.all()
            ov = store.overview()
            with ui.row().classes("w-full gap-3"):
                for rotulo, valor in (("Etapas aprovadas", f"{ov['aprovadas']}/{ov['etapas']}"),
                                      ("Tarefas concluídas", f"{ov['tarefas_feitas']}/{ov['tarefas_total']}"),
                                      ("Com teste passando", str(ov["com_teste_passando"])),
                                      ("Aguardando você", str(len(ov["aguardando_voce"])))):
                    with ui.card().style("flex:1 1 180px; min-width:160px"):
                        ui.label(rotulo).classes("text-caption text-grey-8")
                        ui.label(valor).classes("text-h4 text-weight-bold").mark(f"indicador-{rotulo}")
            if ov["aguardando_voce"]:
                with ui.card().classes("w-full").style("border:2px solid #d97706"):
                    ui.label("Aguardando você").classes("text-subtitle1 text-weight-bold")
                    for eid in ov["aguardando_voce"]:
                        e = store.load(eid)
                        acao = "Aprovar o escopo" if e.estado == "proposta" else "Aprovar a entrega"
                        with ui.row().classes("w-full items-center justify-between no-wrap"):
                            ui.label(f"{e.id} · {e.titulo}")
                            ui.button(f"{acao} →", on_click=chamar(ui.navigate.to, f"/etapa/{eid}")).props("outline no-caps")
            if ov["prontas"] or ov["bloqueadas_dependencia"] or ov["para_retomar"]:
                with ui.row().classes("w-full gap-3 items-start"):
                    with ui.card().style("flex:1 1 360px"):
                        ui.label("Prontas para começar").classes("text-subtitle1 text-weight-bold")
                        for eid in ov["prontas"]:
                            ui.link(f"{eid} · {store.load(eid).titulo}", f"/etapa/{eid}")
                        if not ov["prontas"]:
                            ui.label("Nenhuma no momento.").classes("text-grey-7")
                    with ui.card().style("flex:1 1 360px"):
                        ui.label("Bloqueadas por dependência").classes("text-subtitle1 text-weight-bold")
                        for eid in ov["bloqueadas_dependencia"]:
                            ui.link(f"{eid} · {store.load(eid).titulo}", f"/etapa/{eid}")
                        for eid in ov["para_retomar"]:
                            ui.link(f"{eid} · {store.load(eid).titulo}", f"/etapa/{eid}")
                            ui.label("liberada: pode retomar o desenvolvimento").classes("text-caption text-grey-8")
            with ui.row().classes("w-full gap-3 items-start no-wrap").style("overflow-x:auto"):
                for titulo, etapas_coluna in agrupar_roadmap(etapas):
                    if titulo == "Aprovadas":
                        busca = {"texto": ""}
                        mostrar = {"todas": False}

                        @ui.refreshable
                        def aprovadas():
                            lista = filtrar_aprovadas(etapas_coluna, busca["texto"], mostrar["todas"])
                            for e in lista:
                                _cartao(store, e)
                            total = len(etapas_coluna)
                            if total > LIMITE_APROVADAS and not mostrar["todas"]:
                                ui.button(f"Mostrar todas ({total})", on_click=lambda: (mostrar.update(todas=True), aprovadas.refresh())) \
                                    .props("flat no-caps")

                        with ui.column().style("flex:0 0 230px; min-width:230px").mark("coluna-Aprovadas"):
                            ui.label(f"{titulo} ({len(etapas_coluna)})").classes("text-subtitle2 text-weight-bold")
                            ui.input(placeholder="Buscar", on_change=lambda ev: (busca.update(texto=ev.value), aprovadas.refresh())) \
                                .props("dense outlined clearable")
                            aprovadas()
                    else:
                        with ui.column().style("flex:0 0 230px; min-width:230px").mark(f"coluna-{titulo}"):
                            ui.label(f"{titulo} ({len(etapas_coluna)})").classes("text-subtitle2 text-weight-bold")
                            for e in etapas_coluna:
                                _cartao(store, e)

        with frame("Visão geral · roadmap das etapas", "/"):
            corpo()
        vigiar_disco(store, corpo.refresh)

    def _cartao(store: Store, e: Etapa) -> None:
        p = store.progress(e)
        with ui.card().classes("w-full cursor-pointer").style("min-width:210px") \
                .on("click", chamar(ui.navigate.to, f"/etapa/{e.id}")).mark(f"cartao-{e.id}"):
            ui.label(f"{e.id} · {e.titulo}").classes("text-weight-bold")
            chip_estado(e.estado)
            medidor(p["tarefas_feitas"], p["tarefas_total"], "construção")
            ui.label(f"testes: {'passando' if p['teste_passou'] else 'pendente'} · revisão {e.revisao}") \
                .classes("text-caption text-grey-8")
            selos_dependencia(store, e)

    # -------------------------------------------------------------- etapa
    @ui.page("/etapa/{etapa_id}")
    def pagina_etapa(etapa_id: str):
        store = _store()
        try:
            store.load(etapa_id)
        except ProcessoErro as exc:
            with frame("Etapa não encontrada", "/"):
                ui.label(str(exc))
            return

        def executar(acao: Callable[[], object], sucesso: str) -> bool:
            try:
                acao()
            except ProcessoErro as exc:
                _aviso(str(exc))
                return False
            _aviso(sucesso, "positive")
            corpo.refresh()
            return True

        @ui.refreshable
        def corpo():
            e = store.load(etapa_id)
            p = store.progress(e)
            with ui.row().classes("items-center gap-4"):
                chip_estado(e.estado)
                ui.label(f"revisão {e.revisao}").classes("text-grey-8")
                medidor(p["tarefas_feitas"], p["tarefas_total"], "construção")
            ui.label(e.resumo or e.objetivo).classes("text-body1 text-grey-9")
            _acoes_do_dono(store, e, executar, corpo)

            with ui.tabs().classes("w-full") as abas:
                t_geral = ui.tab("Geral")
                t_escopo = ui.tab("Escopo")
                t_tarefas = ui.tab("Tarefas")
                t_decisoes = ui.tab("Decisões")
                t_testes = ui.tab("Testes")
                t_doc = ui.tab("Documentação")
                t_hist = ui.tab("Histórico")
                t_aprov = ui.tab("Aprovações")
            with ui.tab_panels(abas, value=t_geral).classes("w-full"):
                with ui.tab_panel(t_geral):
                    _aba_geral(store, e)
                with ui.tab_panel(t_escopo):
                    _aba_escopo(store, e, corpo)
                with ui.tab_panel(t_tarefas):
                    _aba_tarefas(store, e, executar, corpo)
                with ui.tab_panel(t_decisoes):
                    for d in e.decisoes:
                        ui.label(f"{d.id} · {d.texto}").classes("text-weight-medium")
                        if d.motivo:
                            ui.label(f"motivo: {d.motivo}").classes("text-caption text-grey-8")
                    if not e.decisoes:
                        ui.label("Nenhuma decisão registrada.").classes("text-grey-7")
                with ui.tab_panel(t_testes):
                    _aba_testes(store, e, corpo)
                with ui.tab_panel(t_doc):
                    if e.documentacao.texto:
                        ui.markdown(e.documentacao.texto)
                    else:
                        ui.label("Sem documentação ainda.").classes("text-grey-7")
                    if e.documentacao.arquivos:
                        ui.label("Arquivos: " + ", ".join(e.documentacao.arquivos)).classes("text-caption")
                with ui.tab_panel(t_hist):
                    for ev in reversed(store.history(e.id)):
                        ui.label(f"{fmt_dt(ev.ts)} · {humanize(ev.evento)} · {ev.ator}" +
                                 (f" · {ev.detalhe}" if ev.detalhe else "")).classes("text-body2")
                with ui.tab_panel(t_aprov):
                    _aba_aprovacoes(store, e)

        with frame(f"{etapa_id} · {store.load(etapa_id).titulo}", "/"):
            corpo()
        vigiar_disco(store, corpo.refresh)

    def _acoes_do_dono(store: Store, e: Etapa, executar, corpo) -> None:
        """Só botões que pertencem ao dono. Cada um passa pelo store com ator 'usuario'."""
        with ui.row().classes("gap-2"):
            if e.estado == "proposta":
                ui.button("Aprovar escopo", icon="verified", on_click=lambda: _confirmar(
                    "Aprovar o escopo?", f"Você aprova o escopo de {e.id} para construção?", "Aprovar escopo",
                    lambda: executar(lambda: store.aprovar_escopo(e.id, ator=USUARIO), "Escopo aprovado"))) \
                    .mark("aprovar-escopo")
            if e.estado == "aguardando_aprovacao":
                ui.button("Aprovar entrega", icon="check_circle", color="positive", on_click=lambda: _confirmar(
                    "Aprovar a entrega?", f"Você aprova a entrega de {e.id}?", "Aprovar entrega",
                    lambda: executar(lambda: store.aprovar_entrega(e.id, ator=USUARIO), "Entrega aprovada"))) \
                    .mark("aprovar-entrega")
                ui.button("Reprovar", icon="undo", color="negative", on_click=lambda: _pedir_texto(
                    "Reprovar a entrega", "Motivo (obrigatório)", "Reprovar",
                    lambda motivo: executar(lambda: store.reprovar_entrega(e.id, motivo, ator=USUARIO), "Entrega reprovada"),
                    cor="negative")).mark("reprovar")
            if e.estado == "aprovada":
                ui.label("Para reabrir (nova revisão), peça ao assistente pelo CLI: painel-dev reabrir " + e.id) \
                    .classes("text-grey-8")
            if e.estado not in ("aprovada", "cancelada"):
                ui.button("Cancelar etapa", icon="cancel", color="grey-7", on_click=lambda: _pedir_texto(
                    "Cancelar a etapa", "Motivo (obrigatório)", "Cancelar etapa",
                    lambda motivo: executar(lambda: store.cancelar(e.id, motivo, ator=USUARIO), "Etapa cancelada"),
                    cor="negative")).props("outline").mark("cancelar")
            if e.estado == "bloqueada" and store.liberada(e):
                ui.label("liberada: o assistente pode retomar o desenvolvimento").classes("text-positive")

    def _aba_geral(store: Store, e: Etapa) -> None:
        if e.objetivo:
            ui.label("Objetivo").classes("text-subtitle2 text-weight-bold")
            ui.label(e.objetivo)
        pend = store.pendencias_dependencia(e)
        if pend:
            ui.label("Dependências pendentes").classes("text-subtitle2 text-weight-bold")
            for p in pend:
                ui.label(f"{p['id']} · {p['titulo']} ({p['estado']})")
        if e.bloqueio:
            ui.label("Bloqueada").classes("text-subtitle2 text-weight-bold")
            ui.label(f"Motivo: {e.bloqueio.motivo}")
            for item in store.itens_do_bloqueio(e):
                ui.label(f"{'✓' if item['resolvido'] else '…'} {item['id']} · {item['titulo']}")
        if e.invariantes:
            ui.label("O que não pode quebrar").classes("text-subtitle2 text-weight-bold")
            for inv in e.invariantes:
                ui.label(f"• {inv.texto}" + (f"  [{inv.teste}]" if inv.teste else ""))

    def _aba_escopo(store: Store, e: Etapa, corpo) -> None:
        if e.estado in ("backlog", "proposta"):
            ui.button("Editar escopo", icon="edit", on_click=lambda: _editar_escopo(store, e.id, corpo)).mark("editar-escopo")
        else:
            ui.label("O escopo já foi aprovado. Para mudá-lo, reabra a etapa com um motivo.").classes("text-grey-8")
        for titulo, itens in (("O que entra", e.escopo.entra), ("O que não entra", e.escopo.nao_entra),
                              ("Critérios de aceite", e.criterios_aceite), ("Riscos", e.riscos)):
            ui.label(titulo).classes("text-subtitle2 text-weight-bold")
            for item in itens:
                ui.label(f"• {item}")

    def _editar_escopo(store: Store, eid: str, corpo) -> None:
        e = store.load(eid)
        base = store.escopo_snapshot(e)
        with ui.dialog() as dialogo, ui.card().style("min-width:640px"):
            ui.label(f"Editar escopo de {eid} (um item por linha)").classes("text-h6")
            campos = {
                "objetivo": ui.textarea("Objetivo", value=e.objetivo).props("outlined autogrow").classes("w-full"),
                "resumo": ui.textarea("Resumo", value=e.resumo).props("outlined autogrow").classes("w-full"),
                "entra": ui.textarea("O que entra", value="\n".join(e.escopo.entra)).props("outlined autogrow").classes("w-full"),
                "nao_entra": ui.textarea("O que não entra", value="\n".join(e.escopo.nao_entra)).props("outlined autogrow").classes("w-full"),
                "criterios_aceite": ui.textarea("Critérios de aceite", value="\n".join(e.criterios_aceite)).props("outlined autogrow").classes("w-full"),
                "riscos": ui.textarea("Riscos", value="\n".join(e.riscos)).props("outlined autogrow").classes("w-full"),
                "tarefas_pendentes": ui.textarea("Tarefas pendentes", value="\n".join(t.texto for t in e.tarefas if not t.feito))
                    .props("outlined autogrow").classes("w-full"),
            }

            def valores() -> Dict[str, object]:
                saida = {}
                for chave, campo in campos.items():
                    saida[chave] = campo.value if chave in ("objetivo", "resumo") else _listas(campo.value)
                return saida

            def salvar(forcar: bool = False) -> None:
                try:
                    store.editar_escopo(eid, valores(), ator=USUARIO, base=base, forcar=forcar)
                except ConflitoEdicao as exc:
                    _confirmar("A etapa mudou desde que você abriu",
                               f"Campos alterados por outra pessoa ou pelo assistente: {', '.join(exc.campos)}. "
                               "Sobrescrever mesmo assim?", "Sobrescrever mesmo assim",
                               lambda: salvar(forcar=True), cor="negative")
                    return
                except ProcessoErro as exc:
                    _aviso(str(exc))
                    return
                dialogo.close()
                _aviso("Escopo salvo (estado e aprovações não mudaram)", "positive")
                corpo.refresh()

            with ui.row().classes("justify-end w-full"):
                ui.button("Cancelar", on_click=dialogo.close).props("flat")
                ui.button("Salvar", on_click=lambda: salvar()).mark("salvar-escopo")
        dialogo.open()

    def _aba_tarefas(store: Store, e: Etapa, executar, corpo) -> None:
        if not e.tarefas:
            ui.label("Nenhuma tarefa.").classes("text-grey-7")
        for t in e.tarefas:
            bloqueio = store.tarefa_bloqueada_por(e, t)
            with ui.row().classes("w-full items-center justify-between no-wrap").mark(f"tarefa-{t.id}"):
                with ui.column().classes("gap-0"):
                    ui.label(f"{'✓' if t.feito else '○'} {t.id} · {t.texto}")
                    if bloqueio and not t.feito:
                        ui.label(f"aguarda {', '.join(bloqueio)}").classes("text-caption text-grey-8")
                    if t.feito:
                        ui.label(f"feita por {t.feita_por or '—'} em {fmt_dt(t.concluida_em or '')}").classes("text-caption text-grey-8")
                    for v in t.verificacoes[-1:]:
                        ui.label(f"última: {v.resultado} · {v.observacao}").classes("text-caption text-grey-8")
                if e.estado == "em_construcao" and not t.feito:
                    ui.button("Registrar verificação", on_click=chamar(_verificar, store, e.id, t.id, executar)) \
                        .props("outline no-caps").set_enabled(not bloqueio).mark(f"verificar-{t.id}")
                if t.feito and e.estado in ("em_construcao", "bloqueada"):
                    ui.button("Reabrir", on_click=chamar(_pedir_texto, f"Reabrir {t.id}", "Por que reabrir? (obrigatório)",
                                                         "Reabrir", _reabrir_tarefa(store, e.id, t.id, executar),
                                                         True, "negative")) \
                        .props("flat no-caps").mark(f"reabrir-{t.id}")

    def _verificar(store: Store, eid: str, tid: str, executar) -> None:
        with ui.dialog() as dialogo, ui.card().style("min-width:460px"):
            ui.label(f"Verificar {tid}").classes("text-h6")
            resultado = ui.radio({"passou": "Passou", "falhou": "Falhou"}, value="passou").props("inline")
            observacao = ui.textarea("O que você viu (obrigatório: tempos, medidas, observações)").props("outlined autogrow") \
                .classes("w-full")

            def confirmar() -> None:
                if not observacao.value.strip():
                    _aviso("Escreva o que você viu.")
                    return
                dialogo.close()
                executar(lambda: store.registrar_verificacao(eid, tid, resultado.value, observacao.value.strip(), ator=USUARIO),
                         "Verificação registrada")

            with ui.row().classes("justify-end w-full"):
                ui.button("Cancelar", on_click=dialogo.close).props("flat")
                ui.button("Registrar", on_click=confirmar).mark("registrar-verificacao")
        dialogo.open()

    def _aba_testes(store: Store, e: Etapa, corpo) -> None:
        async def rodar(tudo: bool) -> None:
            try:
                execucao = await run.io_bound(run_tests, [] if tudo else e.testes.arquivos, store.root)
            except Exception as exc:
                _aviso(f"Não foi possível rodar os testes: {exc}")
                return
            store.registrar_execucao(e.id, execucao, ator=USUARIO)
            passou = execucao.resultado == "passou"
            _aviso(f"Testes passaram: {execucao.passaram} ok" if passou else
                   f"Testes falharam: {execucao.falharam} falhas", "positive" if passou else "negative")
            corpo.refresh()

        with ui.row().classes("gap-2"):
            if e.testes.arquivos:
                ui.button("Rodar testes da etapa", icon="play_arrow", on_click=lambda: rodar(False)).mark("rodar-testes")
            else:
                ui.label("Esta etapa ainda não tem arquivos de teste definidos.").classes("text-grey-8")
            ui.button("Rodar suíte completa", icon="all_inclusive", on_click=lambda: rodar(True)).props("outline").mark("rodar-suite")
        if e.testes.arquivos:
            ui.label("Arquivos: " + ", ".join(e.testes.arquivos)).classes("text-caption")
        for r in reversed(e.testes.execucoes):
            cor = "text-positive" if r.resultado == "passou" else "text-negative"
            ui.label(f"{fmt_dt(r.quando)} · r{r.revisao} · {r.tipo} · {r.resultado} · {r.passaram} ok, {r.falharam} falhas "
                     f"· {r.commit or '—'} · {r.descricao[:80]}").classes(cor)

    def _aba_aprovacoes(store: Store, e: Etapa) -> None:
        for titulo, aprov in (("Escopo", e.aprovacoes.escopo), ("Entrega", e.aprovacoes.entrega)):
            if aprov:
                ui.label(f"{titulo}: aprovado por {aprov.por} em {fmt_dt(aprov.em)}" +
                         (f" · {aprov.comentario}" if aprov.comentario else ""))
            else:
                ui.label(f"{titulo}: ainda não aprovado")
        if e.estado in ("em_teste", "aguardando_aprovacao"):
            pend = store.pendencias_entrega(e)
            if pend:
                ui.label("Para pedir a entrega, falta:").classes("text-subtitle2 text-weight-bold")
                for p in pend:
                    ui.label(f"• {p}")
            else:
                ui.label("Pronta para a sua aprovação da entrega.").classes("text-positive")

    # -------------------------------------------------------------- dependências
    @ui.page("/dependencias")
    def pagina_dependencias():
        store = _store()

        @ui.refreshable
        def corpo():
            etapas = store.all()
            externos = store.externos()
            nos = {e.id: f"{e.titulo}" for e in etapas}
            nos.update({x.id: x.titulo for x in externos})
            arestas = []
            for e in etapas:
                for d in e.depende_de:
                    arestas.append((e.id, d))
                for x in e.externos:
                    arestas.append((e.id, x))
            ui.label("Diagrama (a seta vai de quem precisa estar pronto para quem depende dele)").classes("text-subtitle2")
            ui.code(mermaid(nos, arestas), language="mermaid")
            ui.label("Bloqueios externos").classes("text-subtitle1 text-weight-bold")
            if not externos:
                ui.label("Nenhum bloqueio externo cadastrado.").classes("text-grey-7")
            for x in externos:
                with ui.row().classes("items-center justify-between w-full no-wrap").mark(f"externo-{x.id}"):
                    ui.label(f"{x.id} · {x.titulo} · {'resolvido' if x.resolvido else 'pendente'}")
                    if x.resolvido:
                        ui.button("Reabrir", on_click=chamar(_pedir_texto, f"Reabrir {x.id}", "Motivo (obrigatório)", "Reabrir",
                                                             _reabrir_externo(store, x.id, corpo), True, "negative")) \
                            .props("flat no-caps")
                    else:
                        ui.button("Marcar como resolvido", icon="check", on_click=chamar(
                            _pedir_texto, f"Resolver {x.id}", "Comentário (opcional)", "Resolver",
                            _resolver_externo(store, x.id, corpo), False)).mark(f"resolver-{x.id}")
            ui.label("Etapas e dependências").classes("text-subtitle1 text-weight-bold")
            for e in etapas:
                pend = store.pendencias_dependencia(e) if (e.depende_de or e.externos) else []
                ui.label(f"{e.id} · {e.titulo} · {ROTULOS.get(e.estado, e.estado)}" +
                         (f" · depende de {', '.join(e.depende_de + e.externos)}" if e.depende_de or e.externos else "") +
                         (f" · pendente: {', '.join(p['id'] for p in pend)}" if pend else ""))

        with frame("Dependências", "/dependencias"):
            corpo()
        vigiar_disco(store, corpo.refresh)

    # -------------------------------------------------------------- decisões e histórico
    @ui.page("/decisoes")
    def pagina_decisoes():
        store = _store()
        with frame("Decisões", "/decisoes"):
            for e in store.all():
                for d in e.decisoes:
                    with ui.card().classes("w-full"):
                        ui.label(f"{e.id} · {d.id} · {d.texto}").classes("text-weight-medium")
                        if d.motivo:
                            ui.label(f"Motivo: {d.motivo}").classes("text-caption text-grey-8")
            if not any(e.decisoes for e in store.all()):
                ui.label("Nenhuma decisão registrada.").classes("text-grey-7")

    @ui.page("/historico")
    def pagina_historico():
        store = _store()
        with frame("Histórico", "/historico"):
            for ev in reversed(store.history(limit=300)):
                ui.label(f"{fmt_dt(ev.ts)} · {ev.etapa} · {humanize(ev.evento)} · {ev.ator}" +
                         (f" · {ev.detalhe}" if ev.detalhe else "")).classes("text-body2")

    # -------------------------------------------------------------- processo
    @ui.page("/processo")
    def pagina_processo():
        guia = Path(_store().root) / config.CAMINHO_GUIA
        with frame("Processo", "/processo"):
            if guia.exists():
                ui.markdown(guia.read_text(encoding="utf-8"))
            else:
                ui.label(f"Guia ainda não escrito: {config.CAMINHO_GUIA}").classes("text-grey-7")
