from fastapi import APIRouter, HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv
from pathlib import Path
import uuid
from datetime import datetime, timezone, timedelta
import os

# Load environment variables
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

from auth import (
    UserCreate, UserLogin, TwoFactorVerify, User,
    get_password_hash, verify_password, create_access_token, decode_access_token,
    generate_totp_secret, get_totp_uri, generate_qr_code, verify_totp_token
)

security = HTTPBearer()

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

auth_router = APIRouter(prefix="/auth", tags=["authentication"])

@auth_router.post("/register")
async def register(user_data: UserCreate):
    """Register a new user"""
    # Check if user already exists
    existing_user = await db.users.find_one({"email": user_data.email})
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email já cadastrado"
        )
    
    # Create user (public registration always creates standard user role)
    user_dict = {
        "id": str(uuid.uuid4()),
        "email": user_data.email,
        "name": user_data.name,
        "role": "user",
        "password_hash": get_password_hash(user_data.password),
        "is_active": True,
        "totp_secret": None,
        "totp_enabled": False,
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    
    await db.users.insert_one(user_dict)
    
    return {
        "message": "Usuário cadastrado com sucesso",
        "email": user_data.email
    }

@auth_router.post("/login")
async def login(credentials: UserLogin):
    """Login user - first step"""
    # Find user
    user_doc = await db.users.find_one({"email": credentials.email}, {"_id": 0})
    if not user_doc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email ou senha incorretos"
        )
    
    # Verify password
    if not verify_password(credentials.password, user_doc["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email ou senha incorretos"
        )
    
    if not user_doc.get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Usuário desativado"
        )
    
    # Check if 2FA is enabled
    if user_doc.get("totp_enabled"):
        # Generate temporary token for 2FA verification
        temp_token = create_access_token(
            data={"sub": credentials.email, "temp": True},
            expires_delta=timedelta(minutes=5),
            token_type="2fa_pending"
        )
        return {
            "requires_2fa": True,
            "temp_token": temp_token,
            "message": "Digite o código do Google Authenticator"
        }
    
    # No 2FA - generate access token
    access_token = create_access_token(data={"sub": credentials.email})
    
    return {
        "requires_2fa": False,
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": user_doc["id"],
            "email": user_doc["email"],
            "name": user_doc["name"],
            "role": user_doc.get("role", "user"),
            "totp_enabled": user_doc.get("totp_enabled", False)
        }
    }

@auth_router.post("/verify-2fa")
async def verify_2fa(verification: TwoFactorVerify):
    """Verify 2FA token and complete login"""
    payload = decode_access_token(verification.temp_token, expected_type="2fa_pending")
    if payload.get("sub") != verification.email:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token temporário inválido para este usuário"
        )

    # Find user
    user_doc = await db.users.find_one({"email": verification.email}, {"_id": 0})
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
    
    # Verify TOTP token
    if not user_doc.get("totp_secret"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="2FA não configurado"
        )
    
    if not verify_totp_token(user_doc["totp_secret"], verification.token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Código inválido ou expirado"
        )
    
    # Generate access token
    access_token = create_access_token(data={"sub": verification.email})
    
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": user_doc["id"],
            "email": user_doc["email"],
            "name": user_doc["name"],
            "role": user_doc.get("role", "user"),
            "totp_enabled": True
        }
    }

async def get_current_active_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Get current active user document from access token"""
    token = credentials.credentials
    payload = decode_access_token(token, expected_type="access")
    user_email = payload.get("sub")
    if not user_email:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciais inválidas"
        )
    user_doc = await db.users.find_one({"email": user_email}, {"_id": 0, "password_hash": 0, "totp_secret": 0})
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
    return user_doc

async def get_current_user_email(current_user: dict = Depends(get_current_active_user)):
    """Get current user email from validated active user"""
    return current_user["email"]

@auth_router.post("/setup-2fa")
async def setup_2fa(user_email: str = Depends(get_current_user_email)):
    """Setup 2FA for current user"""
    user_doc = await db.users.find_one({"email": user_email}, {"_id": 0})
    if not user_doc:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    
    # Generate TOTP secret
    secret = generate_totp_secret()
    
    # Update user with secret (but don't enable yet)
    await db.users.update_one(
        {"email": user_email},
        {"$set": {"totp_secret": secret}}
    )
    
    # Generate QR code
    uri = get_totp_uri(user_email, secret)
    qr_code = generate_qr_code(uri)
    
    return {
        "secret": secret,
        "qr_code": qr_code,
        "message": "Escaneie o QR code com Google Authenticator ou Authy"
    }

@auth_router.post("/enable-2fa")
async def enable_2fa(token: str, user_email: str = Depends(get_current_user_email)):
    """Enable 2FA after verifying setup"""
    user_doc = await db.users.find_one({"email": user_email}, {"_id": 0})
    if not user_doc:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    
    if not user_doc.get("totp_secret"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Configure o 2FA primeiro"
        )
    
    # Verify token
    if not verify_totp_token(user_doc["totp_secret"], token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Código inválido"
        )
    
    # Enable 2FA
    await db.users.update_one(
        {"email": user_email},
        {"$set": {"totp_enabled": True}}
    )
    
    return {"message": "2FA habilitado com sucesso"}

@auth_router.post("/disable-2fa")
async def disable_2fa(password: str, user_email: str = Depends(get_current_user_email)):
    """Disable 2FA (requires password confirmation)"""
    user_doc = await db.users.find_one({"email": user_email}, {"_id": 0})
    if not user_doc:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    
    # Verify password
    if not verify_password(password, user_doc["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Senha incorreta"
        )
    
    # Disable 2FA
    await db.users.update_one(
        {"email": user_email},
        {"$set": {
            "totp_enabled": False,
            "totp_secret": None
        }}
    )
    
    return {"message": "2FA desabilitado"}

@auth_router.get("/me")
async def get_me(user_email: str = Depends(get_current_user_email)):
    """Get current user info"""
    user_doc = await db.users.find_one({"email": user_email}, {"_id": 0, "password_hash": 0})
    if not user_doc:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    
    return user_doc
