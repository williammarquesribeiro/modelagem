"""Medição de tokens e custo da IA (E06): registro de cada chamada, teto de gasto mensal e relatório do admin.

O custo é uma estimativa a partir dos preços informados no backend/.env (contrato do Bedrock), não a fatura da AWS.
Cada registro guarda o preço usado no cálculo: mudar o preço no .env vale para as próximas chamadas e não reescreve
o que já foi registrado.

Variáveis (dólar por milhão de tokens):
    IA_PRECO_ENTRADA_USD_MTOK          obrigatória para calcular custo
    IA_PRECO_SAIDA_USD_MTOK            obrigatória para calcular custo
    IA_PRECO_CACHE_LEITURA_USD_MTOK    padrão: 10% do preço de entrada
    IA_PRECO_CACHE_ESCRITA_USD_MTOK    padrão: 125% do preço de entrada
    IA_COTACAO_BRL                     opcional; mostra os valores também em reais
    IA_TETO_MENSAL_USD                 opcional; atingido, a IA fica desligada até o mês virar
"""
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv
from fastapi import APIRouter, Depends, Query
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv(Path(__file__).parent / ".env")

from admin_routes import get_current_admin  # noqa: E402
from auditoria import registrar  # noqa: E402

logger = logging.getLogger("custo_ia")

_client = AsyncIOMotorClient(os.environ["MONGO_URL"])
db = _client[os.environ["DB_NAME"]]

PERCENTUAL_AVISO = 0.8
CAMPOS_TOKENS = ("entrada", "saida", "cache_leitura", "cache_escrita")


def _numero(nome: str) -> Optional[float]:
    valor = os.environ.get(nome, "").strip().replace(",", ".")
    if not valor:
        return None
    try:
        n = float(valor)
    except ValueError:
        logger.warning("%s inválido no .env: %r", nome, valor)
        return None
    return n if n >= 0 else None


def precos() -> Optional[Dict[str, float]]:
    """Preços em dólar por milhão de tokens, ou None se entrada e saída não estiverem configuradas."""
    entrada, saida = _numero("IA_PRECO_ENTRADA_USD_MTOK"), _numero("IA_PRECO_SAIDA_USD_MTOK")
    if entrada is None or saida is None:
        return None
    leitura = _numero("IA_PRECO_CACHE_LEITURA_USD_MTOK")
    escrita = _numero("IA_PRECO_CACHE_ESCRITA_USD_MTOK")
    return {
        "entrada": entrada,
        "saida": saida,
        "cache_leitura": leitura if leitura is not None else round(entrada * 0.10, 6),
        "cache_escrita": escrita if escrita is not None else round(entrada * 1.25, 6),
    }


def cotacao_brl() -> Optional[float]:
    return _numero("IA_COTACAO_BRL")


def teto_usd() -> Optional[float]:
    teto = _numero("IA_TETO_MENSAL_USD")
    return teto if teto else None


def custo_usd(uso: Dict[str, Any], tabela: Optional[Dict[str, float]]) -> Optional[float]:
    if tabela is None:
        return None
    return round(sum(int(uso.get(c, 0) or 0) * tabela[c] for c in CAMPOS_TOKENS) / 1_000_000, 6)


def mes_atual() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


async def gasto_do_mes(mes: Optional[str] = None) -> float:
    total = 0.0
    async for r in db.uso_ia.find({"mes": mes or mes_atual(), "custo_usd": {"$ne": None}}, {"_id": 0, "custo_usd": 1}):
        total += r["custo_usd"]
    return round(total, 6)


async def ia_liberada() -> Tuple[bool, str]:
    """(liberada, motivo). Com teto configurado e atingido no mês, a IA fica desligada até o mês virar."""
    teto = teto_usd()
    if teto is None:
        return True, ""
    if precos() is None:
        logger.warning("IA_TETO_MENSAL_USD definido sem os preços: o teto não pode ser controlado")
        return True, ""
    if await gasto_do_mes() >= teto:
        return False, ("O teto de gasto com IA deste mês foi atingido: a IA fica desligada até o mês virar "
                       "e só as regras locais leram o texto.")
    return True, ""


async def _alertas_do_teto(usuario: str) -> None:
    """Registra uma vez por mês os avisos de 80% e de 100% do teto (trilha de auditoria e painel do admin)."""
    teto = teto_usd()
    if teto is None or precos() is None:
        return
    mes, gasto = mes_atual(), await gasto_do_mes()
    for tipo, limite, evento in (("80", teto * PERCENTUAL_AVISO, "ia_teto_80"), ("100", teto, "ia_teto_atingido")):
        if gasto >= limite and not await db.ia_alertas.find_one({"mes": mes, "tipo": tipo}):
            try:
                await db.ia_alertas.insert_one({"mes": mes, "tipo": tipo, "gasto_usd": gasto, "teto_usd": teto,
                                                "quando": datetime.now(timezone.utc).isoformat()})
            except Exception:
                continue  # outra requisição gravou o mesmo alerta ao mesmo tempo (índice único)
            await registrar(evento, None, ator=usuario, alvo=mes,
                            detalhes={"gasto_usd": gasto, "teto_usd": teto})


async def registrar_chamadas(chamadas: List[Dict[str, Any]], *, operacao: str, operacao_id: str,
                             usuario: str, owner_id: str) -> Dict[str, Any]:
    """Grava cada chamada à IA (inclusive as que falharam depois de cobradas) e devolve o resumo da operação."""
    tabela = precos()
    agora = datetime.now(timezone.utc)
    docs = []
    for c in chamadas:
        uso = c.get("uso") or {}
        docs.append({
            "id": str(uuid.uuid4()), "quando": agora.isoformat(), "mes": agora.strftime("%Y-%m"),
            "operacao": operacao, "operacao_id": operacao_id, "projeto_id": None,
            "usuario": usuario, "owner_id": owner_id, "tarefa": c.get("tarefa", ""),
            "provedor": c.get("provedor", ""), "modelo": c.get("modelo", ""), "esforco": c.get("esforco", ""),
            **{k: int(uso.get(k, 0) or 0) for k in CAMPOS_TOKENS},
            "duracao_ms": int(uso.get("duracao_ms", 0) or 0),
            "sucesso": bool(c.get("sucesso")), "erro": c.get("erro", ""),
            "precos_usd_mtok": tabela, "custo_usd": custo_usd(uso, tabela),
        })
    if docs:
        await db.uso_ia.insert_many([dict(d) for d in docs])
        await _alertas_do_teto(usuario)
    resumo = {k: sum(d[k] for d in docs) for k in CAMPOS_TOKENS}
    custos = [d["custo_usd"] for d in docs]
    resumo["chamadas"] = len(docs)
    resumo["custo_usd"] = round(sum(custos), 6) if docs and all(c is not None for c in custos) else None
    return resumo


async def ligar_ao_projeto(operacao_id: str, projeto_id: str) -> None:
    await db.uso_ia.update_many({"operacao_id": operacao_id}, {"$set": {"projeto_id": projeto_id}})


async def criar_indices() -> None:
    await db.uso_ia.create_index("mes")
    await db.uso_ia.create_index("operacao_id")
    await db.ia_alertas.create_index([("mes", 1), ("tipo", 1)], unique=True)


# ---------------------------------------------------------------- relatório do admin

custo_router = APIRouter(prefix="/admin", tags=["admin"])


def _estatistica(valores: List[float]) -> Dict[str, Optional[float]]:
    if not valores:
        return {"media": None, "minimo": None, "maximo": None}
    return {"media": round(sum(valores) / len(valores), 6), "minimo": round(min(valores), 6),
            "maximo": round(max(valores), 6)}


def _somar(grupo: Dict[str, Any], r: Dict[str, Any]) -> None:
    grupo["chamadas"] += 1
    for k in CAMPOS_TOKENS:
        grupo[k] += r[k]
    if r["custo_usd"] is None:
        grupo["sem_preco"] += 1
    else:
        grupo["custo_usd"] = round(grupo["custo_usd"] + r["custo_usd"], 6)


def _grupo(**chave) -> Dict[str, Any]:
    return {**chave, "chamadas": 0, **{k: 0 for k in CAMPOS_TOKENS}, "custo_usd": 0.0, "sem_preco": 0}


@custo_router.get("/custo-ia")
async def relatorio_custo(mes: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}$"),
                          admin_email: str = Depends(get_current_admin)):
    """Custo da IA no mês: por operação, modelo, projeto e usuário, com o teto e os preços atuais."""
    mes = mes or mes_atual()
    registros = await db.uso_ia.find({"mes": mes}, {"_id": 0}).to_list(50_000)

    totais = _grupo()
    por_modelo: Dict[str, Dict[str, Any]] = {}
    por_projeto: Dict[str, Dict[str, Any]] = {}
    por_usuario: Dict[str, Dict[str, Any]] = {}
    operacoes: Dict[str, Dict[str, Any]] = {}
    for r in registros:
        _somar(totais, r)
        _somar(por_modelo.setdefault(r["modelo"] or "?", _grupo(modelo=r["modelo"] or "?")), r)
        _somar(por_usuario.setdefault(r["usuario"], _grupo(usuario=r["usuario"])), r)
        if r.get("projeto_id"):
            _somar(por_projeto.setdefault(r["projeto_id"], _grupo(projeto_id=r["projeto_id"])), r)
        op = operacoes.setdefault(r["operacao_id"], {"operacao": r["operacao"], "modelos": set(), "custo": 0.0,
                                                     "sem_preco": False, "entrada": 0, "saida": 0})
        op["modelos"].add(r["modelo"])
        op["entrada"] += r["entrada"] + r["cache_leitura"] + r["cache_escrita"]
        op["saida"] += r["saida"]
        if r["custo_usd"] is None:
            op["sem_preco"] = True
        else:
            op["custo"] += r["custo_usd"]

    # Uma linha por tipo de operação e modelo: "custo por análise" é a soma das chamadas de uma mesma detecção.
    por_operacao: Dict[Tuple[str, str], Dict[str, List[float]]] = {}
    for op in operacoes.values():
        chave = (op["operacao"], ", ".join(sorted(op["modelos"])))
        g = por_operacao.setdefault(chave, {"custos": [], "entrada": [], "saida": []})
        if not op["sem_preco"]:
            g["custos"].append(op["custo"])
        g["entrada"].append(op["entrada"])
        g["saida"].append(op["saida"])

    nomes = {}
    if por_projeto:
        async for p in db.projects.find({"id": {"$in": list(por_projeto)}}, {"_id": 0, "id": 1, "name": 1}):
            nomes[p["id"]] = p["name"]
    for pid, g in por_projeto.items():
        g["nome"] = nomes.get(pid, "(projeto excluído)")

    teto = teto_usd()
    gasto = totais["custo_usd"]
    meses = sorted(await db.uso_ia.distinct("mes"), reverse=True)
    return {
        "mes": mes,
        "meses": meses or [mes],
        "precos_usd_mtok": precos(),
        "cotacao_brl": cotacao_brl(),
        "teto_usd": teto,
        "gasto_usd": gasto,
        "percentual_teto": round(gasto / teto * 100, 1) if teto else None,
        "ia_bloqueada_por_teto": bool(teto and precos() and mes == mes_atual() and gasto >= teto),
        "aviso_80": bool(teto and precos() and gasto >= teto * PERCENTUAL_AVISO),
        "totais": totais,
        "por_operacao": [
            {"operacao": op, "modelos": modelos, "quantidade": len(g["entrada"]), **_estatistica(g["custos"]),
             "media_entrada": round(sum(g["entrada"]) / len(g["entrada"])),
             "media_saida": round(sum(g["saida"]) / len(g["saida"]))}
            for (op, modelos), g in sorted(por_operacao.items())
        ],
        "por_modelo": sorted(por_modelo.values(), key=lambda g: -g["custo_usd"]),
        "por_projeto": sorted(por_projeto.values(), key=lambda g: -g["custo_usd"])[:20],
        "por_usuario": sorted(por_usuario.values(), key=lambda g: -g["custo_usd"])[:20],
    }
