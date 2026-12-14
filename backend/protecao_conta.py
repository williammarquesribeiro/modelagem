"""Link de redefinição de senha e reautenticação do administrador (E08).

Link de redefinição: o admin pede, o usuário recebe por e-mail. O token é aleatório (secrets) e só o hash SHA-256 fica
no banco: quem ler o banco não consegue usar o link. Vale por 30 minutos, uma única vez; usar troca a senha, encerra
as sessões abertas e apaga os outros links do usuário.

Reautenticação: o admin confirma a própria senha e fica liberado por 5 minutos naquela sessão (o jti do token de
sessão). Ações sensíveis sem reautenticação recente respondem 428, com o cabeçalho X-Reautenticacao: necessaria.
"""
import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import HTTPException, Request
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv(Path(__file__).parent / ".env")

_client = AsyncIOMotorClient(os.environ["MONGO_URL"])
db = _client[os.environ["DB_NAME"]]

VALIDADE_LINK = timedelta(minutes=30)
JANELA_REAUTENTICACAO = timedelta(minutes=5)
STATUS_REAUTENTICACAO = 428  # Precondition Required: não é acesso negado, é "confirme a senha e repita"


def _agora() -> datetime:
    return datetime.now(timezone.utc)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def url_publica() -> str:
    return os.environ.get("APP_URL_PUBLICA", "http://localhost:3000").rstrip("/")


# ---------------------------------------------------------------- link de redefinição

async def criar_link(user_id: str, pedido_por: str) -> str:
    """Cria o link e invalida os anteriores do usuário. Devolve a URL completa (só vai para o e-mail)."""
    token = secrets.token_urlsafe(32)
    await db.senha_links.delete_many({"user_id": user_id})
    await db.senha_links.insert_one({
        "hash": _hash(token), "user_id": user_id, "pedido_por": pedido_por,
        "criado_em": _agora(), "expira_em": _agora() + VALIDADE_LINK,
    })
    # O token vai no fragmento (#): o navegador não o envia ao servidor nem o grava em log de acesso.
    return f"{url_publica()}/redefinir-senha#token={token}"


async def consumir_link(token: str) -> Optional[str]:
    """Marca o link como usado e devolve o id do usuário; None se não existe, já foi usado ou expirou.
    A remoção é atômica: duas requisições com o mesmo link não trocam a senha duas vezes."""
    doc = await db.senha_links.find_one_and_delete({"hash": _hash(token or ""), "expira_em": {"$gt": _agora()}})
    if not doc:
        return None
    await db.senha_links.delete_many({"user_id": doc["user_id"]})
    return doc["user_id"]


def texto_do_email(nome: str, link: str) -> str:
    return (
        f"Olá, {nome}.\n\n"
        "Um administrador do Sistema de Modelagem de Ameaças pediu a redefinição da sua senha.\n"
        "Para criar uma senha nova, abra o link abaixo. Ele vale por 30 minutos e funciona uma única vez:\n\n"
        f"{link}\n\n"
        "Ao definir a senha nova, as sessões abertas com a senha antiga são encerradas.\n"
        "Se você não esperava esta mensagem, avise a equipe de segurança.\n"
    )


# ---------------------------------------------------------------- reautenticação

async def registrar_reautenticacao(jti: str, email: str) -> datetime:
    ate = _agora() + JANELA_REAUTENTICACAO
    await db.reautenticacoes.update_one({"jti": jti}, {"$set": {"jti": jti, "email": email, "ate": ate}}, upsert=True)
    return ate


async def reautenticado(request: Request) -> bool:
    jti = getattr(request.state, "jti", None)
    if not jti:
        return False
    return bool(await db.reautenticacoes.find_one({"jti": jti, "ate": {"$gt": _agora()}}, {"_id": 1}))


def erro_reautenticacao() -> HTTPException:
    return HTTPException(status_code=STATUS_REAUTENTICACAO, detail="Confirme sua senha para continuar.",
                         headers={"X-Reautenticacao": "necessaria"})


async def exigir_reautenticacao(request: Request) -> None:
    if not await reautenticado(request):
        raise erro_reautenticacao()


async def criar_indices() -> None:
    await db.senha_links.create_index("hash", unique=True)
    await db.senha_links.create_index("expira_em", expireAfterSeconds=0)
    await db.reautenticacoes.create_index("jti", unique=True)
    await db.reautenticacoes.create_index("ate", expireAfterSeconds=0)
