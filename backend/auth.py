from fastapi import HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import bcrypt
from datetime import datetime, timedelta, timezone
import jwt
import pyotp
import qrcode
import io
import base64
import os
import uuid
from pydantic import BaseModel, ConfigDict, EmailStr, AfterValidator, StringConstraints
from typing import Annotated, Literal, Optional

# Security configurations
SECRET_KEY = os.environ.get('JWT_SECRET_KEY')
if not SECRET_KEY:
    raise RuntimeError("JWT_SECRET_KEY environment variable must be set")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 8  # 8 horas: uma jornada de trabalho

# Sessão em cookie HttpOnly: o JavaScript da página não lê o token, então um XSS não consegue roubá-lo.
SESSION_COOKIE_NAME = "bmg_session"
# Secure: o navegador só envia o cookie por HTTPS. Desligue (false) apenas no desenvolvimento local em http.
COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "true").strip().lower() != "false"

security = HTTPBearer()

# Models
# Limites de tamanho em toda entrada: texto sem limite permite encher o banco e travar o servidor.
# Emails sempre em minúsculas: "Fulano@x.com" e "fulano@x.com" são a mesma conta.
Email = Annotated[EmailStr, AfterValidator(lambda v: v.strip().lower())]
Nome = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
SenhaInformada = Annotated[str, StringConstraints(max_length=256)]  # senha digitada para conferir (não para cadastrar)
CodigoTOTP = Annotated[str, StringConstraints(strip_whitespace=True, max_length=10)]

def _validar_forca_senha(v: str) -> str:
    if len(v) < 8:
        raise ValueError("A senha deve ter pelo menos 8 caracteres")
    if len(v.encode("utf-8")) > 72:
        raise ValueError("A senha deve ter no máximo 72 bytes")
    return v

SenhaNova = Annotated[str, AfterValidator(_validar_forca_senha)]

class UserRegister(BaseModel):
    """Cadastro público: o papel nunca vem do cliente (é sempre "user"); campo desconhecido é recusado (422)."""
    model_config = ConfigDict(extra="forbid")
    email: Email
    password: SenhaNova
    name: Nome

class ConviteNovo(BaseModel):
    """Convite (E13): o admin decide email, nome e perfil; a senha é o convidado quem escolhe."""
    model_config = ConfigDict(extra="forbid")
    email: Email
    name: Nome
    role: Literal["user", "admin"] = "user"

class UserLogin(BaseModel):
    email: Email
    password: SenhaInformada

# Corpos das rotas que recebem segredo: no corpo da requisição, nunca na URL (que fica em logs).
class TOTPCode(BaseModel):
    token: CodigoTOTP

class DisableTwoFactor(BaseModel):
    """Desativar o 2FA pede a senha e um código do autenticador: só a senha não basta para remover o segundo fator."""
    password: SenhaInformada
    token: CodigoTOTP

class PasswordConfirm(BaseModel):
    password: SenhaInformada

class PasswordChange(BaseModel):
    current_password: SenhaInformada
    new_password: SenhaNova

class TokenConvite(BaseModel):
    """Token do convite, no corpo (nunca na URL, que fica em logs) (E13). Campo a mais (ex.: role) é recusado."""
    model_config = ConfigDict(extra="forbid")
    token: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]

class AceitarConvite(TokenConvite):
    """Senha escolhida pelo próprio convidado ao aceitar o convite (E13)."""
    new_password: SenhaNova

class RedefinirSenha(BaseModel):
    """Senha nova definida pelo próprio usuário com o link recebido por e-mail (E08)."""
    token: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    new_password: SenhaNova

class AdminUserUpdate(BaseModel):
    name: Optional[Nome] = None
    role: Optional[Literal["user", "admin"]] = None
    is_active: Optional[bool] = None

class TwoFactorVerify(BaseModel):
    email: Email
    token: CodigoTOTP
    temp_token: Annotated[str, StringConstraints(max_length=2048)]

class User(BaseModel):
    id: str
    email: str
    name: str
    role: str = "user"  # user or admin
    is_active: bool = True
    totp_secret: Optional[str] = None
    totp_enabled: bool = False
    created_at: datetime

# Password hashing
def get_password_hash(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

# Hash de uma senha qualquer, usado quando o email não existe: o login gasta o mesmo tempo com ou sem conta,
# e quem mede o tempo de resposta não descobre quais emails estão cadastrados.
DUMMY_PASSWORD_HASH = bcrypt.hashpw(uuid.uuid4().hex.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except ValueError:
        # bcrypt 5 recusa senha com mais de 72 bytes; nenhuma senha cadastrada passa desse tamanho.
        return False

# JWT token
def create_access_token(data: dict, expires_delta: Optional[timedelta] = None, token_type: str = "access"):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    # jti identifica o token (permite revogar no logout); iat registra quando foi emitido.
    to_encode.update({
        "exp": expire,
        "iat": datetime.now(timezone.utc),
        "jti": str(uuid.uuid4()),
        "token_type": token_type,
    })
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def decode_access_token(token: str, expected_type: Optional[str] = "access"):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        if expected_type is not None:
            token_type = payload.get("token_type", "access")
            if token_type != expected_type:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token inválido para esta operação"
                )
            if expected_type == "access" and payload.get("temp"):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Autenticação de dois fatores pendente"
                )
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token expirado"
        )
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido"
        )

# Dependency to get current user
async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security), db = None):
    token = credentials.credentials
    payload = decode_access_token(token)
    user_email = payload.get("sub")
    
    if user_email is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciais inválidas"
        )
    
    # Get user from database
    if db:
        user_doc = await db.users.find_one({"email": user_email}, {"_id": 0})
        if not user_doc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Usuário não encontrado"
            )
        
        # Convert datetime
        if isinstance(user_doc.get('created_at'), str):
            user_doc['created_at'] = datetime.fromisoformat(user_doc['created_at'])
        
        return User(**user_doc)
    
    return user_email

def require_admin(user: User):
    """Check if user is admin"""
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso negado. Apenas administradores podem realizar esta ação."
        )
    return user

# TOTP (2FA) functions
def generate_totp_secret() -> str:
    """Generate a new TOTP secret"""
    return pyotp.random_base32()

def get_totp_uri(email: str, secret: str, issuer: str = "BMG Threat Modeling") -> str:
    """Get TOTP URI for QR code"""
    return pyotp.totp.TOTP(secret).provisioning_uri(
        name=email,
        issuer_name=issuer
    )

def generate_qr_code(uri: str) -> str:
    """Generate QR code image as base64"""
    qr = qrcode.QRCode(version=1, box_size=10, border=5)
    qr.add_data(uri)
    qr.make(fit=True)
    
    img = qr.make_image(fill_color="black", back_color="white")
    
    # Convert to base64
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    img_str = base64.b64encode(buffer.getvalue()).decode()
    
    return f"data:image/png;base64,{img_str}"

def verify_totp_token(secret: str, token: str) -> bool:
    """Verify TOTP token"""
    totp = pyotp.TOTP(secret)
    return totp.verify(token, valid_window=1)  # Allow 1 step before/after for clock skew
