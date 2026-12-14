"""Expiração da sessão por inatividade (E10).

Cada sessão (o jti do token) tem um registro da última atividade. Uma requisição autenticada depois do prazo de
inatividade encontra a sessão expirada: o token é revogado e a resposta é 401. Antes do prazo, a requisição renova a
atividade; para não escrever no banco a cada chamada, a renovação acontece no máximo uma vez por minuto.

O prazo vem de SESSAO_INATIVIDADE_MINUTOS (padrão 30). O limite absoluto do token (8 horas) continua valendo.
A resposta autenticada leva o cabeçalho X-Sessao-Restante (segundos até expirar), usado pela tela para avisar antes.
"""
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv(Path(__file__).parent / ".env")

_client = AsyncIOMotorClient(os.environ["MONGO_URL"])
db = _client[os.environ["DB_NAME"]]

PADRAO_MINUTOS = 30
INTERVALO_RENOVACAO = timedelta(minutes=1)


def _minutos_configurados() -> int:
    try:
        minutos = int(os.environ.get("SESSAO_INATIVIDADE_MINUTOS", PADRAO_MINUTOS))
    except ValueError:
        return PADRAO_MINUTOS
    return minutos if minutos > 0 else PADRAO_MINUTOS


INATIVIDADE = timedelta(minutes=_minutos_configurados())


def _agora() -> datetime:
    return datetime.now(timezone.utc)


def _utc(momento: datetime) -> datetime:
    # O MongoDB devolve datas sem fuso; elas foram gravadas em UTC.
    return momento if momento.tzinfo else momento.replace(tzinfo=timezone.utc)


async def criar_indices() -> None:
    await db.sessoes_atividade.create_index("jti", unique=True)
    # O registro some sozinho quando o token expira (limite absoluto).
    await db.sessoes_atividade.create_index("expira_em", expireAfterSeconds=0)


async def iniciar(jti: str, email: str, expira_em: datetime) -> None:
    """Registra a sessão recém-aberta como ativa agora."""
    await db.sessoes_atividade.update_one(
        {"jti": jti},
        {"$set": {"jti": jti, "email": email, "ultima_atividade": _agora(), "expira_em": expira_em}},
        upsert=True,
    )


async def encerrar(jti: str) -> None:
    await db.sessoes_atividade.delete_one({"jti": jti})


async def conferir_e_renovar(jti: str, email: str, expira_em: datetime) -> Optional[int]:
    """Segundos que faltam para a sessão expirar por inatividade, já contando esta requisição como atividade.
    None quando a sessão passou do prazo (quem chama revoga o token e responde 401)."""
    agora = _agora()
    doc = await db.sessoes_atividade.find_one({"jti": jti}, {"_id": 0, "ultima_atividade": 1})
    if doc is None:
        # Sessão aberta antes desta regra existir (ou por script com Bearer): começa a contar agora.
        await iniciar(jti, email, expira_em)
        return int(INATIVIDADE.total_seconds())

    ultima = _utc(doc["ultima_atividade"])
    if agora - ultima > INATIVIDADE:
        return None
    if agora - ultima >= INTERVALO_RENOVACAO:
        await db.sessoes_atividade.update_one({"jti": jti}, {"$set": {"ultima_atividade": agora}})
        ultima = agora
    return max(0, int((ultima + INATIVIDADE - agora).total_seconds()))
