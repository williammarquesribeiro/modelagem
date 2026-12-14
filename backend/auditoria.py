"""Trilha de auditoria: quem fez o quê, quando e de onde (login, falhas, ações do admin, laudos).

Grava na coleção audit_log do MongoDB e no log do servidor. Nunca registra senha, código 2FA nem token.
Os registros são apagados sozinhos depois de AUDITORIA_RETENCAO_DIAS (índice TTL criado no startup).
"""
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import Request
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv(Path(__file__).parent / ".env")

logger = logging.getLogger("auditoria")

_client = AsyncIOMotorClient(os.environ["MONGO_URL"])
db = _client[os.environ["DB_NAME"]]

AUDITORIA_RETENCAO_DIAS = int(os.environ.get("AUDITORIA_RETENCAO_DIAS", "365"))


def _ip(request: Optional[Request]) -> Optional[str]:
    if request is None or request.client is None:
        return None
    return request.client.host


async def registrar(
    evento: str,
    request: Optional[Request] = None,
    ator: Optional[str] = None,
    alvo: Optional[str] = None,
    sucesso: bool = True,
    detalhes: Optional[dict] = None,
) -> None:
    """Registra um evento. Uma falha ao gravar a auditoria nunca derruba a requisição do usuário."""
    registro = {
        "quando": datetime.now(timezone.utc),
        "evento": evento,
        "sucesso": sucesso,
        "ator": ator,
        "alvo": alvo,
        "ip": _ip(request),
        "user_agent": (request.headers.get("user-agent", "")[:200] if request is not None else None),
        "detalhes": detalhes or {},
    }
    logger.info("auditoria evento=%s sucesso=%s ator=%s alvo=%s ip=%s", evento, sucesso, ator, alvo, registro["ip"])
    try:
        await db.audit_log.insert_one(registro)
    except Exception:
        logger.exception("Falha ao gravar auditoria do evento %s", evento)


async def criar_indices() -> None:
    await db.audit_log.create_index("quando", expireAfterSeconds=AUDITORIA_RETENCAO_DIAS * 24 * 3600)
    await db.audit_log.create_index([("ator", 1), ("quando", -1)])
    await db.audit_log.create_index([("evento", 1), ("quando", -1)])
