"""Trilha de auditoria: quem fez o quê, quando e de onde (login, falhas, ações do admin, laudos).

Grava na coleção audit_log do MongoDB e no log do servidor. Nunca registra senha, código 2FA nem token.
Os registros são apagados sozinhos depois de AUDITORIA_RETENCAO_DIAS (índice TTL criado no startup).
"""
import logging
import os
import threading
import time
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


# ---------------------------------------------------------------- acessos negados

# 401 esperados no uso normal (tela de login checando a sessão, senha ou código errado já auditados à parte).
ROTAS_401_ESPERADAS = {"/api/auth/login", "/api/auth/verify-2fa", "/api/auth/me", "/api/auth/logout", "/api/auth/config"}
JANELA_401_SEGUNDOS = 15 * 60
_janelas_401: dict = {}  # ip -> [início da janela, tentativas não registradas nela]
_trava_401 = threading.Lock()

ACESSO_NEGADO = "acesso_negado"
ACESSO_NAO_AUTENTICADO = "acesso_nao_autenticado"


def _contar_401(ip: str) -> Optional[int]:
    """None se este 401 entra na janela já registrada do IP; senão, quantos ficaram sem registro na janela anterior."""
    agora = time.monotonic()
    with _trava_401:
        if len(_janelas_401) > 10_000:  # IPs sem tentativa recente saem da memória
            for chave in [k for k, (inicio, _) in _janelas_401.items() if agora - inicio >= JANELA_401_SEGUNDOS]:
                del _janelas_401[chave]
        janela = _janelas_401.get(ip)
        if janela and agora - janela[0] < JANELA_401_SEGUNDOS:
            janela[1] += 1
            return None
        _janelas_401[ip] = [agora, 0]
        return janela[1] if janela else 0


async def registrar_acesso_negado(request: Request, status_code: int) -> None:
    """Chamado para toda resposta da API: grava 403 (com quem tentou) e 401 em rota protegida (um por IP a cada 15 min)."""
    caminho = request.url.path
    if not caminho.startswith("/api/"):
        return
    alvo = f"{request.method} {caminho}"
    if status_code == 403:
        if caminho == "/api/auth/register":
            return  # cadastro público desligado: recusa esperada, já explicada ao usuário
        await registrar(ACESSO_NEGADO, request, ator=getattr(request.state, "usuario", None), alvo=alvo, sucesso=False)
    elif status_code == 401 and caminho not in ROTAS_401_ESPERADAS:
        anteriores = _contar_401(_ip(request) or "desconhecido")
        if anteriores is not None:
            await registrar(ACESSO_NAO_AUTENTICADO, request, alvo=alvo, sucesso=False, detalhes={
                "janela_minutos": JANELA_401_SEGUNDOS // 60, "tentativas_nao_registradas_na_janela_anterior": anteriores})


async def criar_indices() -> None:
    await db.audit_log.create_index("quando", expireAfterSeconds=AUDITORIA_RETENCAO_DIAS * 24 * 3600)
    await db.audit_log.create_index([("ator", 1), ("quando", -1)])
    await db.audit_log.create_index([("evento", 1), ("quando", -1)])
