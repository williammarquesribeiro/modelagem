from fastapi import APIRouter, HTTPException, Depends, Request, Response, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv
from pathlib import Path
import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional
import os

# Load environment variables
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

from auth import (
    UserRegister, UserLogin, TwoFactorVerify, TOTPCode, DisableTwoFactor, PasswordChange, PasswordConfirm,
    RedefinirSenha, TokenConvite, AceitarConvite,
    get_password_hash, verify_password, create_access_token, decode_access_token,
    generate_totp_secret, get_totp_uri, generate_qr_code, verify_totp_token,
    SESSION_COOKIE_NAME, COOKIE_SECURE, DUMMY_PASSWORD_HASH,
)
from rate_limit import (
    client_ip, login_por_conta, login_por_ip, codigo_2fa_por_conta,
    senha_sensivel_por_conta, cadastro_por_ip, setup_2fa_por_conta, redefinicao_por_ip, convite_por_ip,
)
from auditoria import registrar
import convites
import protecao_conta
import sessao

# auto_error=False: a sessão pode vir do cookie (navegador) ou do cabeçalho Authorization (scripts e testes).
bearer = HTTPBearer(auto_error=False)

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

auth_router = APIRouter(prefix="/auth", tags=["authentication"])

# Mesma resposta para email inexistente, senha errada e conta desativada: quem tenta entrar
# não descobre quais emails estão cadastrados nem em que situação está cada conta.
LOGIN_FALHOU = "Email ou senha incorretos"
CODIGO_2FA_FALHOU = "Código inválido ou expirado"
METODOS_SEGUROS = {"GET", "HEAD", "OPTIONS"}

# Cadastro público desligado por padrão: num sistema interno, só o admin cria contas (painel /admin).
# Assim também não dá para testar pelo cadastro quais emails já existem.
CADASTRO_PUBLICO = os.environ.get("CADASTRO_PUBLICO", "false").strip().lower() == "true"

# 2FA obrigatório para todos (E13; antes só admin, E10): sem ele, a senha salva no navegador bastaria para entrar.
# Quem não tem 2FA ativo só usa as rotas abaixo, para ver os próprios dados e ativar o 2FA.
# ADMIN_2FA_OBRIGATORIO é o nome antigo da mesma chave, aceito para não quebrar instalações já configuradas.
DOIS_FATORES_OBRIGATORIO = (os.environ.get("DOIS_FATORES_OBRIGATORIO")
                            or os.environ.get("ADMIN_2FA_OBRIGATORIO", "true")).strip().lower() != "false"
ROTAS_SEM_2FA = {"/api/auth/me", "/api/auth/setup-2fa", "/api/auth/enable-2fa"}


def _erro_login() -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=LOGIN_FALHOU)


def _erro_2fa() -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=CODIGO_2FA_FALHOU)


def precisa_ativar_2fa(user_doc: dict) -> bool:
    return DOIS_FATORES_OBRIGATORIO and not user_doc.get("totp_enabled", False)


def _dados_publicos(user_doc: dict) -> dict:
    return {
        "id": user_doc["id"],
        "email": user_doc["email"],
        "name": user_doc["name"],
        "role": user_doc.get("role", "user"),
        "totp_enabled": user_doc.get("totp_enabled", False),
        "precisa_ativar_2fa": precisa_ativar_2fa(user_doc),
    }


async def _abrir_sessao(response: Response, user_doc: dict) -> None:
    """Emite o token de acesso e o grava num cookie HttpOnly (o JavaScript da página não o lê)."""
    token = create_access_token(data={"sub": user_doc["email"], "ver": user_doc.get("token_version", 0)})
    payload = decode_access_token(token, expected_type="access")
    await sessao.iniciar(payload["jti"], user_doc["email"], datetime.fromtimestamp(payload["exp"], tz=timezone.utc))
    # Sem max_age/expires: é um cookie de sessão, que o navegador apaga ao ser fechado. O limite de
    # 8 horas continua no próprio token (exp), conferido no servidor.
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="strict",
        path="/api",
    )


def _token_da_requisicao(request: Request, credentials: Optional[HTTPAuthorizationCredentials]):
    """Devolve (token, veio_do_cookie)."""
    if credentials and credentials.credentials:
        return credentials.credentials, False
    return request.cookies.get(SESSION_COOKIE_NAME), True


@auth_router.get("/config")
async def config_publica():
    """O que a tela de login precisa saber antes de alguém entrar."""
    return {"cadastro_publico": CADASTRO_PUBLICO,
            "sessao_inatividade_minutos": int(sessao.INATIVIDADE.total_seconds() // 60)}

@auth_router.post("/register")
async def register(user_data: UserRegister, request: Request):
    """Register a new user"""
    if not CADASTRO_PUBLICO:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="O cadastro é feito por um administrador. Peça o seu acesso a ele."
        )
    ip_key = f"ip:{client_ip(request)}"
    cadastro_por_ip.check(ip_key)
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
        "token_version": 0,
        "created_at": datetime.now(timezone.utc).isoformat()
    }

    await db.users.insert_one(user_dict)
    cadastro_por_ip.record_failure(ip_key)  # conta cada cadastro feito pelo IP
    await registrar("cadastro", request, ator=user_data.email, alvo=user_data.email)

    return {
        "message": "Usuário cadastrado com sucesso",
        "email": user_data.email
    }

@auth_router.post("/login")
async def login(credentials: UserLogin, request: Request, response: Response):
    """Login user - first step"""
    account_key = f"conta:{credentials.email.lower()}"
    ip_key = f"ip:{client_ip(request)}"
    try:
        login_por_conta.check(account_key)
        login_por_ip.check(ip_key)
    except HTTPException:
        await registrar("login_bloqueado", request, ator=credentials.email, sucesso=False)
        raise

    user_doc = await db.users.find_one({"email": credentials.email}, {"_id": 0})
    # Sem conta, confere a senha contra um hash qualquer: a resposta demora o mesmo que com conta.
    senha_ok = verify_password(credentials.password, user_doc["password_hash"] if user_doc else DUMMY_PASSWORD_HASH)
    if not user_doc or not senha_ok or not user_doc.get("is_active", True):
        login_por_conta.record_failure(account_key)
        login_por_ip.record_failure(ip_key)
        # O motivo fica só na auditoria (para o admin investigar); a resposta continua genérica.
        motivo = "sem_conta" if not user_doc else ("senha_errada" if not senha_ok else "conta_desativada")
        await registrar("login_falha", request, ator=credentials.email, sucesso=False, detalhes={"motivo": motivo})
        raise _erro_login()

    login_por_conta.reset(account_key)

    # Check if 2FA is enabled
    if user_doc.get("totp_enabled"):
        # Generate temporary token for 2FA verification
        temp_token = create_access_token(
            data={"sub": credentials.email, "temp": True},
            expires_delta=timedelta(minutes=5),
            token_type="2fa_pending"
        )
        await registrar("login_senha_ok_aguarda_2fa", request, ator=credentials.email)
        return {
            "requires_2fa": True,
            "temp_token": temp_token,
            "message": "Digite o código do Google Authenticator"
        }

    await _abrir_sessao(response, user_doc)
    await registrar("login", request, ator=credentials.email)
    return {"requires_2fa": False, "user": _dados_publicos(user_doc)}

@auth_router.post("/verify-2fa")
async def verify_2fa(verification: TwoFactorVerify, request: Request, response: Response):
    """Verify 2FA token and complete login"""
    account_key = f"conta:{verification.email.lower()}"
    try:
        codigo_2fa_por_conta.check(account_key)
    except HTTPException:
        await registrar("2fa_bloqueado", request, ator=verification.email, sucesso=False)
        raise

    try:
        payload = decode_access_token(verification.temp_token, expected_type="2fa_pending")
    except HTTPException:
        codigo_2fa_por_conta.record_failure(account_key)
        await registrar("2fa_falha", request, ator=verification.email, sucesso=False, detalhes={"motivo": "token_temporario"})
        raise _erro_2fa()

    user_doc = await db.users.find_one({"email": verification.email}, {"_id": 0})
    valido = (
        payload.get("sub") == verification.email
        and user_doc is not None
        and user_doc.get("is_active", True)
        and user_doc.get("totp_secret")
        and verify_totp_token(user_doc["totp_secret"], verification.token)
    )
    if not valido:
        codigo_2fa_por_conta.record_failure(account_key)
        await registrar("2fa_falha", request, ator=verification.email, sucesso=False, detalhes={"motivo": "codigo"})
        raise _erro_2fa()
    codigo_2fa_por_conta.reset(account_key)

    await _abrir_sessao(response, user_doc)
    await registrar("login", request, ator=verification.email, detalhes={"com_2fa": True})
    return {"user": _dados_publicos(user_doc)}

async def get_current_active_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer),
):
    """Usuário da sessão: valida o token, a revogação (logout) e a versão da sessão (reset de senha)."""
    token, veio_do_cookie = _token_da_requisicao(request, credentials)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Não autenticado")

    # Proteção contra CSRF: o cookie já é SameSite=Strict; além disso, alteração feita com o cookie
    # precisa do cabeçalho X-Requested-With, que outro site não consegue mandar sem passar pelo CORS.
    if veio_do_cookie and request.method not in METODOS_SEGUROS:
        if request.headers.get("X-Requested-With") != "XMLHttpRequest":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Requisição recusada")

    payload = decode_access_token(token, expected_type="access")
    user_email = payload.get("sub")
    if not user_email:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Credenciais inválidas")

    if payload.get("jti") and await db.revoked_tokens.find_one({"jti": payload["jti"]}, {"_id": 1}):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sessão encerrada. Entre novamente.")

    user_doc = await db.users.find_one({"email": user_email}, {"_id": 0, "password_hash": 0, "totp_secret": 0})
    if not user_doc or not user_doc.get("is_active", True):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sessão inválida. Entre novamente.")

    # Reset de senha ou desativação aumentam token_version: as sessões abertas antes deixam de valer.
    if payload.get("ver", 0) != user_doc.get("token_version", 0):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sessão expirada. Entre novamente.")

    # Quem fez a requisição: a trilha de auditoria usa isto para registrar acessos negados (403) depois.
    request.state.usuario = user_doc["email"]

    # Inatividade (E10): passou do prazo sem usar o sistema, a sessão acaba aqui.
    if payload.get("jti"):
        expira_em = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
        restante = await sessao.conferir_e_renovar(payload["jti"], user_email, expira_em)
        if restante is None:
            await db.revoked_tokens.update_one(
                {"jti": payload["jti"]}, {"$set": {"jti": payload["jti"], "expires_at": expira_em}}, upsert=True)
            await sessao.encerrar(payload["jti"])
            await registrar("sessao_expirada_inatividade", request, ator=user_email,
                            detalhes={"minutos": int(sessao.INATIVIDADE.total_seconds() // 60)})
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                                detail="Sessão expirada por inatividade. Entre novamente.")
        # O middleware põe isto no cabeçalho X-Sessao-Restante: a tela avisa antes de expirar.
        request.state.sessao_restante = restante

    # Sem 2FA ativo (E10, E13): só pode ver os próprios dados e ativar o 2FA.
    if precisa_ativar_2fa(user_doc) and request.url.path not in ROTAS_SEM_2FA:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Ative o 2FA antes de usar o sistema. Configure no seu perfil.",
                            headers={"X-2FA": "obrigatorio"})

    # Identifica esta sessão: a reautenticação do admin (E08) vale só para ela.
    request.state.jti = payload.get("jti")
    return user_doc

async def get_current_user_email(current_user: dict = Depends(get_current_active_user)):
    """Get current user email from validated active user"""
    return current_user["email"]

@auth_router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer),
):
    """Encerra a sessão no servidor: o token entra na lista de revogados até expirar, e o cookie é apagado."""
    token, _ = _token_da_requisicao(request, credentials)
    if token:
        try:
            payload = decode_access_token(token, expected_type="access")
        except HTTPException:
            payload = None  # já inválido ou expirado: basta apagar o cookie
        if payload:
            await registrar("logout", request, ator=payload.get("sub"))
        if payload and payload.get("jti"):
            await sessao.encerrar(payload["jti"])
            expira = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
            await db.revoked_tokens.update_one(
                {"jti": payload["jti"]},
                {"$set": {"jti": payload["jti"], "expires_at": expira}},
                upsert=True,
            )
    response.delete_cookie(SESSION_COOKIE_NAME, path="/api", secure=COOKIE_SECURE, httponly=True, samesite="strict")
    return {"message": "Sessão encerrada"}

@auth_router.post("/reautenticar")
async def reautenticar(body: PasswordConfirm, request: Request, current_user: dict = Depends(get_current_active_user)):
    """Confirma a senha de quem está logado: libera ações sensíveis por 5 minutos nesta sessão."""
    email = current_user["email"]
    jti = getattr(request.state, "jti", None)
    if not jti:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Sessão sem identificador. Entre novamente.")
    account_key = f"conta:{email.lower()}"
    senha_sensivel_por_conta.check(account_key)
    user_doc = await db.users.find_one({"email": email}, {"_id": 0, "password_hash": 1})
    if not user_doc or not verify_password(body.password, user_doc["password_hash"]):
        senha_sensivel_por_conta.record_failure(account_key)
        await registrar("reautenticacao", request, ator=email, sucesso=False)
        # 400, não 401: o usuário está autenticado; 401 faria o frontend encerrar a sessão.
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Senha incorreta")
    senha_sensivel_por_conta.reset(account_key)
    ate = await protecao_conta.registrar_reautenticacao(jti, email)
    await registrar("reautenticacao", request, ator=email)
    return {"valida_ate": ate.isoformat()}

@auth_router.post("/redefinir-senha")
async def redefinir_senha(body: RedefinirSenha, request: Request):
    """Troca a senha com o link recebido por e-mail. Público: o link é a prova de posse do e-mail."""
    ip_key = f"ip:{client_ip(request)}"
    redefinicao_por_ip.check(ip_key)
    user_id = await protecao_conta.consumir_link(body.token)
    user_doc = await db.users.find_one({"id": user_id}, {"_id": 0, "email": 1, "is_active": 1}) if user_id else None
    if not user_doc or not user_doc.get("is_active", True):
        redefinicao_por_ip.record_failure(ip_key)
        await registrar("link_redefinicao_invalido", request, sucesso=False)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Link inválido, usado ou expirado. Peça um novo ao administrador.")
    # Senha nova encerra as sessões abertas com a senha antiga.
    await db.users.update_one({"id": user_id}, {"$set": {"password_hash": get_password_hash(body.new_password)},
                                                "$inc": {"token_version": 1}})
    login_por_conta.reset(f"conta:{user_doc['email'].lower()}")
    await registrar("senha_redefinida_por_link", request, ator=user_doc["email"], alvo=user_doc["email"])
    return {"message": "Senha redefinida. Entre com a senha nova."}

# ---------------------------------------------------------------- convite (E13)

def _erro_convite(convite: Optional[dict]) -> HTTPException:
    situacao = convites.situacao(convite) if convite else None
    detalhe = {
        convites.ACEITO: "Este convite já foi usado. Entre com o seu email e a senha que você criou.",
        convites.CANCELADO: "Este convite foi cancelado. Peça um novo ao administrador.",
        convites.EXPIRADO: "Este convite venceu. Peça ao administrador para reenviá-lo.",
    }.get(situacao, "Convite inválido. Abra o link exatamente como chegou no email ou peça um novo ao administrador.")
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detalhe)


@auth_router.post("/convite")
async def ver_convite(body: TokenConvite, request: Request):
    """O que a página de aceite mostra antes de o convidado criar a senha. Público: o link é a prova de posse do email."""
    ip_key = f"ip:{client_ip(request)}"
    convite_por_ip.check(ip_key)
    convite = await convites.pelo_token(body.token)
    if not convite or convites.situacao(convite) != convites.PENDENTE:
        convite_por_ip.record_failure(ip_key)
        if convite and convites.situacao(convite) == convites.EXPIRADO:
            await registrar("convite_expirado", request, alvo=convite["email"], sucesso=False)
        raise _erro_convite(convite)
    return {"email": convite["email"], "nome": convite["nome"], "perfil": convite["perfil"],
            "expira_em": convites.publico(convite)["expira_em"]}


@auth_router.post("/aceitar-convite")
async def aceitar_convite(body: AceitarConvite, request: Request):
    """Cria a conta com a senha escolhida pelo convidado e o perfil do convite. O 2FA é exigido no primeiro acesso."""
    ip_key = f"ip:{client_ip(request)}"
    convite_por_ip.check(ip_key)
    convite = await convites.consumir(body.token)
    if not convite:
        convite_por_ip.record_failure(ip_key)
        anterior = await convites.pelo_token(body.token)
        evento = "convite_expirado" if anterior and convites.situacao(anterior) == convites.EXPIRADO else "convite_invalido"
        await registrar(evento, request, alvo=anterior["email"] if anterior else None, sucesso=False)
        raise _erro_convite(anterior)
    if await db.users.find_one({"email": convite["email"]}, {"_id": 1}):
        await registrar("convite_invalido", request, alvo=convite["email"], sucesso=False,
                        detalhes={"motivo": "email já cadastrado"})
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Já existe uma conta com este email. Entre com ela ou fale com o administrador.")
    await db.users.insert_one({
        "id": str(uuid.uuid4()),
        "email": convite["email"],
        "name": convite["nome"],
        "role": convite["perfil"],
        "password_hash": get_password_hash(body.new_password),
        "is_active": True,
        "totp_secret": None,
        "totp_enabled": False,
        "token_version": 0,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "convite_id": convite["id"],
    })
    await registrar("convite_aceito", request, ator=convite["email"], alvo=convite["email"],
                    detalhes={"perfil": convite["perfil"], "convidado_por": convite["criado_por"]})
    return {"message": "Conta criada. Entre com o seu email e a senha nova; em seguida, configure o 2FA."}


@auth_router.post("/setup-2fa")
async def setup_2fa(user_email: str = Depends(get_current_user_email)):
    """Setup 2FA for current user"""
    user_doc = await db.users.find_one({"email": user_email}, {"_id": 0})
    if not user_doc:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")

    # Com o 2FA ativo, trocar o segredo exigiria só o token de sessão: quem roubasse a sessão tomaria o 2FA.
    # Para reconfigurar, o usuário desativa antes (o que pede a senha).
    if user_doc.get("totp_enabled"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="O 2FA já está ativo. Desative-o (com a sua senha) antes de configurar de novo."
        )

    chave = f"conta:{user_email.lower()}"
    setup_2fa_por_conta.check(chave)
    setup_2fa_por_conta.record_failure(chave)  # conta cada configuração, não só falhas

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
async def enable_2fa(body: TOTPCode, request: Request, user_email: str = Depends(get_current_user_email)):
    """Enable 2FA after verifying setup"""
    user_doc = await db.users.find_one({"email": user_email}, {"_id": 0})
    if not user_doc:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")

    if not user_doc.get("totp_secret"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Configure o 2FA primeiro"
        )

    if user_doc.get("totp_enabled"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="O 2FA já está ativo")

    account_key = f"conta:{user_email.lower()}"
    codigo_2fa_por_conta.check(account_key)
    if not verify_totp_token(user_doc["totp_secret"], body.token):
        codigo_2fa_por_conta.record_failure(account_key)
        # 400, não 401: o usuário está autenticado; 401 faria o frontend encerrar a sessão.
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Código inválido")
    codigo_2fa_por_conta.reset(account_key)

    # Enable 2FA
    await db.users.update_one(
        {"email": user_email},
        {"$set": {"totp_enabled": True}}
    )

    await registrar("2fa_ativado", request, ator=user_email, alvo=user_email)
    return {"message": "2FA habilitado com sucesso"}

@auth_router.post("/disable-2fa")
async def disable_2fa(body: DisableTwoFactor, request: Request, user_email: str = Depends(get_current_user_email)):
    """Desativa o 2FA: exige a senha e um código válido do autenticador (só a senha não basta)."""
    user_doc = await db.users.find_one({"email": user_email}, {"_id": 0})
    if not user_doc:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    if not user_doc.get("totp_enabled") or not user_doc.get("totp_secret"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="O 2FA não está ativo")

    account_key = f"conta:{user_email.lower()}"
    senha_sensivel_por_conta.check(account_key)
    codigo_2fa_por_conta.check(account_key)
    senha_ok = verify_password(body.password, user_doc["password_hash"])
    codigo_ok = verify_totp_token(user_doc["totp_secret"], body.token)
    if not (senha_ok and codigo_ok):
        # Cada fator errado conta no seu limite; a mensagem não diz qual dos dois falhou.
        if not senha_ok:
            senha_sensivel_por_conta.record_failure(account_key)
        if not codigo_ok:
            codigo_2fa_por_conta.record_failure(account_key)
        await registrar("2fa_desativacao_recusada", request, ator=user_email, alvo=user_email, sucesso=False)
        # 400, não 401: o usuário está autenticado; 401 faria o frontend encerrar a sessão.
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Senha ou código incorretos")
    senha_sensivel_por_conta.reset(account_key)
    codigo_2fa_por_conta.reset(account_key)

    # Disable 2FA
    await db.users.update_one(
        {"email": user_email},
        {"$set": {
            "totp_enabled": False,
            "totp_secret": None
        }}
    )

    await registrar("2fa_desativado", request, ator=user_email, alvo=user_email)
    return {"message": "2FA desabilitado"}

@auth_router.post("/change-password")
async def change_password(
    body: PasswordChange,
    request: Request,
    response: Response,
    user_email: str = Depends(get_current_user_email),
):
    """O próprio usuário troca a senha (pede a atual). As outras sessões abertas dele deixam de valer."""
    user_doc = await db.users.find_one({"email": user_email}, {"_id": 0})
    if not user_doc:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")

    account_key = f"conta:{user_email.lower()}"
    senha_sensivel_por_conta.check(account_key)
    if not verify_password(body.current_password, user_doc["password_hash"]):
        senha_sensivel_por_conta.record_failure(account_key)
        await registrar("senha_alterada", request, ator=user_email, alvo=user_email, sucesso=False,
                        detalhes={"motivo": "senha_atual_errada"})
        # 400, não 401: o usuário está autenticado; 401 faria o frontend encerrar a sessão.
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Senha atual incorreta")
    senha_sensivel_por_conta.reset(account_key)

    if verify_password(body.new_password, user_doc["password_hash"]):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A nova senha deve ser diferente da atual")

    await db.users.update_one(
        {"email": user_email},
        {"$set": {"password_hash": get_password_hash(body.new_password)}, "$inc": {"token_version": 1}},
    )
    # Encerra as outras sessões (token_version mudou) e mantém esta, com um token novo.
    atualizado = await db.users.find_one({"email": user_email}, {"_id": 0})
    await _abrir_sessao(response, atualizado)
    await registrar("senha_alterada", request, ator=user_email, alvo=user_email)
    return {"message": "Senha alterada. As outras sessões abertas foram encerradas."}

@auth_router.get("/me")
async def get_me(user_email: str = Depends(get_current_user_email)):
    """Get current user info"""
    user_doc = await db.users.find_one(
        {"email": user_email}, {"_id": 0, "password_hash": 0, "totp_secret": 0, "token_version": 0}
    )
    if not user_doc:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")

    user_doc["precisa_ativar_2fa"] = precisa_ativar_2fa(user_doc)
    return user_doc
