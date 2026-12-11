from fastapi import APIRouter, HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv
from pathlib import Path
from datetime import datetime, timezone
import os

# Load environment variables
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

from auth import (
    UserCreate, get_password_hash, decode_access_token
)

security = HTTPBearer()

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

admin_router = APIRouter(prefix="/admin", tags=["admin"])

async def get_current_admin(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Verify user is admin"""
    token = credentials.credentials
    payload = decode_access_token(token, expected_type="access")
    user_email = payload.get("sub")
    
    if not user_email:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciais inválidas"
        )
    
    # Get user from database
    user_doc = await db.users.find_one({"email": user_email}, {"_id": 0})
    if not user_doc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuário não encontrado"
        )
    
    if not user_doc.get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Usuário desativado"
        )
    
    # Check if user is admin
    if user_doc.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso negado. Apenas administradores podem acessar esta funcionalidade."
        )
    
    return user_email

@admin_router.get("/users")
async def list_users(admin_email: str = Depends(get_current_admin)):
    """List all users (admin only)"""
    users = await db.users.find({}, {"_id": 0, "password_hash": 0, "totp_secret": 0}).to_list(1000)
    return users

@admin_router.post("/users")
async def create_user_admin(user_data: UserCreate, admin_email: str = Depends(get_current_admin)):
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
        "role": user_data.role if user_data.role in ["user", "admin"] else "user",
        "password_hash": get_password_hash(user_data.password),
        "is_active": True,
        "totp_secret": None,
        "totp_enabled": False,
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    
    await db.users.insert_one(user_dict)
    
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
async def update_user(user_id: str, name: str = None, role: str = None, is_active: bool = None, admin_email: str = Depends(get_current_admin)):
    """Update user (admin only)"""
    user_doc = await db.users.find_one({"id": user_id}, {"_id": 0})
    if not user_doc:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    
    # Prepare update
    update_data = {}
    if name is not None:
        update_data["name"] = name
    if role is not None and role in ["user", "admin"]:
        update_data["role"] = role
    if is_active is not None:
        update_data["is_active"] = is_active
    
    if not update_data:
        raise HTTPException(status_code=400, detail="Nenhum campo para atualizar")
    
    # Update user
    await db.users.update_one(
        {"id": user_id},
        {"$set": update_data}
    )
    
    return {"message": "Usuário atualizado com sucesso"}

@admin_router.post("/users/{user_id}/reset-password")
async def reset_user_password(user_id: str, new_password: str, admin_email: str = Depends(get_current_admin)):
    """Reset user password (admin only)"""
    user_doc = await db.users.find_one({"id": user_id}, {"_id": 0})
    if not user_doc:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    
    # Update password
    new_hash = get_password_hash(new_password)
    await db.users.update_one(
        {"id": user_id},
        {"$set": {"password_hash": new_hash}}
    )
    
    return {"message": "Senha resetada com sucesso"}

@admin_router.delete("/users/{user_id}")
async def delete_user(user_id: str, admin_email: str = Depends(get_current_admin)):
    """Delete user (admin only)"""
    # Prevent admin from deleting themselves
    admin_doc = await db.users.find_one({"email": admin_email}, {"_id": 0})
    if admin_doc and admin_doc.get("id") == user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Você não pode deletar sua própria conta"
        )
    
    result = await db.users.delete_one({"id": user_id})
    
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    
    return {"message": "Usuário deletado com sucesso"}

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
