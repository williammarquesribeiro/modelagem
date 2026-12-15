"""Acesso por convite (E13).

O admin convida pelo email, com nome e perfil já decididos. O convidado recebe um link por email, escolhe a própria
senha e entra; o perfil é o do convite. O admin nunca define nem vê a senha de ninguém.

Como no link de redefinição (E08), o token é aleatório e só o hash SHA-256 fica no banco. O convite vale uma única vez
e vence em CONVITE_VALIDADE_HORAS (padrão 48). Reenviar troca o token (o link anterior deixa de valer) e renova o prazo.
No primeiro acesso o convidado é obrigado a ativar o 2FA (auth_routes.precisa_ativar_2fa).
"""
import hashlib
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ReturnDocument

load_dotenv(Path(__file__).parent / ".env")

_client = AsyncIOMotorClient(os.environ["MONGO_URL"])
db = _client[os.environ["DB_NAME"]]

PENDENTE, ACEITO, CANCELADO, EXPIRADO = "pendente", "aceito", "cancelado", "expirado"
CAMPOS_PUBLICOS = {"_id": 0, "hash": 0}


def validade() -> timedelta:
    return timedelta(hours=float(os.environ.get("CONVITE_VALIDADE_HORAS", "48")))


def _agora() -> datetime:
    return datetime.now(timezone.utc)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _link(token: str) -> str:
    base = os.environ.get("APP_URL_PUBLICA", "http://localhost:3000").rstrip("/")
    # Token no fragmento (#): o navegador não o envia ao servidor nem o grava em log de acesso.
    return f"{base}/aceitar-convite#token={token}"


def _aware(valor: datetime) -> datetime:
    # O Mongo devolve datas sem fuso (são gravadas em UTC).
    return valor if valor.tzinfo else valor.replace(tzinfo=timezone.utc)


def situacao(convite: Dict[str, Any]) -> str:
    if convite["status"] == PENDENTE and _aware(convite["expira_em"]) <= _agora():
        return EXPIRADO
    return convite["status"]


def publico(convite: Dict[str, Any]) -> Dict[str, Any]:
    doc = {k: v for k, v in convite.items() if k not in ("_id", "hash")}
    doc["status"] = situacao(convite)
    for campo in ("criado_em", "expira_em", "reenviado_em", "aceito_em", "cancelado_em"):
        if isinstance(doc.get(campo), datetime):
            doc[campo] = _aware(doc[campo]).isoformat()
    return doc


async def pendente_do_email(email: str) -> Optional[Dict[str, Any]]:
    doc = await db.convites.find_one({"email": email, "status": PENDENTE}, {"_id": 0})
    return doc if doc and situacao(doc) == PENDENTE else None


async def criar(email: str, nome: str, perfil: str, criado_por: str) -> tuple:
    """Cria o convite e devolve (convite, link). Um convite pendente anterior do mesmo email é cancelado."""
    token = secrets.token_urlsafe(32)
    agora = _agora()
    await db.convites.update_many({"email": email, "status": PENDENTE},
                                  {"$set": {"status": CANCELADO, "cancelado_em": agora, "cancelado_por": criado_por}})
    convite = {"id": str(uuid.uuid4()), "email": email, "nome": nome, "perfil": perfil, "hash": _hash(token),
               "status": PENDENTE, "criado_por": criado_por, "criado_em": agora, "expira_em": agora + validade()}
    await db.convites.insert_one(dict(convite))
    return convite, _link(token)


async def renovar(convite_id: str, por: str) -> Optional[tuple]:
    """Troca o token e renova o prazo de um convite pendente (mesmo vencido). Devolve (convite, link) ou None."""
    token = secrets.token_urlsafe(32)
    agora = _agora()
    doc = await db.convites.find_one_and_update(
        {"id": convite_id, "status": PENDENTE},
        {"$set": {"hash": _hash(token), "expira_em": agora + validade(), "reenviado_em": agora, "reenviado_por": por}},
        projection={"_id": 0}, return_document=ReturnDocument.AFTER)
    return (doc, _link(token)) if doc else None


async def desfazer(convite_id: str) -> None:
    """Apaga um convite cujo email não saiu: não fica pendente um convite que ninguém recebeu."""
    await db.convites.delete_one({"id": convite_id})


async def cancelar(convite_id: str, por: str) -> Optional[Dict[str, Any]]:
    return await db.convites.find_one_and_update(
        {"id": convite_id, "status": PENDENTE},
        {"$set": {"status": CANCELADO, "cancelado_em": _agora(), "cancelado_por": por}},
        projection={"_id": 0}, return_document=ReturnDocument.AFTER)


async def listar(limite: int = 100) -> List[Dict[str, Any]]:
    docs = await db.convites.find({}, {"_id": 0}).sort("criado_em", -1).limit(limite).to_list(limite)
    return [publico(d) for d in docs]


async def pelo_token(token: str) -> Optional[Dict[str, Any]]:
    """O convite do token, em qualquer situação (para dizer ao convidado por que não vale)."""
    return await db.convites.find_one({"hash": _hash(token or "")}, {"_id": 0})


async def consumir(token: str) -> Optional[Dict[str, Any]]:
    """Marca o convite como aceito e o devolve; None se não existe, já foi usado, foi cancelado ou venceu.
    A troca de estado é atômica: o mesmo link não cria duas contas."""
    agora = _agora()
    return await db.convites.find_one_and_update(
        {"hash": _hash(token or ""), "status": PENDENTE, "expira_em": {"$gt": agora}},
        {"$set": {"status": ACEITO, "aceito_em": agora}},
        projection={"_id": 0}, return_document=ReturnDocument.AFTER)


def texto_do_email(nome: str, perfil: str, link: str) -> str:
    papel = "administrador" if perfil == "admin" else "usuário"
    horas = int(validade().total_seconds() // 3600)
    return (
        f"Olá, {nome}.\n\n"
        f"Você foi convidado(a) para acessar o Sistema de Modelagem de Ameaças com o perfil de {papel}.\n"
        f"Para criar sua senha e entrar, abra o link abaixo. Ele vale por {horas} horas e funciona uma única vez:\n\n"
        f"{link}\n\n"
        "No primeiro acesso você vai configurar a autenticação em dois fatores (2FA) com um aplicativo autenticador,\n"
        "como o Google Authenticator. Sem ela não é possível usar o sistema.\n"
        "Se você não esperava este convite, avise a equipe de segurança.\n"
    )


def link_visivel_na_console() -> bool:
    """Só no laboratório, com o email gravado em arquivo, o link aparece na console. Em qualquer outro modo, nunca:
    quem visse o link poderia aceitar o convite no lugar do convidado e cadastrar o próprio 2FA."""
    return os.environ.get("EMAIL_MODO", "arquivo").strip().lower() in ("", "arquivo")


async def criar_indices() -> None:
    await db.convites.create_index("id", unique=True)
    await db.convites.create_index("hash", unique=True)
    await db.convites.create_index([("email", 1), ("status", 1)])
