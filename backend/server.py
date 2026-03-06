from fastapi import FastAPI, APIRouter, UploadFile, File, HTTPException
from fastapi.responses import StreamingResponse
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Dict, Any
import uuid
from datetime import datetime, timezone
from emergentintegrations.llm.chat import LlmChat, UserMessage
import base64
import json
from auth_routes import auth_router
from admin_routes import admin_router
from pdf_generator import generate_threat_report_pdf

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create the main app without a prefix
app = FastAPI()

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

class ProjectScope(BaseModel):
    has_cash_flow: bool = False
    has_external_access: bool = False
    has_auth_flow: bool = False
    description: str = ""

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
    name: str
    description: str
    scope: ProjectScope
    architecture_components: List[str] = []
    integrations: List[str] = []
    data_types: List[str] = []
    data_flow_description: str = ""

# ====================
# Threat Analysis Engine
# ====================

class ThreatAnalyzer:
    def __init__(self):
        self.api_key = os.environ.get('EMERGENT_LLM_KEY')
        if not self.api_key:
            raise ValueError("EMERGENT_LLM_KEY not found in environment variables")
    
    async def analyze_project(self, project: Project) -> ThreatAnalysisResult:
        """Analyze project for security threats using GPT-5"""
        
        # Build comprehensive context
        context = self._build_analysis_context(project)
        
        # Initialize LLM Chat
        chat = LlmChat(
            api_key=self.api_key,
            session_id=f"threat-analysis-{project.id}",
            system_message="""Você é um especialista sênior em cibersegurança especializado em modelagem de ameaças para aplicações bancárias.
Você possui profunda expertise em metodologia STRIDE, OWASP Top 10 e framework MITRE ATT&CK.
Seu papel é analisar projetos e identificar ameaças de segurança, vulnerabilidades e estratégias de mitigação.
Forneça análises de segurança estruturadas, acionáveis e abrangentes SEMPRE EM PORTUGUÊS."""
        ).with_model("openai", "gpt-4o")
        
        # Create analysis prompt
        analysis_prompt = f"""Analise o seguinte projeto bancário para ameaças de segurança usando múltiplos frameworks:

{context}

Forneça uma análise abrangente de ameaças no seguinte formato JSON (TODOS OS TEXTOS DEVEM ESTAR EM PORTUGUÊS):
{{
  "critical_assets": ["lista de ativos críticos que precisam de proteção - EM PORTUGUÊS"],
  "threat_vectors": [
    {{
      "category": "Categoria STRIDE em PORTUGUÊS (Spoofing/Tampering/Repudiation/Information Disclosure/Denial of Service/Elevation of Privilege)",
      "description": "descrição detalhada da ameaça EM PORTUGUÊS",
      "likelihood": "Low/Medium/High/Critical",
      "impact": "Low/Medium/High/Critical",
      "affected_components": ["nomes dos componentes EM PORTUGUÊS"]
    }}
  ],
  "owasp_risks": [
    {{
      "risk_name": "nome do risco OWASP EM PORTUGUÊS",
      "description": "como se aplica a este projeto EM PORTUGUÊS",
      "severity": "Low/Medium/High/Critical"
    }}
  ],
  "mitre_tactics": [
    {{
      "tactic": "nome da tática MITRE ATT&CK EM PORTUGUÊS",
      "techniques": ["nomes das técnicas EM PORTUGUÊS"],
      "description": "como atacantes podem usar isso EM PORTUGUÊS"
    }}
  ],
  "pasta_analysis": [
    {{
      "stage": "Nome do estágio PASTA (1-Define Objectives/2-Define Technical Scope/3-Application Decomposition/4-Threat Analysis/5-Vulnerability Analysis/6-Attack Modeling/7-Risk & Impact Analysis)",
      "findings": "Descobertas e análises deste estágio EM PORTUGUÊS",
      "recommendations": "Recomendações específicas EM PORTUGUÊS"
    }}
  ],
  "mitigation_controls": [
    {{
      "control_type": "IAM/Encryption/Monitoring/Network Security/Input Validation/Logging",
      "description": "descrição específica do controle EM PORTUGUÊS",
      "priority": "Low/Medium/High/Critical",
      "implementation_notes": "orientação prática de implementação EM PORTUGUÊS"
    }}
  ],
  "action_plan": [
    {{
      "priority": "Critical/High/Medium/Low",
      "action": "ação específica a ser tomada EM PORTUGUÊS",
      "framework": "STRIDE/OWASP/MITRE/PASTA",
      "timeline": "Imediato/Curto Prazo/Médio Prazo/Longo Prazo",
      "responsible": "equipe ou papel responsável EM PORTUGUÊS",
      "success_criteria": "critérios para validar implementação EM PORTUGUÊS"
    }}
  ],
  "pentest_recommendation": {{
    "recommended": true/false,
    "justification": "justificativa para recomendar ou não recomendar pentest EM PORTUGUÊS",
    "pentest_type": "black-box/gray-box/white-box ou combinação",
    "scope": "escopo detalhado do pentest EM PORTUGUÊS",
    "frequency": "anual/semestral/trimestral/ad-hoc",
    "timing": "pré-produção obrigatório/pós-mudanças críticas/periódico"
  }},
  "risk_score": "Nível de risco geral: Low/Medium/High/Critical",
  "summary": "Sumário executivo dos principais achados e recomendações EM PORTUGUÊS",
  "final_recommendations": "Recomendações finais consolidadas para garantir a segurança do projeto. SEMPRE mencionar pentest se recomendado. Incluir prioridades, sequência de implementação e próximos passos essenciais EM PORTUGUÊS"
}}

IMPORTANTE: 
1. Use o Data Flow Diagram fornecido para identificar fluxos de dados críticos e pontos de entrada/saída
2. Aplique a metodologia PASTA (7 estágios) para análise estruturada
3. Gere um PLANO DE AÇÃO consolidado com as ações mais críticas priorizadas por timeline de implementação
4. As recomendações finais devem ser práticas e acionáveis, focadas em garantir que o projeto siga todas as recomendações identificadas
5. SEMPRE INCLUA RECOMENDAÇÕES DE PENTEST (Testes de Penetração) nas recomendações finais quando o projeto atender a pelo menos um destes critérios:
   - Possui acesso externo (Web/API/Mobile)
   - Manipula fluxo de dinheiro (Cash-In/Cash-Out)
   - Implementa autenticação/autorização
   - Nível de risco High ou Critical
   Especifique: tipo de pentest recomendado (black-box/gray-box/white-box), escopo, frequência, e quando deve ser realizado (pré-produção obrigatório, periódico anual/semestral)
6. Todos os textos DEVEM estar em PORTUGUÊS, exceto os valores de likelihood, impact, severity, priority, e risk_score que devem estar em inglês (Low/Medium/High/Critical)
7. Retorne APENAS JSON válido, sem formatação markdown"""
        
        try:
            # Send message and get response
            user_message = UserMessage(text=analysis_prompt)
            response = await chat.send_message(user_message)
            
            # Parse JSON response
            # Remove markdown code blocks if present
            response_text = response.strip()
            if response_text.startswith("```"):
                # Remove ```json and ``` markers
                lines = response_text.split('\n')
                response_text = '\n'.join(lines[1:-1]) if len(lines) > 2 else response_text
            
            analysis_data = json.loads(response_text)
            
            # Convert to ThreatAnalysisResult
            threat_vectors = [
                ThreatVector(**tv) for tv in analysis_data.get('threat_vectors', [])
            ]
            
            mitigation_controls = [
                MitigationControl(**mc) for mc in analysis_data.get('mitigation_controls', [])
            ]
            
            action_plan = [
                ActionPlan(**ap) for ap in analysis_data.get('action_plan', [])
            ]
            
            pentest_rec = None
            if analysis_data.get('pentest_recommendation'):
                pentest_rec = PentestRecommendation(**analysis_data['pentest_recommendation'])
            
            result = ThreatAnalysisResult(
                critical_assets=analysis_data.get('critical_assets', []),
                threat_vectors=threat_vectors,
                owasp_risks=analysis_data.get('owasp_risks', []),
                mitre_tactics=analysis_data.get('mitre_tactics', []),
                pasta_analysis=analysis_data.get('pasta_analysis', []),
                mitigation_controls=mitigation_controls,
                action_plan=action_plan,
                pentest_recommendation=pentest_rec,
                risk_score=analysis_data.get('risk_score', 'Unknown'),
                summary=analysis_data.get('summary', ''),
                final_recommendations=analysis_data.get('final_recommendations', '')
            )
            
            return result
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse LLM response as JSON: {e}")
            logger.error(f"Response was: {response}")
            raise HTTPException(status_code=500, detail="Failed to parse threat analysis response")
        except Exception as e:
            logger.error(f"Error during threat analysis: {e}")
            raise HTTPException(status_code=500, detail=f"Threat analysis failed: {str(e)}")
    
    def _build_analysis_context(self, project: Project) -> str:
        """Build comprehensive context for LLM analysis"""
        
        scope_details = []
        if project.scope.has_cash_flow:
            scope_details.append("- Handles cash-in/cash-out transactions")
        if project.scope.has_external_access:
            scope_details.append("- Has external-facing applications (Web/API/Mobile/Network)")
        if project.scope.has_auth_flow:
            scope_details.append("- Implements authentication/authorization flows")
        
        context = f"""Project Name: {project.name}

Description: {project.description}

Scope:
{chr(10).join(scope_details)}
Additional Context: {project.scope.description}

Architecture Components:
{chr(10).join([f"- {comp}" for comp in project.architecture_components])}

Integrations:
{chr(10).join([f"- {integ}" for integ in project.integrations])}

Data Types Handled:
{chr(10).join([f"- {dt}" for dt in project.data_types])}

Data Flow Diagram Description:
{project.data_flow_description if project.data_flow_description else "Não fornecido"}
"""
        
        return context

# Initialize analyzer
threat_analyzer = ThreatAnalyzer()

# ====================
# Routes
# ====================

@api_router.get("/")
async def root():
    return {"message": "Sistema de Modelagem de Ameaças - Banco BMG"}

@api_router.post("/projects", response_model=Project)
async def create_project(input: ProjectCreate):
    """Create a new project for threat analysis"""
    project_dict = input.model_dump()
    project_obj = Project(**project_dict)
    
    # Convert to dict and serialize datetime to ISO string for MongoDB
    doc = project_obj.model_dump()
    doc['created_at'] = doc['created_at'].isoformat()
    doc['updated_at'] = doc['updated_at'].isoformat()
    
    # Handle nested Pydantic models
    doc['scope'] = dict(doc['scope'])
    
    _ = await db.projects.insert_one(doc)
    return project_obj

@api_router.get("/projects", response_model=List[Project])
async def get_projects():
    """Get all projects"""
    projects = await db.projects.find({}, {"_id": 0}).to_list(1000)
    
    # Convert ISO string timestamps back to datetime objects
    for project in projects:
        if isinstance(project.get('created_at'), str):
            project['created_at'] = datetime.fromisoformat(project['created_at'])
        if isinstance(project.get('updated_at'), str):
            project['updated_at'] = datetime.fromisoformat(project['updated_at'])
    
    return projects

@api_router.get("/projects/{project_id}", response_model=Project)
async def get_project(project_id: str):
    """Get a specific project by ID"""
    project = await db.projects.find_one({"id": project_id}, {"_id": 0})
    
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    # Convert ISO string timestamps
    if isinstance(project.get('created_at'), str):
        project['created_at'] = datetime.fromisoformat(project['created_at'])
    if isinstance(project.get('updated_at'), str):
        project['updated_at'] = datetime.fromisoformat(project['updated_at'])
    
    return project

@api_router.post("/projects/{project_id}/analyze")
async def analyze_project(project_id: str):
    """Trigger threat analysis for a project"""
    # Get project
    project_doc = await db.projects.find_one({"id": project_id}, {"_id": 0})
    if not project_doc:
        raise HTTPException(status_code=404, detail="Project not found")
    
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
        logger.error(f"Analysis failed for project {project_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}")

@api_router.post("/upload-diagram")
async def upload_diagram(file: UploadFile = File(...)):
    """Upload architecture diagram"""
    # Read file content
    contents = await file.read()
    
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
async def delete_project(project_id: str):
    """Delete a project"""
    result = await db.projects.delete_one({"id": project_id})
    
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Project not found")
    
    return {"message": "Project deleted successfully"}

@api_router.get("/projects/{project_id}/download-pdf")
async def download_pdf(project_id: str):
    """Download project analysis as PDF"""
    logger.info(f"PDF download requested for project: {project_id}")
    
    # Get project
    project_doc = await db.projects.find_one({"id": project_id}, {"_id": 0})
    if not project_doc:
        logger.error(f"Project not found: {project_id}")
        raise HTTPException(status_code=404, detail="Project not found")
    
    if not project_doc.get('analysis'):
        logger.error(f"Project has no analysis: {project_id}")
        raise HTTPException(status_code=400, detail="Project analysis not completed yet")
    
    # Generate PDF
    try:
        logger.info(f"Generating PDF for: {project_doc['name']}")
        pdf_buffer = generate_threat_report_pdf(project_doc)
        pdf_size = pdf_buffer.getbuffer().nbytes
        logger.info(f"PDF generated successfully. Size: {pdf_size} bytes")
        
        filename = f"laudo_ameacas_{project_doc['name'].replace(' ', '_')}.pdf"
        
        # Return as streaming response
        return StreamingResponse(
            pdf_buffer,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f"attachment; filename={filename}",
                "Content-Type": "application/pdf",
                "Access-Control-Expose-Headers": "Content-Disposition"
            }
        )
    except Exception as e:
        logger.error(f"Error generating PDF: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error generating PDF: {str(e)}")

# Include the routers in the main app
app.include_router(api_router)
app.include_router(auth_router, prefix="/api")
app.include_router(admin_router, prefix="/api")

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()