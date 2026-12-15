from fastapi import APIRouter, HTTPException, Depends, Query, Request, Response, status
from typing import Optional
from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv
from pathlib import Path
from datetime import datetime, timezone
import os

# Load environment variables
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

from auth import AdminUserUpdate, ConviteNovo
from auth_routes import get_current_active_user
from auditoria import registrar
import convites
import email_envio
import protecao_conta

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

admin_router = APIRouter(prefix="/admin", tags=["admin"])

async def get_current_admin(current_user: dict = Depends(get_current_active_user)):
    """Sessão válida (cookie ou Bearer, com revogação) e função de admin."""
    if current_user.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso negado. Apenas administradores podem acessar esta funcionalidade."
        )
    return current_user["email"]

async def get_admin_reautenticado(request: Request, admin_email: str = Depends(get_current_admin)):
    """Admin que confirmou a senha nos últimos 5 minutos nesta sessão (E08). Sem isso: 428."""
    await protecao_conta.exigir_reautenticacao(request)
    return admin_email

@admin_router.get("/users")
async def list_users(response: Response, admin_email: str = Depends(get_current_admin),
                     limite: int = Query(50, ge=1, le=100), pagina: int = Query(1, ge=1, le=100_000)):
    """Usuários, paginados por email (admin only). O total vem no cabeçalho X-Total-Count."""
    response.headers["X-Total-Count"] = str(await db.users.count_documents({}))
    response.headers["Access-Control-Expose-Headers"] = "X-Total-Count"
    users = await (db.users.find({}, {"_id": 0, "password_hash": 0, "totp_secret": 0, "token_version": 0})
                   .sort("email", 1).skip((pagina - 1) * limite).limit(limite).to_list(limite))
    return users

async def _enviar_convite(convite: dict, link: str) -> None:
    await email_envio.enviar(convite["email"], "Convite de acesso - Sistema de Modelagem de Ameaças",
                             convites.texto_do_email(convite["nome"], convite["perfil"], link))


def _resposta_convite(convite: dict, link: str, mensagem: str) -> dict:
    resposta = {"message": mensagem, "convite": convites.publico(convite)}
    if convites.link_visivel_na_console():
        resposta["link"] = link  # só no laboratório (EMAIL_MODO=arquivo)
    return resposta


@admin_router.post("/convites")
async def criar_convite(body: ConviteNovo, request: Request, admin_email: str = Depends(get_admin_reautenticado)):
    """Convida alguém pelo email (E13). Substitui a criação de usuário com senha definida pelo admin."""
    if await db.users.find_one({"email": body.email}, {"_id": 1}):
        raise HTTPException(status_code=400, detail="Já existe um usuário com este email")
    convite, link = await convites.criar(body.email, body.name, body.role, admin_email)
    try:
        await _enviar_convite(convite, link)
    except email_envio.EmailFalhou as e:
        await convites.desfazer(convite["id"])
        await registrar("convite_criado", request, ator=admin_email, alvo=body.email, sucesso=False,
                        detalhes={"perfil": body.role, "erro": str(e)})
        raise HTTPException(status_code=502, detail=f"O convite não foi enviado: {e}. Tente de novo mais tarde.")
    await registrar("convite_criado", request, ator=admin_email, alvo=body.email, detalhes={"perfil": body.role})
    return _resposta_convite(convite, link, f"Convite enviado para {body.email}.")


@admin_router.get("/convites")
async def listar_convites(admin_email: str = Depends(get_current_admin)):
    """Convites mais recentes, com a situação (pendente, aceito, cancelado ou expirado)."""
    return await convites.listar()


@admin_router.post("/convites/{convite_id}/reenviar")
async def reenviar_convite(convite_id: str, request: Request, admin_email: str = Depends(get_admin_reautenticado)):
    """Gera um link novo (o anterior deixa de valer), renova o prazo e envia de novo."""
    anterior = await db.convites.find_one({"id": convite_id, "status": convites.PENDENTE}, {"_id": 0})
    if not anterior:
        raise HTTPException(status_code=404, detail="Convite não encontrado ou já encerrado")
    convite, link = await convites.renovar(convite_id, admin_email)
    try:
        await _enviar_convite(convite, link)
    except email_envio.EmailFalhou as e:
        await registrar("convite_reenviado", request, ator=admin_email, alvo=convite["email"], sucesso=False,
                        detalhes={"erro": str(e)})
        raise HTTPException(status_code=502, detail=f"O convite não foi reenviado: {e}. Tente de novo mais tarde.")
    await registrar("convite_reenviado", request, ator=admin_email, alvo=convite["email"])
    return _resposta_convite(convite, link, f"Convite reenviado para {convite['email']}.")


@admin_router.delete("/convites/{convite_id}")
async def cancelar_convite(convite_id: str, request: Request, admin_email: str = Depends(get_current_admin)):
    """Cancela um convite pendente: o link deixa de valer."""
    convite = await convites.cancelar(convite_id, admin_email)
    if not convite:
        raise HTTPException(status_code=404, detail="Convite não encontrado ou já encerrado")
    await registrar("convite_cancelado", request, ator=admin_email, alvo=convite["email"])
    return {"message": f"Convite de {convite['email']} cancelado."}

@admin_router.put("/users/{user_id}")
async def update_user(user_id: str, body: AdminUserUpdate, request: Request, admin_email: str = Depends(get_current_admin)):
    """Update user (admin only)"""
    user_doc = await db.users.find_one({"id": user_id}, {"_id": 0})
    if not user_doc:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")

    # O admin não pode tirar o próprio acesso (rebaixar-se ou desativar-se): evita ficar sem nenhum admin.
    if user_doc.get("email") == admin_email:
        if body.role is not None and body.role != "admin":
            raise HTTPException(status_code=400, detail="Você não pode remover sua própria função de administrador")
        if body.is_active is False:
            raise HTTPException(status_code=400, detail="Você não pode desativar sua própria conta")

    # Mudar papel, desativar ou reativar exige reautenticação recente (E08); trocar só o nome, não.
    if body.role is not None or body.is_active is not None:
        await protecao_conta.exigir_reautenticacao(request)

    # Prepare update
    update_data = {}
    if body.name is not None:
        update_data["name"] = body.name
    if body.role is not None:
        update_data["role"] = body.role
    if body.is_active is not None:
        update_data["is_active"] = body.is_active
    
    if not update_data:
        raise HTTPException(status_code=400, detail="Nenhum campo para atualizar")
    
    # Desativar derruba as sessões abertas do usuário.
    operacao = {"$set": update_data}
    if body.is_active is False:
        operacao["$inc"] = {"token_version": 1}
    await db.users.update_one({"id": user_id}, operacao)
    await registrar("admin_usuario_editado", request, ator=admin_email, alvo=user_doc["email"], detalhes=update_data)

    return {"message": "Usuário atualizado com sucesso"}

@admin_router.post("/users/{user_id}/reset-password")
async def reset_user_password(user_id: str, request: Request, admin_email: str = Depends(get_admin_reautenticado)):
    """Envia ao usuário um link de redefinição de senha (E08). O admin não vê nem define a senha de ninguém."""
    user_doc = await db.users.find_one({"id": user_id}, {"_id": 0})
    if not user_doc:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    if not user_doc.get("is_active", True):
        raise HTTPException(status_code=400, detail="Reative a conta antes de enviar o link de redefinição")

    link = await protecao_conta.criar_link(user_id, admin_email)
    try:
        await email_envio.enviar(user_doc["email"], "Redefinição de senha - Sistema de Modelagem de Ameaças",
                                 protecao_conta.texto_do_email(user_doc.get("name", ""), link))
    except email_envio.EmailFalhou as e:
        await protecao_conta.db.senha_links.delete_many({"user_id": user_id})
        await registrar("admin_link_redefinicao_enviado", request, ator=admin_email, alvo=user_doc["email"],
                        sucesso=False, detalhes={"erro": str(e)})
        raise HTTPException(status_code=502, detail=f"O link não foi enviado: {e}. Tente de novo mais tarde.")

    await registrar("admin_link_redefinicao_enviado", request, ator=admin_email, alvo=user_doc["email"])
    return {"message": f"Link de redefinição enviado para {user_doc['email']}. Ele vale por 30 minutos."}

@admin_router.delete("/users/{user_id}")
async def delete_user(user_id: str, request: Request, admin_email: str = Depends(get_admin_reautenticado)):
    """Delete user (admin only)"""
    # Prevent admin from deleting themselves
    admin_doc = await db.users.find_one({"email": admin_email}, {"_id": 0})
    if admin_doc and admin_doc.get("id") == user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Você não pode deletar sua própria conta"
        )
    
    alvo = await db.users.find_one({"id": user_id}, {"_id": 0, "email": 1})
    result = await db.users.delete_one({"id": user_id})

    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")

    await registrar("admin_usuario_excluido", request, ator=admin_email, alvo=(alvo or {}).get("email"))
    return {"message": "Usuário deletado com sucesso"}

@admin_router.get("/audit")
async def list_audit(
    admin_email: str = Depends(get_current_admin),
    limit: int = Query(200, ge=1, le=1000),
    ator: Optional[str] = Query(None, max_length=254),
    evento: Optional[str] = Query(None, max_length=60),
    so_falhas: bool = False,
    so_acessos_negados: bool = False,
):
    """Trilha de auditoria, do mais recente para o mais antigo (admin only)."""
    filtro = {}
    if ator:
        filtro["ator"] = ator.strip().lower()
    if evento:
        filtro["evento"] = evento
    if so_acessos_negados:
        filtro["evento"] = {"$in": ["acesso_negado", "acesso_nao_autenticado"]}
    if so_falhas:
        filtro["sucesso"] = False
    registros = await db.audit_log.find(filtro, {"_id": 0}).sort("quando", -1).to_list(limit)
    for r in registros:
        quando = r.get("quando")
        if isinstance(quando, datetime):
            # O Mongo devolve a data sem fuso; ela foi gravada em UTC.
            r["quando"] = (quando if quando.tzinfo else quando.replace(tzinfo=timezone.utc)).isoformat()
    return registros

@admin_router.get("/stats")
async def get_admin_stats(admin_email: str = Depends(get_current_admin)):
    """Get admin dashboard stats"""
    # Count users
    total_users = await db.users.count_documents({})
    admin_users = await db.users.count_documents({"role": "admin"})
    active_users = await db.users.count_documents({"is_active": True})
    
    # Count projects
    total_projects = await db.projects.count_documents({})
    completed_projects = await db.projects.count_documents({"status": "completed"})
    
    return {
        "users": {
            "total": total_users,
            "admins": admin_users,
            "active": active_users
        },
        "projects": {
            "total": total_projects,
            "completed": completed_projects
        }
    }
