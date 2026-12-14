from fastapi import FastAPI, APIRouter, UploadFile, File, HTTPException, Depends, Request
from fastapi.responses import StreamingResponse, JSONResponse
import re
import unicodedata
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict, StringConstraints
from typing import Annotated, List, Optional, Dict, Any
import uuid
from datetime import datetime, timezone
import base64
from auth_routes import auth_router, get_current_active_user
from admin_routes import admin_router
from pdf_generator import generate_threat_report_pdf
import auditoria
from auditoria import registrar

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# ENVIRONMENT=production desliga a documentação interativa (/docs, /redoc, /openapi.json):
# em produção ela entregaria o mapa completo da API a qualquer visitante.
IS_PRODUCTION = os.environ.get("ENVIRONMENT", "development").strip().lower() == "production"

# Create the main app without a prefix
app = FastAPI(
    docs_url=None if IS_PRODUCTION else "/docs",
    redoc_url=None if IS_PRODUCTION else "/redoc",
    openapi_url=None if IS_PRODUCTION else "/openapi.json",
)

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# ====================
# Models
# ====================

# Limites de tamanho das entradas do usuário: texto sem limite permite encher o banco e travar a análise e o PDF.
TextoCurto = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
TextoLongo = Annotated[str, StringConstraints(max_length=5000)]
ItensDaLista = Annotated[List[TextoCurto], Field(max_length=50)]

class ProjectScope(BaseModel):
    has_cash_flow: bool = False
    has_external_access: bool = False
    has_auth_flow: bool = False
    description: TextoLongo = ""

class ProjectInput(BaseModel):
    name: str
    description: str
    scope: ProjectScope
    architecture_components: List[str] = []
    integrations: List[str] = []
    data_types: List[str] = []

class ThreatVector(BaseModel):
    category: str  # STRIDE: Spoofing, Tampering, Repudiation, Information Disclosure, DoS, Elevation of Privilege
    description: str
    likelihood: str  # Low, Medium, High, Critical
    impact: str  # Low, Medium, High, Critical
    affected_components: List[str]

class MitigationControl(BaseModel):
    control_type: str  # IAM, Encryption, Monitoring, Network Security, etc.
    description: str
    priority: str  # Low, Medium, High, Critical
    implementation_notes: str

class ActionPlan(BaseModel):
    priority: str  # Critical, High, Medium, Low
    action: str
    framework: str  # STRIDE, OWASP, MITRE, PASTA
    timeline: str  # Immediate, Short-term, Medium-term, Long-term
    responsible: str
    success_criteria: str

class PentestRecommendation(BaseModel):
    recommended: bool
    justification: str
    pentest_type: str = ""  # black-box, gray-box, white-box
    scope: str = ""
    frequency: str = ""  # anual, semestral, trimestral
    timing: str = ""  # pré-produção, pós-mudanças, periódico

class ThreatAnalysisResult(BaseModel):
    critical_assets: List[str]
    threat_vectors: List[ThreatVector]
    owasp_risks: List[Dict[str, Any]]
    mitre_tactics: List[Dict[str, Any]]
    pasta_analysis: List[Dict[str, Any]] = []
    mitigation_controls: List[MitigationControl]
    action_plan: List[ActionPlan] = []
    pentest_recommendation: Optional[PentestRecommendation] = None
    risk_score: str
    summary: str
    final_recommendations: str = ""

class Project(BaseModel):
    model_config = ConfigDict(extra="ignore")
    
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    owner_id: Optional[str] = None
    name: str
    description: str
    scope: ProjectScope
    architecture_components: List[str]
    integrations: List[str]
    data_types: List[str]
    data_flow_description: str = ""
    diagram_url: Optional[str] = None
    analysis: Optional[ThreatAnalysisResult] = None
    status: str = "pending"  # pending, analyzing, completed, failed
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ProjectCreate(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    description: TextoLongo
    scope: ProjectScope
    architecture_components: ItensDaLista = []
    integrations: ItensDaLista = []
    data_types: ItensDaLista = []
    data_flow_description: Annotated[str, StringConstraints(max_length=10000)] = ""

# ====================
# Threat Analysis Engine
# ====================

class ThreatAnalyzer:
    """Local rule-based threat analysis engine (STRIDE, OWASP, MITRE ATT&CK, PASTA)."""

    async def analyze_project(self, project: Project) -> ThreatAnalysisResult:
        """Analyze project for security threats locally without external LLM API calls."""
        components = project.architecture_components or ["Aplicação Principal"]
        integrations = project.integrations or []
        data_types = project.data_types or ["Dados operacionais"]

        critical_assets = list(dict.fromkeys(data_types + components[:3]))

        threat_vectors: List[ThreatVector] = []
        owasp_risks: List[Dict[str, Any]] = []
        mitre_tactics: List[Dict[str, Any]] = []
        mitigation_controls: List[MitigationControl] = []
        action_plan: List[ActionPlan] = []

        risk_points = 0

        if project.scope.has_auth_flow:
            risk_points += 2
            threat_vectors.append(ThreatVector(
                category="Spoofing",
                description="Tentativa de falsificação de identidade ou comprometimento de credenciais nos fluxos de autenticação e sessão.",
                likelihood="High",
                impact="Critical",
                affected_components=components[:2]
            ))
            threat_vectors.append(ThreatVector(
                category="Elevation of Privilege",
                description="Escalada de privilégios por falhas de validação de autorização (RBAC/ABAC) ou manipulação de tokens.",
                likelihood="Medium",
                impact="Critical",
                affected_components=components[:2]
            ))
            owasp_risks.append({
                "risk_name": "A01:2021 - Broken Access Control",
                "description": "Falhas na verificação de permissões podem permitir acesso indevido a recursos ou contas de terceiros.",
                "severity": "Critical"
            })
            owasp_risks.append({
                "risk_name": "A07:2021 - Identification and Authentication Failures",
                "description": "Ataques de força bruta, credential stuffing ou gestão inadequada de sessões no fluxo de autenticação.",
                "severity": "High"
            })
            mitre_tactics.append({
                "tactic": "Credential Access",
                "techniques": ["Brute Force (T1110)", "Steal Application Access Token (T1528)"],
                "description": "Atacantes podem tentar comprometer credenciais ou sequestrar tokens de sessão válidos."
            })
            mitigation_controls.append(MitigationControl(
                control_type="IAM",
                description="Aplicar MFA/2FA obrigatório, rotação de tokens JWT com curta expiração e controle de acesso baseado em papéis (RBAC).",
                priority="Critical",
                implementation_notes="Validar permissões no servidor em todos os endpoints protegidos e limitar tentativas de login."
            ))
            action_plan.append(ActionPlan(
                priority="Critical",
                action="Implementar MFA, bloqueio contra força bruta e revisão completa de autorização em todos os endpoints.",
                framework="OWASP",
                timeline="Imediato",
                responsible="Equipe de Backend e Segurança",
                success_criteria="100% dos endpoints validam autorização e logins possuem rate limiting e 2FA."
            ))

        if project.scope.has_cash_flow:
            risk_points += 3
            threat_vectors.append(ThreatVector(
                category="Tampering",
                description="Adulteração de valores, destinatários ou parâmetros em transações financeiras (Cash-In/Cash-Out).",
                likelihood="High",
                impact="Critical",
                affected_components=components
            ))
            threat_vectors.append(ThreatVector(
                category="Repudiation",
                description="Contestação de operações financeiras por ausência de trilhas de auditoria íntegras e imutáveis.",
                likelihood="Medium",
                impact="High",
                affected_components=components[:2]
            ))
            owasp_risks.append({
                "risk_name": "A04:2021 - Insecure Design",
                "description": "Falhas de lógica de negócio em fluxos financeiros (race conditions, replay de transações, limites ausentes).",
                "severity": "Critical"
            })
            mitre_tactics.append({
                "tactic": "Impact",
                "techniques": ["Data Manipulation (T1565)", "Financial Theft"],
                "description": "Manipulação de transações em trânsito ou em repouso para desvio financeiro."
            })
            mitigation_controls.append(MitigationControl(
                control_type="Logging",
                description="Manter trilha de auditoria imutável com idempotência e assinatura das transações financeiras.",
                priority="Critical",
                implementation_notes="Utilizar chaves de idempotência, reconciliação automatizada e logs centralizados em SIEM."
            ))
            action_plan.append(ActionPlan(
                priority="Critical",
                action="Garantir idempotência, dupla validação de regras financeiras e auditoria imutável de transações.",
                framework="STRIDE",
                timeline="Imediato",
                responsible="Equipe de Engenharia Financeira e AppSec",
                success_criteria="Testes de replay e concorrência bloqueados e logs auditáveis integrados ao SIEM."
            ))

        if project.scope.has_external_access:
            risk_points += 2
            threat_vectors.append(ThreatVector(
                category="Denial of Service",
                description="Indisponibilidade de APIs ou interfaces expostas externamente por abuso de requisições ou ataques volumétricos.",
                likelihood="High",
                impact="High",
                affected_components=components[:2]
            ))
            threat_vectors.append(ThreatVector(
                category="Information Disclosure",
                description="Exposição indevida de dados sensíveis em APIs externas, mensagens de erro detalhadas ou tráfego mal protegido.",
                likelihood="Medium",
                impact="High",
                affected_components=components
            ))
            owasp_risks.append({
                "risk_name": "A03:2021 - Injection",
                "description": "Entrada não sanitizada em interfaces externas pode permitir injeção de comandos ou consultas no banco.",
                "severity": "High"
            })
            mitre_tactics.append({
                "tactic": "Initial Access",
                "techniques": ["Exploit Public-Facing Application (T1190)"],
                "description": "Exploração de vulnerabilidades em endpoints expostos à internet para obter acesso inicial."
            })
            mitigation_controls.append(MitigationControl(
                control_type="Network Security",
                description="Proteger endpoints externos com WAF, rate limiting, TLS 1.3 e validação estrita de entrada.",
                priority="High",
                implementation_notes="Configurar políticas de CORS restritivas, cabeçalhos de segurança HTTP e proteção contra DDoS."
            ))
            action_plan.append(ActionPlan(
                priority="High",
                action="Configurar WAF, rate limiting e validação rigorosa de schemas em todos os pontos de entrada externos.",
                framework="MITRE",
                timeline="Curto Prazo",
                responsible="Equipe de Infraestrutura e DevSecOps",
                success_criteria="WAF ativo em modo bloqueio e rate limiting validado em testes de carga."
            ))

        # Baseline threats and controls applicable to every project
        threat_vectors.append(ThreatVector(
            category="Information Disclosure",
            description=f"Vazamento de dados sensíveis ({', '.join(data_types[:3])}) em armazenamento, logs ou integrações.",
            likelihood="Medium",
            impact="High",
            affected_components=components
        ))
        if integrations:
            owasp_risks.append({
                "risk_name": "A08:2021 - Software and Data Integrity Failures",
                "description": f"Riscos de integridade e confiança nas integrações externas: {', '.join(integrations[:4])}.",
                "severity": "Medium"
            })
        owasp_risks.append({
            "risk_name": "A02:2021 - Cryptographic Failures",
            "description": "Proteção insuficiente de dados sensíveis em trânsito ou em repouso.",
            "severity": "High"
        })
        mitre_tactics.append({
            "tactic": "Collection",
            "techniques": ["Data from Information Repositories (T1213)"],
            "description": "Coleta não autorizada de informações confidenciais em bancos de dados ou repositórios internos."
        })
        mitigation_controls.append(MitigationControl(
            control_type="Encryption",
            description="Criptografar dados sensíveis em trânsito (TLS 1.2+/1.3) e em repouso (AES-256) com gestão segura de chaves.",
            priority="High",
            implementation_notes="Armazenar segredos em cofre (Vault/KMS) e nunca versionar credenciais no código."
        ))
        action_plan.append(ActionPlan(
            priority="Medium",
            action="Revisar criptografia em repouso/trânsito, mascaramento de dados em logs e gestão de segredos.",
            framework="PASTA",
            timeline="Curto Prazo",
            responsible="Equipe de Arquitetura e Segurança",
            success_criteria="Segredos migrados para cofre e varredura SAST/Secrets sem apontamentos críticos."
        ))

        if risk_points >= 5:
            risk_score = "Critical"
        elif risk_points >= 3:
            risk_score = "High"
        elif risk_points >= 1:
            risk_score = "Medium"
        else:
            risk_score = "Low"

        pasta_analysis = [
            {
                "stage": "1-Define Objectives",
                "findings": f"Projeto '{project.name}' avaliado quanto à proteção de confidencialidade, integridade e disponibilidade.",
                "recommendations": "Alinhar requisitos de conformidade (LGPD, normas bancárias) aos objetivos de negócio."
            },
            {
                "stage": "2-Define Technical Scope",
                "findings": f"Componentes mapeados: {', '.join(components)}. Integrações: {', '.join(integrations) if integrations else 'Nenhuma informada'}.",
                "recommendations": "Manter inventário atualizado de ativos, APIs e dependências de terceiros."
            },
            {
                "stage": "3-Application Decomposition",
                "findings": f"Fluxo de dados considerado: {project.data_flow_description or 'Descrição de fluxo não detalhada.'}",
                "recommendations": "Documentar fronteiras de confiança (trust boundaries) entre cada componente."
            },
            {
                "stage": "4-Threat Analysis",
                "findings": f"Foram identificados {len(threat_vectors)} vetores principais de ameaça com base no escopo informado.",
                "recommendations": "Revisar continuamente novas ameaças quando houver mudanças de arquitetura."
            },
            {
                "stage": "5-Vulnerability Analysis",
                "findings": f"Mapeados {len(owasp_risks)} riscos OWASP prioritários para o perfil da aplicação.",
                "recommendations": "Integrar SAST, DAST e análise de dependências (SCA) no pipeline CI/CD."
            },
            {
                "stage": "6-Attack Modeling",
                "findings": f"Táticas MITRE ATT&CK mapeadas: {', '.join(t['tactic'] for t in mitre_tactics)}.",
                "recommendations": "Executar exercícios de simulação de ataque e testes de intrusão focados nos fluxos críticos."
            },
            {
                "stage": "7-Risk & Impact Analysis",
                "findings": f"Classificação geral de risco calculada como {risk_score}.",
                "recommendations": "Priorizar os controles críticos antes da entrada em produção."
            }
        ]

        needs_pentest = (
            project.scope.has_external_access
            or project.scope.has_cash_flow
            or project.scope.has_auth_flow
            or risk_score in ("High", "Critical")
        )
        pentest_rec = PentestRecommendation(
            recommended=needs_pentest,
            justification=(
                "Recomendado devido à exposição externa, manipulação de transações financeiras, fluxos de autenticação ou nível de risco elevado."
                if needs_pentest
                else "Escopo de baixo risco sem exposição externa, autenticação ou fluxo financeiro crítico."
            ),
            pentest_type="gray-box" if needs_pentest else "N/A",
            scope=f"APIs, fluxos de autenticação, lógica de negócio e componentes: {', '.join(components[:4])}." if needs_pentest else "",
            frequency="semestral" if risk_score == "Critical" else ("anual" if needs_pentest else "ad-hoc"),
            timing="pré-produção obrigatório" if needs_pentest else "pós-mudanças críticas"
        )

        summary = (
            f"Análise local concluída para o projeto '{project.name}' com nível de risco geral {risk_score}. "
            f"Foram identificados {len(threat_vectors)} vetores de ameaça STRIDE, {len(owasp_risks)} riscos OWASP "
            f"e {len(mitigation_controls)} controles de mitigação recomendados."
        )

        final_recommendations = (
            "1. Priorize a implementação imediata dos controles marcados como Critical e High no Plano de Ação. "
            "2. Garanta validação de segurança contínua no pipeline (SAST/SCA/DAST) e gestão centralizada de segredos. "
            + (
                f"3. Realize pentest ({pentest_rec.pentest_type}, frequência {pentest_rec.frequency}) em caráter {pentest_rec.timing} antes da liberação em produção."
                if needs_pentest
                else "3. Reavalie a necessidade de pentest caso o projeto passe a expor APIs externas ou manipular dados financeiros."
            )
        )

        return ThreatAnalysisResult(
            critical_assets=critical_assets,
            threat_vectors=threat_vectors,
            owasp_risks=owasp_risks,
            mitre_tactics=mitre_tactics,
            pasta_analysis=pasta_analysis,
            mitigation_controls=mitigation_controls,
            action_plan=action_plan,
            pentest_recommendation=pentest_rec,
            risk_score=risk_score,
            summary=summary,
            final_recommendations=final_recommendations
        )

# Initialize analyzer
threat_analyzer = ThreatAnalyzer()

# ====================
# Routes
# ====================

@api_router.get("/")
async def root():
    return {"message": "Sistema de Modelagem de Ameaças - Banco BMG"}

MAX_UPLOAD_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_DIAGRAM_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".svg", ".pdf"}

async def _get_authorized_project(project_id: str, current_user: dict) -> dict:
    """Fetch a project and enforce ownership unless the caller is an admin."""
    project = await db.projects.find_one({"id": project_id}, {"_id": 0})
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if current_user.get("role") != "admin" and project.get("owner_id") != current_user["id"]:
        raise HTTPException(status_code=403, detail="Acesso negado a este projeto")
    return project

@api_router.post("/projects", response_model=Project)
async def create_project(input: ProjectCreate, request: Request, current_user: dict = Depends(get_current_active_user)):
    """Create a new project for threat analysis"""
    project_dict = input.model_dump()
    project_dict["owner_id"] = current_user["id"]
    project_obj = Project(**project_dict)
    
    # Convert to dict and serialize datetime to ISO string for MongoDB
    doc = project_obj.model_dump()
    doc['created_at'] = doc['created_at'].isoformat()
    doc['updated_at'] = doc['updated_at'].isoformat()
    
    # Handle nested Pydantic models
    doc['scope'] = dict(doc['scope'])
    
    _ = await db.projects.insert_one(doc)
    await registrar("projeto_criado", request, ator=current_user["email"], alvo=project_obj.id)
    return project_obj

@api_router.get("/projects", response_model=List[Project])
async def get_projects(current_user: dict = Depends(get_current_active_user)):
    """Get projects owned by the user (or all for admin)"""
    query = {} if current_user.get("role") == "admin" else {"owner_id": current_user["id"]}
    projects = await db.projects.find(query, {"_id": 0}).to_list(1000)
    
    # Convert ISO string timestamps back to datetime objects
    for project in projects:
        if isinstance(project.get('created_at'), str):
            project['created_at'] = datetime.fromisoformat(project['created_at'])
        if isinstance(project.get('updated_at'), str):
            project['updated_at'] = datetime.fromisoformat(project['updated_at'])
    
    return projects

@api_router.get("/projects/{project_id}", response_model=Project)
async def get_project(project_id: str, current_user: dict = Depends(get_current_active_user)):
    """Get a specific project by ID"""
    project = await _get_authorized_project(project_id, current_user)
    
    # Convert ISO string timestamps
    if isinstance(project.get('created_at'), str):
        project['created_at'] = datetime.fromisoformat(project['created_at'])
    if isinstance(project.get('updated_at'), str):
        project['updated_at'] = datetime.fromisoformat(project['updated_at'])
    
    return project

@api_router.post("/projects/{project_id}/analyze")
async def analyze_project(project_id: str, current_user: dict = Depends(get_current_active_user)):
    """Trigger threat analysis for a project"""
    project_doc = await _get_authorized_project(project_id, current_user)
    
    # Convert to Project model
    if isinstance(project_doc.get('created_at'), str):
        project_doc['created_at'] = datetime.fromisoformat(project_doc['created_at'])
    if isinstance(project_doc.get('updated_at'), str):
        project_doc['updated_at'] = datetime.fromisoformat(project_doc['updated_at'])
    
    project = Project(**project_doc)
    
    # Update status to analyzing
    await db.projects.update_one(
        {"id": project_id},
        {"$set": {"status": "analyzing", "updated_at": datetime.now(timezone.utc).isoformat()}}
    )
    
    try:
        # Perform analysis
        analysis_result = await threat_analyzer.analyze_project(project)
        
        # Update project with analysis results
        await db.projects.update_one(
            {"id": project_id},
            {
                "$set": {
                    "analysis": analysis_result.model_dump(),
                    "status": "completed",
                    "updated_at": datetime.now(timezone.utc).isoformat()
                }
            }
        )
        
        return {"status": "success", "message": "Analysis completed", "analysis": analysis_result}
        
    except Exception as e:
        # Update status to failed
        await db.projects.update_one(
            {"id": project_id},
            {
                "$set": {
                    "status": "failed",
                    "updated_at": datetime.now(timezone.utc).isoformat()
                }
            }
        )
        logger.exception(f"Analysis failed for project {project_id}")
        raise HTTPException(status_code=500, detail="Não foi possível concluir a análise. Tente novamente.")

@api_router.post("/upload-diagram")
async def upload_diagram(file: UploadFile = File(...), current_user: dict = Depends(get_current_active_user)):
    """Upload architecture diagram"""
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_DIAGRAM_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Formato de arquivo não permitido")

    contents = await file.read(MAX_UPLOAD_SIZE_BYTES + 1)
    if len(contents) > MAX_UPLOAD_SIZE_BYTES:
        raise HTTPException(status_code=413, detail="Arquivo excede o limite máximo de 10 MB")
    
    # For MVP, we'll store as base64 in memory
    # In production, upload to S3 or similar
    file_data = base64.b64encode(contents).decode('utf-8')
    
    return {
        "filename": file.filename,
        "size": len(contents),
        "data": file_data,
        "message": "File uploaded successfully"
    }

@api_router.delete("/projects/{project_id}")
async def delete_project(project_id: str, request: Request, current_user: dict = Depends(get_current_active_user)):
    """Delete a project"""
    await _get_authorized_project(project_id, current_user)
    result = await db.projects.delete_one({"id": project_id})
    
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Project not found")

    await registrar("projeto_excluido", request, ator=current_user["email"], alvo=project_id)
    return {"message": "Project deleted successfully"}

def _nome_de_arquivo_seguro(nome: str) -> str:
    """Só letras, números, hífen e sublinhado: o nome vai num cabeçalho HTTP e não pode quebrá-lo."""
    ascii_ = unicodedata.normalize("NFKD", nome or "").encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^A-Za-z0-9_-]+", "_", ascii_).strip("_")[:80] or "projeto"

@api_router.get("/projects/{project_id}/download-pdf")
async def download_pdf(project_id: str, request: Request, current_user: dict = Depends(get_current_active_user)):
    """Download project analysis as PDF"""
    logger.info(f"PDF download requested for project: {project_id}")
    
    project_doc = await _get_authorized_project(project_id, current_user)
    
    if not project_doc.get('analysis'):
        logger.error(f"Project has no analysis: {project_id}")
        raise HTTPException(status_code=400, detail="Project analysis not completed yet")
    
    # Generate PDF
    try:
        logger.info(f"Generating PDF for: {project_doc['name']}")
        pdf_buffer = generate_threat_report_pdf(project_doc)
        pdf_size = pdf_buffer.getbuffer().nbytes
        logger.info(f"PDF generated successfully. Size: {pdf_size} bytes")
        
        await registrar("laudo_baixado", request, ator=current_user["email"], alvo=project_id)
        filename = f"laudo_ameacas_{_nome_de_arquivo_seguro(project_doc['name'])}.pdf"
        
        # Return as streaming response
        return StreamingResponse(
            pdf_buffer,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Content-Type": "application/pdf",
                "Access-Control-Expose-Headers": "Content-Disposition"
            }
        )
    except Exception as e:
        logger.exception(f"Error generating PDF for project {project_id}")
        raise HTTPException(status_code=500, detail="Não foi possível gerar o PDF. Tente novamente.")

# Include the routers in the main app
app.include_router(api_router)
app.include_router(auth_router, prefix="/api")
app.include_router(admin_router, prefix="/api")

@app.exception_handler(Exception)
async def erro_inesperado(request: Request, exc: Exception):
    """Erro não tratado: detalhe só no log do servidor; o cliente recebe uma mensagem genérica."""
    logger.exception(f"Erro não tratado em {request.method} {request.url.path}")
    return JSONResponse(status_code=500, content={"detail": "Erro interno. Tente novamente mais tarde."})

@app.middleware("http")
async def cabecalhos_de_seguranca(request: Request, call_next):
    """Cabeçalhos de segurança em toda resposta da API (o proxy de produção adiciona os da página)."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Cache-Control", "no-store")
    if not request.url.path.startswith(("/docs", "/redoc")):
        # A API só devolve JSON e PDF: nada nela precisa carregar script, estilo ou ser embutido.
        response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
    if IS_PRODUCTION:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response

@app.on_event("startup")
async def criar_indices():
    # Tokens revogados no logout somem sozinhos quando expiram (índice TTL).
    await db.revoked_tokens.create_index("jti", unique=True)
    await db.revoked_tokens.create_index("expires_at", expireAfterSeconds=0)
    await auditoria.criar_indices()
    await _emails_em_minusculas()
    try:
        await db.users.create_index("email", unique=True)
    except Exception:
        logger.warning("Índice único de email não criado: há emails repetidos na coleção users")

async def _emails_em_minusculas():
    """Contas antigas podem ter email com maiúsculas; o login agora procura sempre em minúsculas."""
    async for u in db.users.find({"email": {"$regex": "[A-Z]"}}, {"_id": 0, "id": 1, "email": 1}):
        minusculo = u["email"].lower()
        if await db.users.find_one({"email": minusculo}, {"_id": 1}):
            logger.warning(f"Email {u['email']} não convertido: já existe a conta {minusculo}. Resolva manualmente.")
            continue
        await db.users.update_one({"id": u["id"]}, {"$set": {"email": minusculo}})
        logger.info(f"Email convertido para minúsculas: {minusculo}")

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', 'http://localhost:3000,http://127.0.0.1:3000').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()