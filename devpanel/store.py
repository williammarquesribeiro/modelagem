"""Toda a regra de negócio do painel de desenvolvimento: leitura, escrita, transições, dependências, bloqueio e validação.

Nenhum outro módulo grava as etapas nem o histórico. A interface e a CLI só chamam os métodos daqui.
Escritas são atômicas (arquivo temporário + os.replace) e cada alteração gera uma linha no histórico.
"""
import json
import os
import re
import subprocess
import threading
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import yaml

from devpanel import config
from devpanel.grafo import achar_ciclo
from devpanel.models import (ASSISTENTE, COM_ESCOPO_APROVADO, PORTOES, SISTEMA, TRANSICOES, USUARIO, Aprovacao, Aprovacoes,
                             BloqueioExterno, Bloqueio, Commit, Decisao, Documentacao, Escopo, Etapa, ExecucaoTeste, Evento,
                             Invariante, Reprovacao, Tarefa, Testes, Verificacao)

ETAPA_RE = re.compile(r"^(E\d+)-.*\.yaml$")
ID_RE = re.compile(r"^(E\d+|X\d+|T\d+)$")
HASH_RE = re.compile(r"^[0-9a-f]{7,40}$")


# ---------------------------------------------------------------- erros
class ProcessoErro(Exception):
    """Operação recusada pelas regras do processo. A mensagem é para o dono ler."""


class PermissaoNegada(ProcessoErro):
    """Quem tentou não pode fazer esta transição (ex.: o assistente tentando aprovar)."""


class TransicaoInvalida(ProcessoErro):
    """A transição não existe na tabela ou as pré-condições não estão atendidas."""


class ConflitoEdicao(ProcessoErro):
    """A etapa mudou no disco depois que a edição foi aberta."""

    def __init__(self, mensagem: str, campos: List[str]):
        super().__init__(mensagem)
        self.campos = campos


# ---------------------------------------------------------------- utilitários
def agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def slugify(texto: str) -> str:
    """Nome de arquivo seguro: ASCII, minúsculo, sem acentos nem símbolos."""
    ascii_ = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii").lower()
    limpo = re.sub(r"[^a-z0-9\s-]", "", ascii_)
    return re.sub(r"[\s_-]+", "-", limpo.strip()).strip("-")[:60] or "etapa"


def _texto_item(x: Any) -> str:
    """Um item de lista como texto. Um item com dois-pontos no YAML vira dicionário: devolve 'chave: valor'."""
    if isinstance(x, dict):
        return "; ".join(f"{k}: {v}" for k, v in x.items()).strip()
    return str(x).strip()


def _lista(valor: Any) -> List[str]:
    """Aceita lista ou texto com um item por linha; descarta linhas vazias."""
    if valor is None:
        return []
    if isinstance(valor, str):
        valor = valor.splitlines()
    return [t for t in (_texto_item(x) for x in valor) if t]


def _tipo_item(item: str) -> str:
    if item.startswith("X"):
        return "externo"
    if item.startswith("E"):
        return "etapa"
    if item.startswith("T"):
        return "tarefa"
    return "desconhecido"


class Store:
    def __init__(self, root: Optional[Path] = None, clock: Callable[[], str] = agora,
                 verificacao: Optional[Callable[[], List[str]]] = None):
        self.root = Path(root) if root else config.raiz_padrao()
        self.clock = clock
        self.etapas_dir = self.root / config.PASTA_ETAPAS
        self.historico_path = self.root / config.ARQUIVO_HISTORICO
        self.externos_path = self.root / config.ARQUIVO_EXTERNOS
        self.avisos: List[str] = []  # avisos da última operação (ex.: rede indisponível ao numerar)
        self.verificacao_path = self.root / config.ARQUIVO_VERIFICACAO
        self._checar_verificacao = verificacao or self._verificacao_padrao
        self._lock = threading.RLock()

    # ------------------------------------------------------------ leitura e escrita
    def path_for(self, etapa_id: str) -> Optional[Path]:
        if not self.etapas_dir.exists():
            return None
        achados = [p for p in sorted(self.etapas_dir.glob(f"{etapa_id}-*.yaml"))]
        if len(achados) > 1:
            raise ProcessoErro(f"{etapa_id}: mais de um arquivo de etapa ({', '.join(p.name for p in achados)})")
        return achados[0] if achados else None

    def ids(self) -> List[str]:
        if not self.etapas_dir.exists():
            return []
        ids = []
        for p in sorted(self.etapas_dir.glob("*.yaml")):
            m = ETAPA_RE.match(p.name)
            if m:
                ids.append(m.group(1))
        return sorted(set(ids), key=lambda i: int(i[1:]))

    def load(self, etapa_id: str) -> Etapa:
        path = self.path_for(etapa_id)
        if path is None:
            raise ProcessoErro(f"etapa {etapa_id} não existe")
        return Etapa(**(yaml.safe_load(path.read_text(encoding="utf-8")) or {}))

    def all(self) -> List[Etapa]:
        return [self.load(i) for i in self.ids()]

    def save(self, e: Etapa) -> Path:
        e.atualizada_em = self.clock()
        path = self.path_for(e.id) or (self.etapas_dir / f"{e.id}-{slugify(e.titulo)}.yaml")
        path.parent.mkdir(parents=True, exist_ok=True)
        dados = e.model_dump(mode="json")
        texto = yaml.safe_dump(dados, allow_unicode=True, sort_keys=False, default_flow_style=False)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(texto, encoding="utf-8")
        os.replace(tmp, path)
        return path

    def _log(self, etapa_id: str, evento: str, ator: str, detalhe: str = "", revisao: Optional[int] = None) -> None:
        linha = Evento(ts=self.clock(), etapa=etapa_id, evento=evento, ator=ator, detalhe=detalhe, revisao=revisao)
        self.historico_path.parent.mkdir(parents=True, exist_ok=True)
        with self.historico_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(linha.model_dump(), ensure_ascii=False) + "\n")

    def history(self, etapa_id: Optional[str] = None, limit: Optional[int] = None) -> List[Evento]:
        if not self.historico_path.exists():
            return []
        eventos = []
        for linha in self.historico_path.read_text(encoding="utf-8").splitlines():
            if not linha.strip():
                continue
            try:
                ev = Evento(**json.loads(linha))
            except Exception:
                continue
            if etapa_id is None or ev.etapa == etapa_id:
                eventos.append(ev)
        return eventos[-limit:] if limit else eventos

    def disk_signature(self) -> Tuple:
        """Assinatura do que está no disco; a interface refaz a tela quando ela muda."""
        sinais = []
        if self.etapas_dir.exists():
            for p in sorted(self.etapas_dir.glob("*.yaml")):
                st = p.stat()
                sinais.append((p.name, st.st_mtime_ns, st.st_size))
        for p in (self.historico_path, self.externos_path):
            if p.exists():
                st = p.stat()
                sinais.append((p.name, st.st_mtime_ns, st.st_size))
        return tuple(sinais)

    def _novo_id(self, prefixo: str, existentes: List[str]) -> str:
        n = max([int(i[1:]) for i in existentes if i.startswith(prefixo)] or [0]) + 1
        return f"{prefixo}{n:02d}"

    def _ids_remotos(self) -> List[str]:
        """Ids de etapas já publicados no remoto. Antes de numerar, busca o remoto para não repetir um id que outro
        clone já publicou. Sem repositório git ou sem remoto: lista vazia, sem aviso. Sem rede: lista vazia e aviso."""
        def git(*args: str) -> subprocess.CompletedProcess:
            return subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, text=True, timeout=60)
        try:
            if git("remote", "get-url", "origin").returncode != 0:
                return []
            if git("fetch", "--quiet", "origin").returncode != 0:
                self.avisos.append("não foi possível buscar o remoto: a numeração usou só a pasta local. "
                                   "Confira o id da etapa antes de publicar.")
            lista = git("ls-tree", "-r", "--name-only", config.REF_REMOTO, "--", config.PASTA_ETAPAS)
        except (OSError, subprocess.SubprocessError):
            self.avisos.append("git indisponível: a numeração usou só a pasta local.")
            return []
        if lista.returncode != 0:
            return []
        return [m.group(1) for m in (ETAPA_RE.match(Path(linha).name) for linha in lista.stdout.splitlines()) if m]

    def next_id(self) -> str:
        return self._novo_id("E", self.ids() + self._ids_remotos())

    # ------------------------------------------------------------ criação
    @staticmethod
    def _faltas_proposta(e: Etapa) -> List[str]:
        faltas = []
        if not e.objetivo.strip():
            faltas.append("objetivo")
        if not e.escopo.entra:
            faltas.append("pelo menos um item em 'o que entra'")
        if not e.criterios_aceite:
            faltas.append("pelo menos um critério de aceite")
        if not e.tarefas:
            faltas.append("pelo menos uma tarefa")
        return faltas

    def create(self, titulo: str, *, etapa_id: Optional[str] = None, estado: str = "backlog", ator: str = ASSISTENTE,
               spec: Optional[dict] = None) -> Etapa:
        with self._lock:
            if not titulo.strip():
                raise ProcessoErro("o título é obrigatório")
            spec = spec or {}
            escopo_spec = spec.get("escopo") or {}
            eid = etapa_id or self.next_id()
            if not ID_RE.match(eid) or not eid.startswith("E"):
                raise ProcessoErro(f"id de etapa inválido: {eid}")
            if self.path_for(eid) is not None:
                raise ProcessoErro(f"{eid} já existe")
            agora_ = self.clock()
            e = Etapa(id=eid, titulo=titulo.strip(), resumo=str(spec.get("resumo", "")).strip(),
                      objetivo=str(spec.get("objetivo", "")).strip(),
                      escopo=Escopo(entra=_lista(escopo_spec.get("entra")),
                                    nao_entra=_lista(escopo_spec.get("nao_entra"))),
                      criterios_aceite=_lista(spec.get("criterios_aceite")),
                      riscos=_lista(spec.get("riscos")),
                      depende_de=_lista(spec.get("depende_de")), externos=_lista(spec.get("externos")),
                      criada_em=agora_, atualizada_em=agora_)
            for texto in _lista(spec.get("tarefas")):
                self._adicionar_tarefa(e, texto)
            if estado not in ("backlog", "proposta"):
                raise ProcessoErro("uma etapa nova só pode começar como backlog ou proposta")
            if estado == "proposta":
                faltas = self._faltas_proposta(e)
                if faltas:
                    raise ProcessoErro("proposta incompleta, faltando: " + "; ".join(faltas))
                e.estado = "proposta"
            self._validar_dependencias(e, e.depende_de, e.externos)
            self.save(e)
            self._log(eid, "etapa_criada", ator, f"{titulo.strip()} ({e.estado})", e.revisao)
            return e

    def _adicionar_tarefa(self, e: Etapa, texto: str, depende_de: Optional[List[str]] = None) -> Tarefa:
        e.ultimo_id_tarefa += 1
        t = Tarefa(id=f"T{e.ultimo_id_tarefa}", texto=texto, depende_de=list(depende_de or []))
        e.tarefas.append(t)
        return t

    # ------------------------------------------------------------ verificação completa (gate)
    def _git(self, args: List[str]) -> str:
        res = subprocess.run(["git", *args], cwd=self.root, capture_output=True, text=True, timeout=30)
        if res.returncode != 0:
            raise ProcessoErro(f"git falhou: {res.stderr.strip()[:200]}")
        return res.stdout.strip()

    def _verificacao_padrao(self) -> List[str]:
        """Problemas que impedem o pedido de entrega, segundo o registro da verificação completa."""
        if not self.verificacao_path.exists():
            return ["não há verificação completa registrada (rode: painel-dev verificar completo)"]
        try:
            reg = json.loads(self.verificacao_path.read_text(encoding="utf-8"))
            head = self._git(["rev-parse", "--short", "HEAD"])
            paths = config.ARQUIVOS_QUE_DISPARAM_VERIFICACAO
            sujos = self._git(["status", "--porcelain", "--", *paths])
            mudou = self._git(["diff", "--name-only", reg["commit"], "HEAD", "--", *paths])
        except ProcessoErro as exc:
            return [str(exc)]
        except Exception as exc:
            return [f"não foi possível ler a verificação completa: {exc}"]
        problemas = []
        if not reg.get("passou"):
            problemas.append("a última verificação completa falhou")
        if sujos:
            problemas.append("há alterações não commitadas em arquivos que exigem verificação")
        if mudou:
            problemas.append(f"a verificação é do commit {reg['commit']}, e há mudanças depois dele (HEAD {head})")
        return problemas

    # ------------------------------------------------------------ dependências
    def _validar_dependencias(self, e: Etapa, depende_de: List[str], externos: List[str]) -> None:
        existentes = set(self.ids())
        for d in depende_de:
            if d == e.id:
                raise ProcessoErro(f"{e.id} não pode depender de si mesma")
            if d not in existentes:
                raise ProcessoErro(f"{e.id} depende da etapa {d}, que não existe")
        ext_ids = {x.id for x in self.externos()}
        for x in externos:
            if x not in ext_ids:
                raise ProcessoErro(f"{e.id} depende do bloqueio externo {x}, que não existe")
        grafo = {i: [] for i in existentes}
        for other in self.all():
            if other.id != e.id:
                grafo[other.id] = list(other.depende_de)
        grafo[e.id] = list(depende_de)
        ciclo = achar_ciclo(grafo)
        if ciclo:
            raise ProcessoErro("dependência circular entre etapas: " + " → ".join(ciclo))

    def definir_dependencias(self, etapa_id: str, depende_de: List[str], externos: Optional[List[str]] = None,
                             ator: str = ASSISTENTE) -> Etapa:
        with self._lock:
            e = self.load(etapa_id)
            if e.estado in ("aprovada", "cancelada"):
                raise TransicaoInvalida(f"{etapa_id} está {e.estado}: as dependências não podem mudar")
            externos = _lista(externos) if externos is not None else list(e.externos)
            self._validar_dependencias(e, _lista(depende_de), externos)
            e.depende_de, e.externos = _lista(depende_de), externos
            self.save(e)
            self._log(etapa_id, "dependencias_definidas", ator, f"etapas: {e.depende_de}; externos: {e.externos}", e.revisao)
            return e

    def pendencias_dependencia(self, e: Etapa) -> List[Dict[str, str]]:
        """O que ainda impede a etapa de começar: etapas não aprovadas e bloqueios externos não resolvidos."""
        pend = []
        for d in e.depende_de:
            if self.path_for(d) is None:
                pend.append({"tipo": "etapa", "id": d, "titulo": d, "estado": "inexistente"})
                continue
            alvo = self.load(d)
            if alvo.estado != "aprovada":
                pend.append({"tipo": "etapa", "id": d, "titulo": alvo.titulo, "estado": alvo.estado})
        ext = {x.id: x for x in self.externos()}
        for x in e.externos:
            if x not in ext or not ext[x].resolvido:
                pend.append({"tipo": "externo", "id": x, "titulo": ext[x].titulo if x in ext else x,
                             "estado": "pendente"})
        return pend

    def pronta_para_comecar(self, e: Etapa) -> bool:
        return e.estado == "escopo_aprovado" and not self.pendencias_dependencia(e)

    def definir_dependencia_tarefa(self, etapa_id: str, task_id: str, depende_de: List[str], ator: str = ASSISTENTE) -> Tarefa:
        with self._lock:
            e = self.load(etapa_id)
            t = self._tarefa(e, task_id)
            deps = _lista(depende_de)
            ids = {x.id for x in e.tarefas}
            for d in deps:
                if d == task_id or d not in ids:
                    raise ProcessoErro(f"{task_id} não pode depender de {d} (só de outra tarefa desta etapa)")
            grafo = {x.id: list(x.depende_de) for x in e.tarefas}
            grafo[task_id] = deps
            ciclo = achar_ciclo(grafo)
            if ciclo:
                raise ProcessoErro("dependência circular entre tarefas: " + " → ".join(ciclo))
            t.depende_de = deps
            self.save(e)
            self._log(etapa_id, "dependencia_tarefa_definida", ator, f"{task_id} depende de {deps}", e.revisao)
            return t

    def tarefa_bloqueada_por(self, e: Etapa, t: Tarefa) -> List[str]:
        feitas = {x.id for x in e.tarefas if x.feito}
        return [d for d in t.depende_de if d not in feitas]

    # ------------------------------------------------------------ externos
    def externos(self) -> List[BloqueioExterno]:
        if not self.externos_path.exists():
            return []
        dados = yaml.safe_load(self.externos_path.read_text(encoding="utf-8")) or {}
        return [BloqueioExterno(**x) for x in dados.get("externos", [])]

    def _salvar_externos(self, itens: List[BloqueioExterno]) -> None:
        self.externos_path.parent.mkdir(parents=True, exist_ok=True)
        dados = {"externos": [x.model_dump() for x in itens]}
        tmp = self.externos_path.with_suffix(".tmp")
        tmp.write_text(yaml.safe_dump(dados, allow_unicode=True, sort_keys=False), encoding="utf-8")
        os.replace(tmp, self.externos_path)

    def criar_externo(self, titulo: str, descricao: str = "", ator: str = ASSISTENTE) -> BloqueioExterno:
        with self._lock:
            if not titulo.strip():
                raise ProcessoErro("o título do bloqueio externo é obrigatório")
            itens = self.externos()
            x = BloqueioExterno(id=self._novo_id("X", [i.id for i in itens]), titulo=titulo.strip(), descricao=descricao)
            itens.append(x)
            self._salvar_externos(itens)
            self._log(x.id, "externo_criado", ator, titulo.strip())
            return x

    def _mudar_externo(self, externo_id: str, resolvido: bool, comentario: str, ator: str, evento: str) -> BloqueioExterno:
        itens = self.externos()
        for x in itens:
            if x.id == externo_id:
                x.resolvido = resolvido
                x.resolvido_em = self.clock() if resolvido else None
                x.resolvido_por = ator if resolvido else None
                x.comentario = comentario
                self._salvar_externos(itens)
                self._log(externo_id, evento, ator, comentario)
                return x
        raise ProcessoErro(f"bloqueio externo {externo_id} não existe")

    def resolver_externo(self, externo_id: str, comentario: str = "", ator: str = USUARIO) -> BloqueioExterno:
        if ator != USUARIO:
            raise PermissaoNegada("só o dono resolve um bloqueio externo, pela tela")
        with self._lock:
            return self._mudar_externo(externo_id, True, comentario, ator, "externo_resolvido")

    def reabrir_externo(self, externo_id: str, motivo: str, ator: str = USUARIO) -> BloqueioExterno:
        if ator != USUARIO:
            raise PermissaoNegada("só o dono reabre um bloqueio externo")
        if not motivo.strip():
            raise ProcessoErro("reabrir exige um motivo")
        with self._lock:
            return self._mudar_externo(externo_id, False, motivo.strip(), ator, "externo_reaberto")

    # ------------------------------------------------------------ transições
    def _precondicoes(self, e: Etapa, para: str) -> List[str]:
        erros: List[str] = []
        if (e.estado, para) == ("proposta", "escopo_aprovado"):
            faltas = self._faltas_proposta(e)
            if faltas:
                erros.append("proposta incompleta, faltando: " + "; ".join(faltas))
        if para == "em_construcao" and e.estado in ("escopo_aprovado", "reprovada"):
            pend = self.pendencias_dependencia(e)
            if pend:
                erros.append("dependências pendentes: " + ", ".join(p["id"] for p in pend))
        if para == "em_teste" and (not e.tarefas or any(not t.feito for t in e.tarefas)):
            erros.append("há tarefas não concluídas")
        if para == "aguardando_aprovacao":
            if any(not t.feito for t in e.tarefas):
                erros.append("há tarefas não concluídas")
            if not self._teste_passou_na_revisao(e):
                erros.append(f"não há teste passando na revisão {e.revisao}")
            if not e.documentacao.texto.strip():
                erros.append("falta a documentação da etapa")
            erros += [f"verificação completa: {p}" for p in self._checar_verificacao()]
        return erros

    def pendencias_entrega(self, e: Etapa) -> List[str]:
        """O que ainda impede pedir a aprovação da entrega (mesmas regras do gate). Lista vazia = pode pedir."""
        return self._precondicoes(e, "aguardando_aprovacao")

    def _teste_passou_na_revisao(self, e: Etapa) -> bool:
        execs = [x for x in e.testes.execucoes if x.revisao == e.revisao]
        return bool(execs) and execs[-1].resultado == "passou"

    def transition(self, etapa_id: str, para: str, ator: str, motivo: str = "") -> Etapa:
        """Porta de mudança de estado. Bloquear e retomar têm comandos próprios (`bloquear` e `retomar`)."""
        with self._lock:
            e = self.load(etapa_id)
            chave = (e.estado, para)
            if para == "bloqueada" or chave == ("bloqueada", "em_construcao"):
                raise TransicaoInvalida(f"{etapa_id}: use os comandos bloquear e retomar")
            if chave not in TRANSICOES:
                raise TransicaoInvalida(f"{etapa_id}: não é possível passar de {e.estado} para {para}")
            if ator not in TRANSICOES[chave]:
                if chave in PORTOES:
                    raise PermissaoNegada(f"{etapa_id}: esta aprovação é só do dono, pela tela")
                raise PermissaoNegada(f"{etapa_id}: {ator} não pode mudar de {e.estado} para {para}")
            exige_motivo = para in ("cancelada", "reprovada") or chave == ("aprovada", "proposta")
            if exige_motivo and not motivo.strip():
                raise ProcessoErro("esta transição exige um motivo")
            erros = self._precondicoes(e, para)
            if erros:
                raise TransicaoInvalida(f"{etapa_id}: " + "; ".join(erros))
            self._aplicar(e, para, ator, motivo)
            self.save(e)
            self._log(etapa_id, f"estado_{para}", ator, motivo, e.revisao)
            return e

    def _aplicar(self, e: Etapa, para: str, ator: str, motivo: str) -> None:
        if para == "escopo_aprovado":
            e.aprovacoes.escopo = Aprovacao(por=USUARIO, em=self.clock(), comentario=motivo)
        elif para == "aprovada":
            e.aprovacoes.entrega = Aprovacao(por=USUARIO, em=self.clock(), comentario=motivo)
        elif para == "reprovada":
            e.reprovacoes.append(Reprovacao(em=self.clock(), motivo=motivo, revisao=e.revisao))
        elif para == "em_construcao" and e.estado == "reprovada":
            e.revisao += 1                                  # reprovada volta numa nova revisão
        elif para == "proposta" and e.estado == "aprovada":
            e.aprovacoes_anteriores.append({"revisao": e.revisao, "motivo": motivo,
                                            "escopo": e.aprovacoes.escopo.model_dump() if e.aprovacoes.escopo else None,
                                            "entrega": e.aprovacoes.entrega.model_dump() if e.aprovacoes.entrega else None})
            e.aprovacoes = Aprovacoes()
            e.revisao += 1
        e.estado = para

    def aprovar_escopo(self, etapa_id: str, comentario: str = "", ator: str = USUARIO) -> Etapa:
        return self.transition(etapa_id, "escopo_aprovado", ator, comentario)

    def aprovar_entrega(self, etapa_id: str, comentario: str = "", ator: str = USUARIO) -> Etapa:
        return self.transition(etapa_id, "aprovada", ator, comentario)

    def reprovar_entrega(self, etapa_id: str, motivo: str, ator: str = USUARIO) -> Etapa:
        if not motivo.strip():
            raise ProcessoErro("reprovar exige um motivo")
        return self.transition(etapa_id, "reprovada", ator, motivo.strip())

    def cancelar(self, etapa_id: str, motivo: str, ator: str = USUARIO) -> Etapa:
        if not motivo.strip():
            raise ProcessoErro("cancelar exige um motivo")
        return self.transition(etapa_id, "cancelada", ator, motivo.strip())

    def iniciar_construcao(self, etapa_id: str, ator: str = ASSISTENTE) -> Etapa:
        return self.transition(etapa_id, "em_construcao", ator)

    def enviar_para_teste(self, etapa_id: str, ator: str = ASSISTENTE) -> Etapa:
        return self.transition(etapa_id, "em_teste", ator)

    def voltar_para_construcao(self, etapa_id: str, ator: str = ASSISTENTE) -> Etapa:
        return self.transition(etapa_id, "em_construcao", ator)

    def pedir_aprovacao_entrega(self, etapa_id: str, ator: str = ASSISTENTE) -> Etapa:
        return self.transition(etapa_id, "aguardando_aprovacao", ator)

    def reabrir(self, etapa_id: str, motivo: str, ator: str = ASSISTENTE) -> List[str]:
        """Aprovada -> proposta (revisão +1). Devolve avisos sobre etapas que dependem desta."""
        if not motivo.strip():
            raise ProcessoErro("reabrir exige um motivo")
        with self._lock:
            self.transition(etapa_id, "proposta", ator, motivo.strip())
            avisos = []
            for outra in self.all():
                if etapa_id in outra.depende_de and outra.estado not in ("backlog", "proposta", "escopo_aprovado", "cancelada"):
                    avisos.append(f"{outra.id} ({outra.estado}) depende de {etapa_id}: revise a dependência")
            return avisos

    def comentar(self, etapa_id: str, texto: str, ator: str = USUARIO) -> None:
        if not texto.strip():
            raise ProcessoErro("o comentário está vazio")
        with self._lock:
            self.load(etapa_id)
            self._log(etapa_id, "comentario", ator, texto.strip(), None)

    # ------------------------------------------------------------ bloqueio
    def itens_do_bloqueio(self, e: Etapa) -> List[Dict[str, Any]]:
        """Cada item de `aguardando` com seu estado atual (resolvido ou não)."""
        itens = []
        ext = {x.id: x for x in self.externos()}
        for item in (e.bloqueio.aguardando if e.bloqueio else []):
            tipo = _tipo_item(item)
            if tipo == "externo":
                x = ext.get(item)
                itens.append({"id": item, "tipo": tipo, "titulo": x.titulo if x else item,
                              "resolvido": bool(x and x.resolvido)})
            elif tipo == "etapa":
                alvo = self.load(item) if self.path_for(item) else None
                itens.append({"id": item, "tipo": tipo, "titulo": alvo.titulo if alvo else item,
                              "resolvido": bool(alvo and alvo.estado == "aprovada")})
            else:
                t = next((x for x in e.tarefas if x.id == item), None)
                itens.append({"id": item, "tipo": tipo, "titulo": t.texto if t else item,
                              "resolvido": bool(t and t.feito)})
        return itens

    def liberada(self, e: Etapa) -> bool:
        itens = self.itens_do_bloqueio(e)
        return bool(e.bloqueio) and bool(itens) and all(i["resolvido"] for i in itens)

    def bloquear(self, etapa_id: str, motivo: str, aguardando: List[str], ator: str = ASSISTENTE) -> Etapa:
        with self._lock:
            e = self.load(etapa_id)
            if (e.estado, "bloqueada") not in TRANSICOES:
                raise TransicaoInvalida(f"{etapa_id}: só se bloqueia a partir de em_construcao ou em_teste")
            if ator not in TRANSICOES[(e.estado, "bloqueada")]:
                raise PermissaoNegada(f"{etapa_id}: {ator} não pode bloquear")
            if not motivo.strip():
                raise ProcessoErro("bloquear exige um motivo")
            itens = _lista(aguardando)
            if not itens:
                raise ProcessoErro("bloquear exige ao menos um item que libera a etapa (X01, E02 ou T3)")
            ext_ids = {x.id: x for x in self.externos()}
            for item in itens:
                tipo = _tipo_item(item)
                if tipo == "externo" and item not in ext_ids:
                    raise ProcessoErro(f"{item}: bloqueio externo inexistente")
                if tipo == "etapa" and (item == etapa_id or self.path_for(item) is None):
                    raise ProcessoErro(f"{item}: etapa inexistente ou a própria etapa")
                if tipo == "tarefa" and not any(t.id == item for t in e.tarefas):
                    raise ProcessoErro(f"{item}: tarefa inexistente nesta etapa")
                if tipo == "desconhecido":
                    raise ProcessoErro(f"{item}: item inválido (use X, E ou T seguido do número)")
            e.bloqueio = Bloqueio(motivo=motivo.strip(), aguardando=itens, desde=self.clock(), de=e.estado)
            if all(i["resolvido"] for i in self.itens_do_bloqueio(e)):
                raise ProcessoErro("todos os itens já estão resolvidos: não há o que bloquear")
            e.estado = "bloqueada"
            self.save(e)
            self._log(etapa_id, "estado_bloqueada", ator, f"{motivo.strip()} (aguardando {', '.join(itens)})", e.revisao)
            return e

    def retomar(self, etapa_id: str, ator: str = ASSISTENTE) -> Etapa:
        with self._lock:
            e = self.load(etapa_id)
            if e.estado != "bloqueada":
                raise TransicaoInvalida(f"{etapa_id} não está bloqueada")
            if not self.liberada(e):
                raise TransicaoInvalida(f"{etapa_id}: ainda há o que a libera pendente")
            e.estado = "em_construcao"
            e.bloqueio = None
            self.save(e)
            self._log(etapa_id, "estado_em_construcao", ator, "retomada após liberação", e.revisao)
            return e

    # ------------------------------------------------------------ escopo (só backlog e proposta)
    @staticmethod
    def escopo_snapshot(e: Etapa) -> Dict[str, Any]:
        return {"objetivo": e.objetivo, "resumo": e.resumo, "entra": list(e.escopo.entra),
                "nao_entra": list(e.escopo.nao_entra), "criterios_aceite": list(e.criterios_aceite),
                "riscos": list(e.riscos), "tarefas_pendentes": [t.texto for t in e.tarefas if not t.feito]}

    def editar_escopo(self, etapa_id: str, campos: Dict[str, Any], ator: str = ASSISTENTE,
                      base: Optional[Dict[str, Any]] = None, forcar: bool = False) -> Etapa:
        with self._lock:
            e = self.load(etapa_id)
            if e.estado not in ("backlog", "proposta"):
                raise TransicaoInvalida(f"{etapa_id} está {e.estado}: o escopo só se edita antes da aprovação; "
                                        "depois, reabra a etapa com um motivo")
            if base is not None and not forcar:
                atual = self.escopo_snapshot(e)
                mudou = [k for k in atual if atual[k] != base.get(k)]
                if mudou:
                    raise ConflitoEdicao(f"{etapa_id} mudou desde que a edição foi aberta", mudou)
            antes = self.escopo_snapshot(e)
            if "objetivo" in campos:
                e.objetivo = str(campos["objetivo"]).strip()
            if "resumo" in campos:
                e.resumo = str(campos["resumo"]).strip()
            if "entra" in campos:
                e.escopo.entra = _lista(campos["entra"])
            if "nao_entra" in campos:
                e.escopo.nao_entra = _lista(campos["nao_entra"])
            if "criterios_aceite" in campos:
                e.criterios_aceite = _lista(campos["criterios_aceite"])
            if "riscos" in campos:
                e.riscos = _lista(campos["riscos"])
            if "tarefas_pendentes" in campos:
                self._reconciliar_tarefas(e, _lista(campos["tarefas_pendentes"]))
            if e.estado == "proposta":
                faltas = self._faltas_proposta(e)
                if faltas:
                    raise ProcessoErro("proposta incompleta, faltando: " + "; ".join(faltas))
            self.save(e)
            depois = self.escopo_snapshot(e)
            resumo = self._resumo_mudancas(antes, depois)
            self._log(etapa_id, "escopo_editado", ator, resumo or "sem alterações", e.revisao)
            return e

    def _reconciliar_tarefas(self, e: Etapa, desejadas: List[str]) -> None:
        feitas = [t for t in e.tarefas if t.feito]
        pendentes = [t for t in e.tarefas if not t.feito]
        novas: List[Tarefa] = []
        usados = set()
        for texto in desejadas:
            casa = next((t for t in pendentes if t.texto == texto and t.id not in usados), None)
            if casa:
                usados.add(casa.id)
                novas.append(casa)
            else:
                e.ultimo_id_tarefa += 1
                novas.append(Tarefa(id=f"T{e.ultimo_id_tarefa}", texto=texto))
        removidas = {t.id for t in pendentes if t.id not in usados}
        for t in novas:
            t.depende_de = [d for d in t.depende_de if d not in removidas]
        for t in feitas:
            t.depende_de = [d for d in t.depende_de if d not in removidas]
        e.tarefas = feitas + novas

    @staticmethod
    def _resumo_mudancas(antes: Dict[str, Any], depois: Dict[str, Any]) -> str:
        partes = []
        for k in depois:
            if antes[k] != depois[k]:
                if isinstance(depois[k], list):
                    add = [x for x in depois[k] if x not in antes[k]]
                    rem = [x for x in antes[k] if x not in depois[k]]
                    partes.append(f"{k}: +{len(add)} -{len(rem)}")
                else:
                    partes.append(f"{k} alterado")
        return "; ".join(partes)

    # ------------------------------------------------------------ tarefas
    @staticmethod
    def _tarefa(e: Etapa, task_id: str) -> Tarefa:
        t = next((x for x in e.tarefas if x.id == task_id), None)
        if t is None:
            raise ProcessoErro(f"{e.id}: tarefa {task_id} não existe")
        return t

    def add_task(self, etapa_id: str, texto: str, ator: str = ASSISTENTE, depende_de: Optional[List[str]] = None) -> Tarefa:
        with self._lock:
            e = self.load(etapa_id)
            if e.estado in ("em_teste", "aguardando_aprovacao", "aprovada", "cancelada"):
                raise TransicaoInvalida(f"{etapa_id} está {e.estado}: não se criam tarefas agora")
            if not texto.strip():
                raise ProcessoErro("o texto da tarefa é obrigatório")
            t = self._adicionar_tarefa(e, texto.strip(), depende_de)
            self.save(e)
            self._log(etapa_id, "tarefa_criada", ator, f"{t.id}: {t.texto}", e.revisao)
            return t

    def complete_task(self, etapa_id: str, task_id: str, ator: str = ASSISTENTE) -> Tarefa:
        with self._lock:
            e = self.load(etapa_id)
            if e.estado not in ("em_construcao", "bloqueada"):
                raise TransicaoInvalida(f"{etapa_id} está {e.estado}: tarefas só se concluem em construção")
            t = self._tarefa(e, task_id)
            if t.feito:
                raise ProcessoErro(f"{task_id} já está feita")
            pend = self.tarefa_bloqueada_por(e, t)
            if pend:
                raise TransicaoInvalida(f"{task_id} depende de {', '.join(pend)}, ainda não feitas")
            t.feito, t.concluida_em, t.feita_por = True, self.clock(), ator
            self.save(e)
            self._log(etapa_id, "tarefa_feita", ator, f"{task_id}: {t.texto}", e.revisao)
            return t

    def registrar_verificacao(self, etapa_id: str, task_id: str, resultado: str, observacao: str,
                              ator: str = USUARIO) -> Tarefa:
        with self._lock:
            if ator != USUARIO:
                raise PermissaoNegada("só o dono registra a verificação de uma tarefa, pela tela")
            if resultado not in ("passou", "falhou"):
                raise ProcessoErro("resultado deve ser 'passou' ou 'falhou'")
            if not observacao.strip():
                raise ProcessoErro("registre o que você viu (tempos, medidas, observações)")
            e = self.load(etapa_id)
            if e.estado != "em_construcao":
                raise TransicaoInvalida(f"{etapa_id} está {e.estado}: a verificação só ocorre em construção")
            t = self._tarefa(e, task_id)
            agora_ = self.clock()
            if resultado == "passou":
                if t.feito:
                    raise ProcessoErro(f"{task_id} já está feita")
                pend = self.tarefa_bloqueada_por(e, t)
                if pend:
                    raise TransicaoInvalida(f"{task_id} depende de {', '.join(pend)}, ainda não feitas")
                t.feito, t.concluida_em, t.feita_por = True, agora_, USUARIO
            t.verificacoes.append(Verificacao(quando=agora_, resultado=resultado, observacao=observacao.strip()))
            e.testes.execucoes.append(ExecucaoTeste(quando=agora_, tipo="manual", resultado=resultado,
                                                    descricao=f"verificação manual de {task_id}: {t.texto}",
                                                    observacao=observacao.strip(), revisao=e.revisao, total=1,
                                                    passaram=1 if resultado == "passou" else 0,
                                                    falharam=0 if resultado == "passou" else 1))
            self.save(e)
            self._log(etapa_id, f"verificacao_{resultado}", USUARIO, f"{task_id}: {observacao.strip()}", e.revisao)
            return t

    def reabrir_tarefa(self, etapa_id: str, task_id: str, motivo: str, ator: str = USUARIO) -> Tarefa:
        with self._lock:
            if ator != USUARIO:
                raise PermissaoNegada("só o dono reabre uma tarefa")
            if not motivo.strip():
                raise ProcessoErro("reabrir uma tarefa exige um motivo")
            e = self.load(etapa_id)
            if e.estado not in ("em_construcao", "bloqueada"):
                raise TransicaoInvalida(f"{etapa_id} está {e.estado}")
            t = self._tarefa(e, task_id)
            if not t.feito:
                raise ProcessoErro(f"{task_id} não está feita")
            dependentes = [x.id for x in e.tarefas if x.feito and task_id in x.depende_de]
            if dependentes:
                raise TransicaoInvalida(f"{task_id} é pré-requisito de {', '.join(dependentes)}: reabra essas antes")
            t.feito, t.concluida_em, t.feita_por = False, None, ""
            t.verificacoes.append(Verificacao(quando=self.clock(), resultado="reaberta", observacao=motivo.strip()))
            self.save(e)
            self._log(etapa_id, "tarefa_reaberta", ator, f"{task_id}: {motivo.strip()}", e.revisao)
            return t

    # ------------------------------------------------------------ testes, documentação, decisões, invariantes, commits
    def corrigir_texto_tarefa(self, etapa_id: str, task_id: str, texto: str, motivo: str,
                              ator: str = ASSISTENTE) -> Tarefa:
        """Corrige o texto de uma tarefa (ex.: dado que virou dicionário no YAML). Exige motivo e fica no histórico
        com o texto antigo e o novo. Não muda feito, verificações nem dependências. Não vale em aprovada/cancelada."""
        if not motivo.strip():
            raise ProcessoErro("corrigir o texto exige um motivo")
        if not texto.strip():
            raise ProcessoErro("o texto da tarefa não pode ficar vazio")
        with self._lock:
            e = self.load(etapa_id)
            if e.estado in ("aprovada", "cancelada"):
                raise TransicaoInvalida(f"{etapa_id} está {e.estado}: o texto de tarefa não se corrige mais")
            t = self._tarefa(e, task_id)
            antes = t.texto
            t.texto = texto.strip()
            self.save(e)
            self._log(etapa_id, "tarefa_texto_corrigido", ator,
                      f"{task_id}: '{antes}' -> '{t.texto}' ({motivo.strip()})", e.revisao)
            return t

    def definir_testes(self, etapa_id: str, arquivos: List[str], ator: str = ASSISTENTE) -> Etapa:
        with self._lock:
            e = self.load(etapa_id)
            for arq in arquivos:
                if not (self.root / arq).exists():
                    raise ProcessoErro(f"arquivo de teste não existe: {arq}")
            e.testes.arquivos = list(arquivos)
            self.save(e)
            self._log(etapa_id, "testes_definidos", ator, ", ".join(arquivos), e.revisao)
            return e

    def registrar_execucao(self, etapa_id: str, run: ExecucaoTeste, ator: str = SISTEMA) -> ExecucaoTeste:
        with self._lock:
            e = self.load(etapa_id)
            run.revisao = e.revisao
            e.testes.execucoes.append(run)
            self.save(e)
            self._log(etapa_id, "testes_rodados", ator, f"{run.resultado}: {run.passaram} ok, {run.falharam} falhas", e.revisao)
            return run

    def registrar_teste_manual(self, etapa_id: str, descricao: str, resultado: str, ator: str = ASSISTENTE,
                               observacao: str = "") -> ExecucaoTeste:
        if resultado not in ("passou", "falhou"):
            raise ProcessoErro("resultado deve ser 'passou' ou 'falhou'")
        if not descricao.strip():
            raise ProcessoErro("descreva o que foi verificado")
        run = ExecucaoTeste(quando=self.clock(), tipo="manual", descricao=descricao.strip(), resultado=resultado,
                            observacao=observacao.strip(), total=1, passaram=int(resultado == "passou"),
                            falharam=int(resultado == "falhou"))
        return self.registrar_execucao(etapa_id, run, ator)

    def set_doc(self, etapa_id: str, texto: Optional[str] = None, arquivos: Optional[List[str]] = None,
                readme: Optional[List[str]] = None, ator: str = ASSISTENTE) -> Etapa:
        with self._lock:
            e = self.load(etapa_id)
            if texto is not None:
                e.documentacao.texto = texto
            if arquivos is not None:
                e.documentacao.arquivos = list(arquivos)
            if readme is not None:
                e.documentacao.readme = list(readme)
            self.save(e)
            self._log(etapa_id, "documentacao_escrita", ator, "", e.revisao)
            return e

    def add_commit(self, etapa_id: str, commit: Commit, ator: str = ASSISTENTE) -> Etapa:
        with self._lock:
            if not HASH_RE.match(commit.hash):
                raise ProcessoErro(f"hash de commit inválido: {commit.hash}")
            e = self.load(etapa_id)
            commit.data = commit.data or self.clock()
            e.commits.append(commit)
            self.save(e)
            self._log(etapa_id, "commit_registrado", ator, f"{commit.hash} {commit.mensagem}", e.revisao)
            return e

    def add_decision(self, etapa_id: str, texto: str, motivo: str = "", quem: str = ASSISTENTE) -> Decisao:
        with self._lock:
            if not texto.strip():
                raise ProcessoErro("o texto da decisão é obrigatório")
            e = self.load(etapa_id)
            d = Decisao(id=f"D{len(e.decisoes) + 1:02d}", texto=texto.strip(), motivo=motivo.strip(),
                        data=self.clock(), quem=quem)
            e.decisoes.append(d)
            self.save(e)
            self._log(etapa_id, "decisao", quem, texto.strip(), e.revisao)
            return d

    def add_invariante(self, etapa_id: str, texto: str, teste: str = "", ator: str = ASSISTENTE) -> Invariante:
        with self._lock:
            if not texto.strip():
                raise ProcessoErro("o texto do invariante é obrigatório")
            if teste:
                motivo = invariante_sem_teste(teste, self.root)
                if motivo:
                    raise ProcessoErro(motivo)
            e = self.load(etapa_id)
            inv = Invariante(texto=texto.strip(), teste=teste.strip())
            e.invariantes.append(inv)
            self.save(e)
            self._log(etapa_id, "invariante", ator, texto.strip(), e.revisao)
            return inv

    # ------------------------------------------------------------ resumo e validação
    def progress(self, e: Etapa) -> Dict[str, Any]:
        feitas = sum(1 for t in e.tarefas if t.feito)
        return {"tarefas_feitas": feitas, "tarefas_total": len(e.tarefas),
                "teste_passou": self._teste_passou_na_revisao(e),
                "documentacao": bool(e.documentacao.texto.strip()),
                "aprovada": e.estado == "aprovada"}

    def overview(self) -> Dict[str, Any]:
        etapas = self.all()
        aguardando, prontas, bloqueadas_dep, para_retomar, bloqueadas = [], [], [], [], []
        for e in etapas:
            if e.estado in ("proposta", "aguardando_aprovacao"):
                aguardando.append(e.id)
            if e.estado == "escopo_aprovado":
                (prontas if not self.pendencias_dependencia(e) else bloqueadas_dep).append(e.id)
            if e.estado == "bloqueada":
                bloqueadas.append(e.id)
                if self.liberada(e):
                    para_retomar.append(e.id)
        tf = sum(len(e.tarefas) for e in etapas)
        tfeitas = sum(sum(1 for t in e.tarefas if t.feito) for e in etapas)
        return {"etapas": len(etapas), "aprovadas": sum(e.estado == "aprovada" for e in etapas),
                "tarefas_total": tf, "tarefas_feitas": tfeitas,
                "com_teste_passando": sum(self._teste_passou_na_revisao(e) for e in etapas),
                "aguardando_voce": aguardando, "prontas": prontas, "bloqueadas_dependencia": bloqueadas_dep,
                "para_retomar": para_retomar, "bloqueadas": bloqueadas}

    def validate(self) -> List[str]:
        """Confere as regras do processo em TODAS as etapas, nos externos e no histórico. Lista vazia = tudo certo."""
        problemas: List[str] = []
        vistos: Dict[str, Path] = {}
        if self.etapas_dir.exists():
            for path in sorted(self.etapas_dir.glob("*.yaml")):
                try:
                    e = Etapa(**(yaml.safe_load(path.read_text(encoding="utf-8")) or {}))
                except Exception as exc:
                    problemas.append(f"{path.name}: arquivo inválido ({str(exc).splitlines()[0][:120]})")
                    continue
                m = ETAPA_RE.match(path.name)
                if not m or m.group(1) != e.id:
                    problemas.append(f"{path.name}: o nome do arquivo não bate com o id {e.id}")
                if e.id in vistos:
                    problemas.append(f"{e.id}: id duplicado ({vistos[e.id].name} e {path.name})")
                vistos[e.id] = path
                problemas += [f"{e.id}: {p}" for p in self._invariantes_da_etapa(e)]
        try:
            ext_ids = {x.id for x in self.externos()}
        except Exception as exc:
            problemas.append(f"externos.yaml: arquivo inválido ({str(exc).splitlines()[0][:120]})")
            ext_ids = set()
        todas = {}
        for eid in vistos:
            try:
                todas[eid] = self.load(eid)
            except Exception:
                pass
        for e in todas.values():
            for d in e.depende_de:
                if d not in vistos:
                    problemas.append(f"{e.id}: depende da etapa {d}, que não existe")
                if d == e.id:
                    problemas.append(f"{e.id}: depende de si mesma")
            for x in e.externos:
                if x not in ext_ids:
                    problemas.append(f"{e.id}: depende do bloqueio externo {x}, que não existe")
            for t in e.tarefas:
                if t.texto.lstrip().startswith(("{", "[")):
                    problemas.append(f"{e.id}: a tarefa {t.id} tem texto que parece dado mal formatado ({t.texto[:60]})")
                for d in t.depende_de:
                    if d not in {x.id for x in e.tarefas} or d == t.id:
                        problemas.append(f"{e.id}: a tarefa {t.id} depende de {d}, que não existe nesta etapa")
            ciclo_t = achar_ciclo({t.id: list(t.depende_de) for t in e.tarefas})
            if ciclo_t:
                problemas.append(f"{e.id}: dependência circular entre tarefas ({' → '.join(ciclo_t)})")
        ciclo = achar_ciclo({e.id: [d for d in e.depende_de if d in vistos] for e in todas.values()})
        if ciclo:
            problemas.append("dependência circular entre etapas: " + " → ".join(ciclo))
        for ev in self.history():
            if ev.etapa not in vistos and ev.etapa not in ext_ids:
                problemas.append(f"histórico: evento '{ev.evento}' de um item inexistente ({ev.etapa})")
        return problemas

    def _invariantes_da_etapa(self, e: Etapa) -> List[str]:
        p: List[str] = []
        ids_t = [t.id for t in e.tarefas]
        if len(ids_t) != len(set(ids_t)):
            p.append("ids de tarefa repetidos")
        if e.estado in COM_ESCOPO_APROVADO and e.aprovacoes.escopo is None:
            p.append(f"estado {e.estado} sem o escopo aprovado")
        if e.estado == "aprovada" and e.aprovacoes.entrega is None:
            p.append("aprovada sem a aprovação da entrega")
        if e.estado == "bloqueada":
            if e.bloqueio is None or not e.bloqueio.motivo.strip():
                p.append("bloqueada sem o motivo do bloqueio")
            if e.bloqueio is None or not e.bloqueio.aguardando:
                p.append("bloqueada sem dizer o que a libera")
        elif e.bloqueio is not None:
            p.append(f"tem dados de bloqueio mas o estado é {e.estado}")
        if e.estado in ("em_teste", "aguardando_aprovacao", "aprovada") and any(not t.feito for t in e.tarefas):
            p.append(f"estado {e.estado} com tarefas pendentes")
        if e.estado in ("aguardando_aprovacao", "aprovada") and not e.retroativa:
            if not self._teste_passou_na_revisao(e):
                p.append(f"estado {e.estado} sem teste aprovado na revisão {e.revisao}")
            if not e.documentacao.texto.strip():
                p.append(f"estado {e.estado} sem documentação")
        for inv in e.invariantes:
            if inv.teste:
                motivo = invariante_sem_teste(inv.teste, self.root)
                if motivo:
                    p.append(f"invariante «{inv.texto[:60]}»: {motivo}")
        for a in (e.aprovacoes.escopo, e.aprovacoes.entrega):
            if a is not None and a.por != USUARIO:
                p.append(f"aprovação registrada por '{a.por}': só o dono aprova")
        return p


def invariante_sem_teste(ref: str, root: Path) -> str:
    """Um invariante aponta para `arquivo.py::nome_da_funcao`. Devolve o motivo se a referência não existe."""
    if "::" not in ref:
        return f"referência de teste inválida ({ref}): use arquivo.py::nome_do_teste"
    arq, nome = ref.split("::", 1)
    caminho = root / arq
    if not caminho.exists():
        return f"teste {ref}: arquivo não existe"
    if not re.search(rf"^\s*(async\s+)?def\s+{re.escape(nome)}\b", caminho.read_text(encoding="utf-8"), re.MULTILINE):
        return f"teste {ref}: função não encontrada"
    return ""


def bootstrap_aprovar_escopo_e01(store: Store, comentario: str) -> Etapa:
    """Função restrita de bootstrap: registra a aprovação do ESCOPO da E01 (o próprio painel), dada no chat.

    Existe porque o painel ainda não existe para o dono aprovar pela tela. Só vale para a E01, em proposta, sem
    aprovação anterior, e é usada uma vez. Não aparece na CLI do assistente.
    """
    with store._lock:
        e = store.load("E01")
        if e.estado != "proposta" or e.aprovacoes.escopo is not None:
            raise TransicaoInvalida("bootstrap: a E01 precisa estar em proposta, sem aprovação de escopo anterior")
        e.aprovacoes.escopo = Aprovacao(por=USUARIO, em=store.clock(), comentario=comentario)
        e.estado = "escopo_aprovado"
        store.save(e)
        store._log("E01", "escopo_aprovado_bootstrap", USUARIO, comentario, e.revisao)
        return e
