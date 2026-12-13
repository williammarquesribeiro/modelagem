"""CLI do assistente (`painel-dev`). Não tem comandos de aprovação, reprovação, cancelamento nem resolução de bloqueio externo:
essas ações são só do dono, pela tela. Sem argumentos, abre a interface."""
import functools
import os
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

import typer
import yaml

from devpanel import config
from devpanel.models import ASSISTENTE, ESTADOS, ROTULOS, Commit, ExecucaoTeste
from devpanel.runner import run_tests
from devpanel.store import ProcessoErro, Store

app = typer.Typer(add_completion=False, no_args_is_help=False, help="Painel de desenvolvimento por etapas.")
tarefa_app = typer.Typer(help="Tarefas de uma etapa.")
testes_app = typer.Typer(help="Testes de uma etapa.")
dep_app = typer.Typer(help="Dependências entre etapas e tarefas.")
externo_app = typer.Typer(help="Bloqueios externos compartilhados.")
app.add_typer(tarefa_app, name="tarefa")
app.add_typer(testes_app, name="testes")
app.add_typer(dep_app, name="dependencia")
app.add_typer(externo_app, name="externo")


def _store() -> Store:
    """Raiz do projeto, ou DEVPANEL_ROOT (usado pelos testes para não tocar nas etapas reais)."""
    raiz = os.environ.get("DEVPANEL_ROOT")
    return Store(root=Path(raiz) if raiz else None)


def _guard(fn):
    """Converte erros de regra em mensagem curta e código de saída 1."""
    @functools.wraps(fn)
    def envolvido(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ProcessoErro as exc:
            typer.secho(f"✗ {exc}", fg=typer.colors.RED, err=True)
            raise typer.Exit(code=1)
    return envolvido


@app.callback(invoke_without_command=True)
def main(ctx: typer.Context):
    if ctx.invoked_subcommand is None:
        _open_ui(config.PORTA_PAINEL, abrir=False)


def _open_ui(porta: int, abrir: bool):
    from devpanel.ui.app import serve
    serve(porta=porta, abrir_navegador=abrir)


@app.command("ui")
def ui_cmd(porta: int = typer.Option(config.PORTA_PAINEL, "--porta"),
           abrir: bool = typer.Option(False, "--abrir/--nao-abrir")):
    """Abre a interface web em 127.0.0.1."""
    _open_ui(porta, abrir)


@app.command("list")
@_guard
def list_cmd(estado: Optional[str] = typer.Option(None, "--estado", "-e")):
    """Lista as etapas e o que aguarda o dono."""
    s = _store()
    etapas = s.all()
    if estado:
        if estado not in ESTADOS:
            raise ProcessoErro(f"estado desconhecido: {estado}")
        etapas = [e for e in etapas if e.estado == estado]
    ov = s.overview()
    if ov["aguardando_voce"]:
        typer.secho("Aguardando você: " + ", ".join(ov["aguardando_voce"]), fg=typer.colors.YELLOW)
    for e in etapas:
        typer.echo(f"{e.id}  {e.estado:<22} r{e.revisao}  {e.titulo}")
    if not etapas:
        typer.echo("Nenhuma etapa ainda.")


@app.command("show")
@_guard
def show_cmd(etapa: str):
    """Mostra uma etapa."""
    s = _store()
    e = s.load(etapa)
    p = s.progress(e)
    typer.secho(f"{e.id} · {e.titulo}", bold=True)
    typer.echo(f"Estado: {ROTULOS.get(e.estado, e.estado)} · revisão {e.revisao}")
    typer.echo(f"Tarefas: {p['tarefas_feitas']}/{p['tarefas_total']} · teste passando na revisão: {'sim' if p['teste_passou'] else 'não'}")
    if e.objetivo:
        typer.echo(f"Objetivo: {e.objetivo}")
    for t in e.tarefas:
        typer.echo(f"  [{'x' if t.feito else ' '}] {t.id} {t.texto}")
    pend = s.pendencias_dependencia(e) if e.depende_de or e.externos else []
    if pend:
        typer.echo("Dependências pendentes: " + ", ".join(p_["id"] for p_ in pend))
    if e.bloqueio:
        typer.echo(f"Bloqueada: {e.bloqueio.motivo} (aguardando {', '.join(e.bloqueio.aguardando)})")


@app.command("novo")
@_guard
def novo_cmd(titulo: str, estado: str = typer.Option("backlog", "--estado"),
             arquivo: Optional[Path] = typer.Option(None, "--arquivo", help="YAML com objetivo, escopo, criterios_aceite, tarefas..."),
             etapa_id: Optional[str] = typer.Option(None, "--id")):
    """Cria uma etapa (backlog ou proposta)."""
    spec = yaml.safe_load(arquivo.read_text(encoding="utf-8")) if arquivo else {}
    store = _store()
    e = store.create(titulo, etapa_id=etapa_id, estado=estado, ator=ASSISTENTE, spec=spec or {})
    for aviso in store.avisos:
        typer.echo(f"⚠ {aviso}", err=True)
    typer.echo(f"✓ {e.id} criada como {e.estado}")


@app.command("escopo")
@_guard
def escopo_ajustar(acao: str, etapa: str, arquivo: Path = typer.Option(..., "--arquivo")):
    """`escopo ajustar ETAPA --arquivo ajuste.yaml`: só backlog e proposta, a pedido do dono."""
    if acao != "ajustar":
        raise ProcessoErro("ação desconhecida: use 'escopo ajustar'")
    dados = yaml.safe_load(arquivo.read_text(encoding="utf-8")) or {}
    campos = {}
    for chave in ("objetivo", "resumo", "criterios_aceite", "riscos"):
        if chave in dados:
            campos[chave] = dados[chave]
    escopo = dados.get("escopo") or {}
    if "entra" in escopo:
        campos["entra"] = escopo["entra"]
    if "nao_entra" in escopo:
        campos["nao_entra"] = escopo["nao_entra"]
    if "tarefas" in dados:
        campos["tarefas_pendentes"] = dados["tarefas"]
    _store().editar_escopo(etapa, campos, ator=ASSISTENTE)
    typer.echo(f"✓ escopo de {etapa} ajustado (registrado no histórico)")


@tarefa_app.command("add")
@_guard
def tarefa_add(etapa: str, texto: str, depende: List[str] = typer.Option([], "--depende", "-d")):
    """Adiciona uma tarefa à etapa."""
    t = _store().add_task(etapa, texto, depende_de=depende)
    typer.echo(f"✓ {t.id} criada em {etapa}")


@tarefa_app.command("corrigir")
@_guard
def tarefa_corrigir(etapa: str, tarefa_id: str, texto: str = typer.Option(..., "--texto"),
                    motivo: str = typer.Option(..., "--motivo")):
    """Corrige o texto de uma tarefa (motivo obrigatório; vai para o histórico com o texto antigo)."""
    t = _store().corrigir_texto_tarefa(etapa, tarefa_id, texto, motivo)
    typer.echo(f"✓ {t.id} de {etapa} corrigida: {t.texto}")


@tarefa_app.command("feita")
@_guard
def tarefa_feita(etapa: str, tarefa_id: str):
    """Marca uma tarefa como feita."""
    t = _store().complete_task(etapa, tarefa_id)
    typer.echo(f"✓ {t.id} feita")


@app.command("decisao")
@_guard
def decisao_cmd(etapa: str, texto: str, motivo: str = typer.Option("", "--motivo")):
    """Registra uma decisão com o motivo."""
    d = _store().add_decision(etapa, texto, motivo)
    typer.echo(f"✓ {d.id} registrada em {etapa}")


@app.command("invariante")
@_guard
def invariante_cmd(etapa: str, texto: str, teste: str = typer.Option("", "--teste", help="arquivo.py::nome_do_teste")):
    """Registra algo que a etapa não pode quebrar, com o teste que prova."""
    _store().add_invariante(etapa, texto, teste)
    typer.echo(f"✓ invariante registrado em {etapa}")


@app.command("doc")
@_guard
def doc_cmd(etapa: str, arquivo: Optional[Path] = typer.Option(None, "--arquivo"),
            arquivos: str = typer.Option("", "--arquivos", help="arquivos criados/alterados, separados por vírgula"),
            readme: List[str] = typer.Option([], "--readme", help="seções do README tocadas")):
    """Grava a documentação da etapa (texto em markdown)."""
    texto = arquivo.read_text(encoding="utf-8") if arquivo else None
    lista = [a.strip() for a in arquivos.split(",") if a.strip()] if arquivos else None
    _store().set_doc(etapa, texto=texto, arquivos=lista, readme=readme or None)
    typer.echo(f"✓ documentação de {etapa} gravada")


@testes_app.command("definir")
@_guard
def testes_definir(etapa: str, arquivos: List[str]):
    """Define os arquivos de teste da etapa."""
    _store().definir_testes(etapa, arquivos)
    typer.echo(f"✓ testes de {etapa}: {', '.join(arquivos)}")


@testes_app.command("rodar")
@_guard
def testes_rodar(etapa: str, tudo: bool = typer.Option(False, "--tudo", help="roda a suíte inteira")):
    """Roda o pytest da etapa e registra o resultado com o commit."""
    s = _store()
    e = s.load(etapa)
    if not tudo and not e.testes.arquivos:
        raise ProcessoErro(f"{etapa} não tem arquivos de teste definidos (use testes definir, ou --tudo)")
    run: ExecucaoTeste = run_tests([] if tudo else e.testes.arquivos, repo=s.root)
    s.registrar_execucao(etapa, run)
    typer.echo(f"{'✓' if run.resultado == 'passou' else '✗'} {run.passaram} ok, {run.falharam} falhas · {run.observacao}")
    if run.resultado != "passou":
        raise typer.Exit(code=1)


@testes_app.command("manual")
@_guard
def testes_manual(etapa: str, descricao: str = typer.Option(..., "--descricao"),
                  resultado: str = typer.Option(..., "--resultado", help="passou ou falhou"),
                  observacao: str = typer.Option("", "--observacao")):
    """Registra um teste feito à mão."""
    _store().registrar_teste_manual(etapa, descricao, resultado, ator=ASSISTENTE, observacao=observacao)
    typer.echo(f"✓ teste manual registrado em {etapa}: {resultado}")


@app.command("commit")
@_guard
def commit_cmd(etapa: str, hash: str, mensagem: str = typer.Option("", "--mensagem"),
               repo: str = typer.Option("modelagem", "--repo")):
    """Registra um commit na etapa (não faz commit)."""
    _store().add_commit(etapa, Commit(hash=hash, repo=repo, mensagem=mensagem))
    typer.echo(f"✓ commit {hash} registrado em {etapa}")


@app.command("avancar")
@_guard
def avancar_cmd(etapa: str, para: str, comentario: str = typer.Option("", "--comentario")):
    """Avança a etapa: em_construcao, em_teste ou aguardando_aprovacao. Aprovações não existem aqui."""
    permitidos = {"em_construcao", "em_teste", "aguardando_aprovacao"}
    if para not in permitidos:
        raise ProcessoErro("o assistente só avança para em_construcao, em_teste ou aguardando_aprovacao; "
                           "aprovações e reprovações são só do dono, pela tela")
    e = _store().transition(etapa, para, ASSISTENTE, comentario)
    typer.echo(f"✓ {etapa} agora está em {e.estado}")


@app.command("bloquear")
@_guard
def bloquear_cmd(etapa: str, motivo: str = typer.Option(..., "--motivo"),
                 aguardando: List[str] = typer.Option(..., "--aguardando", help="X01, E02 ou T3")):
    """Bloqueia uma etapa já desenvolvida que espera algo de fora."""
    _store().bloquear(etapa, motivo, aguardando)
    typer.echo(f"✓ {etapa} bloqueada (aguardando {', '.join(aguardando)})")


@app.command("retomar")
@_guard
def retomar_cmd(etapa: str):
    """Retoma uma etapa bloqueada, só com tudo o que a libera resolvido."""
    _store().retomar(etapa)
    typer.echo(f"✓ {etapa} retomada")


@app.command("reabrir")
@_guard
def reabrir_cmd(etapa: str, motivo: str = typer.Option(..., "--motivo")):
    """Reabre uma etapa aprovada como nova proposta (revisão +1)."""
    avisos = _store().reabrir(etapa, motivo)
    typer.echo(f"✓ {etapa} reaberta como proposta (nova revisão)")
    for a in avisos:
        typer.secho(f"! {a}", fg=typer.colors.YELLOW)


@dep_app.command("definir")
@_guard
def dependencia_definir(etapa: str, etapas: List[str] = typer.Option([], "--etapa", help="etapas que precisam estar aprovadas"),
                        externos: List[str] = typer.Option([], "--externo", help="bloqueios externos X01")):
    """Define as dependências reais da etapa (substitui as anteriores)."""
    _store().definir_dependencias(etapa, etapas, externos)
    typer.echo(f"✓ dependências de {etapa} definidas")


@dep_app.command("tarefa")
@_guard
def dependencia_tarefa(etapa: str, tarefa_id: str, depende: List[str] = typer.Option([], "--depende", "-d")):
    """Define dependências entre tarefas da MESMA etapa."""
    _store().definir_dependencia_tarefa(etapa, tarefa_id, depende)
    typer.echo(f"✓ {tarefa_id} de {etapa} depende de {', '.join(depende) or 'nada'}")


@externo_app.command("novo")
@_guard
def externo_novo(titulo: str, descricao: str = typer.Option("", "--descricao")):
    """Cria um bloqueio externo. Resolver é só do dono, pela tela."""
    x = _store().criar_externo(titulo, descricao)
    typer.echo(f"✓ {x.id} criado: {x.titulo}")


@externo_app.command("listar")
@_guard
def externo_listar():
    """Lista os bloqueios externos."""
    for x in _store().externos():
        typer.echo(f"{x.id}  {'resolvido' if x.resolvido else 'pendente '}  {x.titulo}")


@app.command("validar")
@_guard
def validar_cmd():
    """Confere todas as regras do processo em todas as etapas e no histórico."""
    problemas = _store().validate()
    if not problemas:
        typer.secho("✓ tudo certo", fg=typer.colors.GREEN)
        return
    for p in problemas:
        typer.secho(f"✗ {p}", fg=typer.colors.RED)
    raise typer.Exit(code=1)


@app.command("verificar")
def verificar_cmd(modo: str = typer.Argument("rapido", help="rapido (commit) ou completo (entrega)")):
    """Roda scripts/verificar.py: `rapido` no commit, `completo` antes de pedir a entrega."""
    if modo not in ("rapido", "completo"):
        typer.secho("modo deve ser 'rapido' ou 'completo'", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2)
    res = subprocess.run([sys.executable, str(config.raiz_padrao() / "scripts" / "verificar.py"), modo],
                         cwd=config.raiz_padrao())
    raise typer.Exit(code=res.returncode)
