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

from auth import (
    AdminUserCreate, AdminUserUpdate, AdminPasswordReset, get_password_hash
)
from auth_routes import get_current_active_user
from auditoria import registrar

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

@admin_router.get("/users")
async def list_users(response: Response, admin_email: str = Depends(get_current_admin),
                     limite: int = Query(50, ge=1, le=100), pagina: int = Query(1, ge=1, le=100_000)):
    """Usuários, paginados por email (admin only). O total vem no cabeçalho X-Total-Count."""
    response.headers["X-Total-Count"] = str(await db.users.count_documents({}))
    response.headers["Access-Control-Expose-Headers"] = "X-Total-Count"
    users = await (db.users.find({}, {"_id": 0, "password_hash": 0, "totp_secret": 0, "token_version": 0})
                   .sort("email", 1).skip((pagina - 1) * limite).limit(limite).to_list(limite))
    return users

@admin_router.post("/users")
async def create_user_admin(user_data: AdminUserCreate, request: Request, admin_email: str = Depends(get_current_admin)):
    """Create new user (admin only)"""
    # Check if user already exists
    existing_user = await db.users.find_one({"email": user_data.email})
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email já cadastrado"
        )
    
    # Create user
    user_dict = {
        "id": str(__import__('uuid').uuid4()),
        "email": user_data.email,
        "name": user_data.name,
        "role": user_data.role,
        "password_hash": get_password_hash(user_data.password),
        "is_active": True,
        "totp_secret": None,
        "totp_enabled": False,
        "token_version": 0,
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    
    await db.users.insert_one(user_dict)
    await registrar("admin_usuario_criado", request, ator=admin_email, alvo=user_dict["email"],
                    detalhes={"role": user_dict["role"]})

    return {
        "message": "Usuário criado com sucesso",
        "user": {
            "id": user_dict["id"],
            "email": user_dict["email"],
            "name": user_dict["name"],
            "role": user_dict["role"]
        }
    }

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
async def reset_user_password(user_id: str, body: AdminPasswordReset, request: Request, admin_email: str = Depends(get_current_admin)):
    """Reset user password (admin only)"""
    user_doc = await db.users.find_one({"id": user_id}, {"_id": 0})
    if not user_doc:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    
    # Update password
    new_hash = get_password_hash(body.new_password)
    await db.users.update_one(
        {"id": user_id},
        # Senha nova encerra as sessões abertas com a senha antiga.
        {"$set": {"password_hash": new_hash}, "$inc": {"token_version": 1}}
    )
    
    await registrar("admin_senha_resetada", request, ator=admin_email, alvo=user_doc["email"])
    return {"message": "Senha resetada com sucesso"}

@admin_router.delete("/users/{user_id}")
async def delete_user(user_id: str, request: Request, admin_email: str = Depends(get_current_admin)):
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
