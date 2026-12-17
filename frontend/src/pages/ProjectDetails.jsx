import { useState, useEffect, useRef } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion';
import { ArrowLeft, Shield, AlertTriangle, PlayCircle, Loader2, ShieldAlert, Lock, Eye, Database, CheckCircle, Printer, Download } from 'lucide-react';
import { toast } from 'sonner';
import PrintReport from '@/components/PrintReport';
import RevisaoAnalise, { OrigemItem, criarRemoverItem } from '@/components/RevisaoAnalise';
import { mensagemDeErro } from '../lib/erro';

const BACKEND_URL = import.meta.env.REACT_APP_BACKEND_URL || '';
const API = `${BACKEND_URL}/api`;

const ProjectDetails = () => {
  const { id } = useParams();
  const navigate = useNavigate();
  const [project, setProject] = useState(null);
  const [loading, setLoading] = useState(true);
  const [analyzing, setAnalyzing] = useState(false);
  // E16: a análise roda em segundo plano; o status anterior diz quando ela acabou de terminar.
  const statusAnterior = useRef(null);

  useEffect(() => {
    statusAnterior.current = null;
    fetchProject();
  }, [id]);

  useEffect(() => {
    if (project?.status !== 'analyzing') return undefined;
    const interval = setInterval(fetchProject, 3000);
    return () => clearInterval(interval);
  }, [id, project?.status]);

  const fetchProject = async () => {
    try {
      const response = await axios.get(`${API}/projects/${id}`);
      const novo = response.data;
      if (statusAnterior.current === 'analyzing' && novo.status === 'completed') {
        toast.success('Análise gerada como rascunho: revise e aprove');
      } else if (statusAnterior.current === 'analyzing' && novo.status === 'failed') {
        toast.error(novo.analise_erro || 'Não foi possível concluir a análise. Tente novamente.');
      }
      statusAnterior.current = novo.status;
      setProject(novo);
    } catch (error) {
      console.error('Error fetching project:', error);
      toast.error('Erro ao carregar projeto');
    } finally {
      setLoading(false);
    }
  };

  const handleAnalyze = async () => {
    if (project?.analysis && !window.confirm(
      project.analise_status === 'aprovada'
        ? 'Gerar uma nova análise? A aprovada vai para o histórico e a nova nasce como rascunho.'
        : 'Gerar uma nova análise? O rascunho atual será substituído.')) return;
    try {
      setAnalyzing(true);
      await axios.post(`${API}/projects/${id}/analyze`);
      toast.info('Análise iniciada. Ela continua mesmo se você sair desta página.');
      await fetchProject();
    } catch (error) {
      console.error('Error starting analysis:', error);
      toast.error(mensagemDeErro(error, 'Erro ao iniciar análise'));
      await fetchProject();
    } finally {
      setAnalyzing(false);
    }
  };

  const emRascunho = project?.analise_status === 'rascunho';
  const removerItem = criarRemoverItem(id, () => fetchProject());

  const handlePrint = () => {
    window.print();
  };

  const handleDownloadPDF = async () => {
    try {
      toast.info('Gerando PDF...');
      
      const response = await axios.get(`${API}/projects/${id}/download-pdf`, {
        responseType: 'blob',
        timeout: 30000 // 30 seconds timeout
      });
      
      // Verify blob size
      if (response.data.size === 0) {
        throw new Error('PDF vazio recebido');
      }
      
      // Create blob URL
      const blob = new Blob([response.data], { type: 'application/pdf' });
      const url = window.URL.createObjectURL(blob);
      
      // Create and trigger download
      const link = document.createElement('a');
      link.href = url;
      link.download = `laudo_ameacas_${project.name.replace(/\s+/g, '_')}.pdf`;
      link.style.display = 'none';
      
      document.body.appendChild(link);
      link.click();
      
      // Cleanup
      setTimeout(() => {
        document.body.removeChild(link);
        window.URL.revokeObjectURL(url);
      }, 100);
      
      toast.success('PDF baixado com sucesso!');
    } catch (error) {
      console.error('Error downloading PDF:', error);
      
      if (error.response) {
        toast.error(`Erro ao baixar PDF: ${error.response.status}`);
      } else if (error.request) {
        toast.error('Erro de conexão ao baixar PDF');
      } else {
        toast.error(`Erro ao baixar PDF: ${error.message}`);
      }
    }
  };

  const getRiskColor = (level) => {
    const l = level?.toLowerCase() || '';
    if (l.includes('critical')) return '#991B1B';
    if (l.includes('high')) return '#C2410C';
    if (l.includes('medium')) return '#92400E';
    return '#065F46';
  };

  const getStrideIcon = (category) => {
    if (category.includes('Spoofing')) return <Shield className="w-5 h-5" />;
    if (category.includes('Tampering')) return <AlertTriangle className="w-5 h-5" />;
    if (category.includes('Repudiation')) return <Eye className="w-5 h-5" />;
    if (category.includes('Information')) return <Database className="w-5 h-5" />;
    if (category.includes('Denial')) return <ShieldAlert className="w-5 h-5" />;
    if (category.includes('Elevation')) return <Lock className="w-5 h-5" />;
    return <AlertTriangle className="w-5 h-5" />;
  };

  if (loading) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', minHeight: '100vh' }}>
        <Loader2 className="w-12 h-12 animate-spin" style={{ color: 'var(--bmg-primary)' }} />
      </div>
    );
  }

  if (!project) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', minHeight: '100vh' }}>
        <p>Projeto não encontrado</p>
      </div>
    );
  }

  return (
    <>
      {/* Print Report Component - Hidden on screen, visible on print */}
      <PrintReport project={project} />
      
      <div className="min-h-screen" style={{ background: 'linear-gradient(135deg, #FFF5F0 0%, #F5F5F5 100%)' }}>

      {/* Header */}
      <div className="no-print" style={{ background: 'var(--bmg-secondary)', color: 'white', padding: '2rem 0', borderBottom: '4px solid var(--bmg-primary)' }}>
        <div className="container">
          <Button
            variant="ghost"
            onClick={() => navigate('/')}
            style={{ color: 'white', marginBottom: '1rem' }}
            data-testid="back-to-dashboard-btn"
          >
            <ArrowLeft className="w-5 h-5 mr-2" />
            Voltar ao Dashboard
          </Button>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'start' }}>
            <div>
              <h1 style={{ fontSize: '2rem', fontWeight: '700', marginBottom: '0.5rem' }} data-testid="project-name">{project.name}</h1>
              <p style={{ color: '#CCCCCC' }}>{project.description}</p>
              <div style={{ display: 'flex', gap: '1rem', marginTop: '1rem', alignItems: 'center' }}>
                <span className={`status-badge status-${project.status}`} data-testid="project-status">
                  {project.status === 'pending' ? 'Pendente' : 
                   project.status === 'analyzing' ? 'Analisando...' :
                   project.status === 'completed' ? 'Concluído' : 'Falhou'}
                </span>
                {project.analysis && (
                  <span className={`risk-badge risk-${project.analysis.risk_score?.toLowerCase()}`} data-testid="risk-score">
                    Risco: {project.analysis.risk_score}
                  </span>
                )}
              </div>
            </div>
            <div style={{ display: 'flex', gap: '1rem' }}>
              {project.analysis && !emRascunho && (
                <>
                  <Button
                    onClick={handleDownloadPDF}
                    variant="outline"
                    style={{ borderColor: 'white', color: 'white' }}
                    data-testid="download-pdf-btn"
                    className="no-print"
                  >
                    <Download className="w-5 h-5 mr-2" />
                    Baixar PDF
                  </Button>
                  <Button
                    onClick={async () => {
                      try {
                        const response = await axios.get(`${API}/projects/${id}/download-pdf`, {
                          responseType: 'blob',
                          timeout: 30000
                        });
                        const blob = new Blob([response.data], { type: 'application/pdf' });
                        const url = window.URL.createObjectURL(blob);
                        window.open(url, '_blank');
                      } catch (err) {
                        toast.error('Erro ao abrir PDF');
                      }
                    }}
                    variant="outline"
                    style={{ borderColor: 'white', color: 'white' }}
                    data-testid="open-pdf-btn"
                    className="no-print"
                  >
                    <Download className="w-5 h-5 mr-2" />
                    Abrir PDF
                  </Button>
                  <Button
                    onClick={handlePrint}
                    variant="outline"
                    style={{ borderColor: 'white', color: 'white' }}
                    data-testid="print-btn"
                    className="no-print"
                  >
                    <Printer className="w-5 h-5 mr-2" />
                    Imprimir Laudo
                  </Button>
                </>
              )}
              {project.status !== 'analyzing' && (
                <Button
                  onClick={handleAnalyze}
                  disabled={analyzing}
                  style={project.analysis ? { borderColor: 'white', color: 'white', background: 'transparent' } : { background: 'var(--bmg-primary)' }}
                  variant={project.analysis ? 'outline' : 'default'}
                  className="no-print"
                  data-testid="analyze-btn"
                >
                  {analyzing ? (
                    <>
                      <Loader2 className="w-5 h-5 mr-2 animate-spin" />
                      Analisando...
                    </>
                  ) : (
                    <>
                      <PlayCircle className="w-5 h-5 mr-2" />
                      {project.analysis ? 'Gerar nova análise' : 'Iniciar Análise'}
                    </>
                  )}
                </Button>
              )}
            </div>
          </div>
        </div>
      </div>

      <div className="container" style={{ marginTop: '2rem', maxWidth: '1400px' }}>
        {/* Print: Project Title */}
        <div className="print-only" style={{ display: 'none' }}>
          <h2 style={{ fontSize: '20pt', fontWeight: '700', marginBottom: '1rem', color: 'var(--bmg-secondary)' }}>{project.name}</h2>
          <p style={{ fontSize: '12pt', marginBottom: '0.5rem' }}>{project.description}</p>
          <div style={{ display: 'flex', gap: '1rem', marginBottom: '2rem' }}>
            <span className={`status-badge status-${project.status}`}>
              Status: {project.status === 'completed' ? 'Concluído' : project.status}
            </span>
            {project.analysis && (
              <span className={`risk-badge risk-${project.analysis.risk_score?.toLowerCase()}`}>
                Risco: {project.analysis.risk_score}
              </span>
            )}
          </div>
        </div>

        <RevisaoAnalise project={project} onAtualizar={fetchProject} />

        <Tabs defaultValue="overview" data-testid="project-tabs">
          <TabsList className="no-print" style={{ marginBottom: '1.5rem' }}>
            <TabsTrigger value="overview" data-testid="overview-tab">Visão Geral</TabsTrigger>
            <TabsTrigger value="threats" disabled={!project.analysis} data-testid="threats-tab">Vetores de Ameaça</TabsTrigger>
            <TabsTrigger value="frameworks" disabled={!project.analysis} data-testid="frameworks-tab">Frameworks</TabsTrigger>
            <TabsTrigger value="pasta" disabled={!project.analysis} data-testid="pasta-tab">PASTA</TabsTrigger>
            <TabsTrigger value="mitigations" disabled={!project.analysis} data-testid="mitigations-tab">Controles</TabsTrigger>
            <TabsTrigger value="action-plan" disabled={!project.analysis} data-testid="action-plan-tab">Plano de Ação</TabsTrigger>
          </TabsList>

          {/* Overview Tab */}
          <TabsContent value="overview" data-testid="overview-content">
            <div style={{ display: 'grid', gap: '1.5rem' }}>
              {/* Project Info */}
              <Card>
                <CardHeader>
                  <CardTitle>Informações do Projeto</CardTitle>
                </CardHeader>
                <CardContent style={{ display: 'grid', gap: '1rem' }}>
                  <div>
                    <h4 style={{ fontWeight: '600', marginBottom: '0.5rem', color: 'var(--bmg-text-secondary)', fontSize: '0.875rem' }}>ESCOPO</h4>
                    <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                      {project.scope.has_cash_flow && (
                        <span style={{ padding: '0.5rem 1rem', background: '#FEF3C7', color: '#92400E', borderRadius: '6px', fontSize: '0.875rem', fontWeight: '600' }}>
                          Cash Flow
                        </span>
                      )}
                      {project.scope.has_external_access && (
                        <span style={{ padding: '0.5rem 1rem', background: '#DBEAFE', color: '#1E40AF', borderRadius: '6px', fontSize: '0.875rem', fontWeight: '600' }}>
                          Acesso Externo
                        </span>
                      )}
                      {project.scope.has_auth_flow && (
                        <span style={{ padding: '0.5rem 1rem', background: '#E9D5FF', color: '#6B21A8', borderRadius: '6px', fontSize: '0.875rem', fontWeight: '600' }}>
                          Autenticação
                        </span>
                      )}
                    </div>
                    {project.scope.description && (
                      <p style={{ marginTop: '0.75rem', color: 'var(--bmg-text-secondary)' }}>{project.scope.description}</p>
                    )}
                  </div>

                  {project.architecture_components.length > 0 && (
                    <div>
                      <h4 style={{ fontWeight: '600', marginBottom: '0.5rem', color: 'var(--bmg-text-secondary)', fontSize: '0.875rem' }}>COMPONENTES DE ARQUITETURA</h4>
                      <ul style={{ listStyle: 'disc', paddingLeft: '1.5rem', color: 'var(--bmg-text)' }}>
                        {project.architecture_components.map((comp, idx) => (
                          <li key={idx}>{comp}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {project.integrations.length > 0 && (
                    <div>
                      <h4 style={{ fontWeight: '600', marginBottom: '0.5rem', color: 'var(--bmg-text-secondary)', fontSize: '0.875rem' }}>INTEGRAÇÕES</h4>
                      <ul style={{ listStyle: 'disc', paddingLeft: '1.5rem', color: 'var(--bmg-text)' }}>
                        {project.integrations.map((integ, idx) => (
                          <li key={idx}>{integ}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {project.data_types.length > 0 && (
                    <div>
                      <h4 style={{ fontWeight: '600', marginBottom: '0.5rem', color: 'var(--bmg-text-secondary)', fontSize: '0.875rem' }}>TIPOS DE DADOS</h4>
                      <ul style={{ listStyle: 'disc', paddingLeft: '1.5rem', color: 'var(--bmg-text)' }}>
                        {project.data_types.map((dt, idx) => (
                          <li key={idx}>{dt}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </CardContent>
              </Card>

              {/* Analysis Summary */}
              {project.analysis && (
                <Card>
                  <CardHeader>
                    <CardTitle>Sumário Executivo</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <p style={{ lineHeight: '1.6', color: 'var(--bmg-text)' }}>{project.analysis.summary}</p>
                    
                    {project.analysis.critical_assets.length > 0 && (
                      <div style={{ marginTop: '1.5rem' }}>
                        <h4 style={{ fontWeight: '600', marginBottom: '0.75rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                          <Shield className="w-5 h-5" style={{ color: 'var(--bmg-primary)' }} />
                          Ativos Críticos Identificados
                        </h4>
                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(250px, 1fr))', gap: '0.75rem' }}>
                          {project.analysis.critical_assets.map((asset, idx) => (
                            <div key={idx} style={{ padding: '0.75rem', background: '#FFF5F0', borderLeft: '3px solid var(--bmg-primary)', borderRadius: '4px' }}>
                              {asset}
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </CardContent>
                </Card>
              )}

              {project.status === 'failed' && (
                <Card data-testid="analise-falhou" style={{ borderLeft: '4px solid #DC2626' }}>
                  <CardContent style={{ padding: '1.5rem', display: 'flex', gap: '0.75rem', alignItems: 'start' }}>
                    <AlertTriangle className="w-6 h-6" style={{ color: '#DC2626', flexShrink: 0 }} />
                    <div>
                      <h3 style={{ fontWeight: '600', marginBottom: '0.25rem' }}>A última análise não terminou</h3>
                      <p style={{ color: 'var(--bmg-text-secondary)' }}>
                        {project.analise_erro || 'Não foi possível concluir a análise. Tente novamente.'}
                      </p>
                    </div>
                  </CardContent>
                </Card>
              )}

              {project.status === 'analyzing' && (
                <Card data-testid="analyzing-status">
                  <CardContent style={{ padding: '3rem', textAlign: 'center' }}>
                    <Loader2 className="w-16 h-16 animate-spin" style={{ margin: '0 auto 1rem', color: 'var(--bmg-primary)' }} />
                    <h3 style={{ fontSize: '1.25rem', fontWeight: '600', marginBottom: '0.5rem' }}>Analisando Ameaças...</h3>
                    <p style={{ color: 'var(--bmg-text-secondary)' }}>A análise completa pode levar alguns minutos. Ela continua mesmo se você sair desta página.</p>
                  </CardContent>
                </Card>
              )}
            </div>
          </TabsContent>

          {/* Threats Tab */}
          <TabsContent value="threats" data-testid="threats-content">
            <div className="page-break"></div>
            <Card>
              <CardHeader>
                <CardTitle>Vetores de Ameaça (STRIDE)</CardTitle>
                <CardDescription>Análise baseada na metodologia STRIDE</CardDescription>
              </CardHeader>
              <CardContent>
                {project.analysis?.threat_vectors && project.analysis.threat_vectors.length > 0 ? (
                  <Accordion type="single" collapsible className="w-full">
                    {project.analysis.threat_vectors.map((threat, idx) => (
                      <AccordionItem key={idx} value={`threat-${idx}`} data-testid={`threat-vector-${idx}`}>
                        <AccordionTrigger style={{ padding: '1rem' }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '1rem', flex: 1, textAlign: 'left' }}>
                            <div style={{ color: getRiskColor(threat.impact) }}>
                              {getStrideIcon(threat.category)}
                            </div>
                            <div style={{ flex: 1 }}>
                              <div style={{ fontWeight: '600', marginBottom: '0.25rem', display: 'flex', gap: '0.5rem', alignItems: 'center', flexWrap: 'wrap' }}>
                                {threat.category}
                                {threat.elemento && <span style={{ fontWeight: 400, fontSize: '0.8rem', color: 'var(--bmg-text-secondary)' }}>em {threat.elemento}</span>}
                                <OrigemItem item={threat} />
                              </div>
                              <div style={{ fontSize: '0.875rem', color: 'var(--bmg-text-secondary)' }}>{threat.description}</div>
                            </div>
                            <div style={{ display: 'flex', gap: '0.5rem' }}>
                              <span className={`risk-badge risk-${threat.likelihood.toLowerCase()}`}>
                                {threat.likelihood}
                              </span>
                              <span className={`risk-badge risk-${threat.impact.toLowerCase()}`}>
                                Impacto: {threat.impact}
                              </span>
                            </div>
                          </div>
                        </AccordionTrigger>
                        <AccordionContent style={{ padding: '1rem', background: '#F9FAFB' }}>
                          {threat.evidencia && (
                            <p style={{ marginBottom: '0.75rem' }}><strong>Evidência:</strong> <em>{threat.evidencia}</em></p>
                          )}
                          {(threat.owasp?.length > 0 || threat.mitre?.length > 0) && (
                            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.4rem', marginBottom: '0.75rem' }}>
                              {[...(threat.owasp || []), ...(threat.mitre || [])].map((m) => (
                                <span key={m} style={{ padding: '0.2rem 0.6rem', background: '#F3F4F6', borderRadius: 12, fontSize: '0.8rem' }}>{m}</span>
                              ))}
                            </div>
                          )}
                          {threat.origem === 'agente' && emRascunho && (
                            <div style={{ marginBottom: '0.75rem' }}>
                              <OrigemItem item={threat} emRascunho onRemover={removerItem} /> <span style={{ fontSize: '0.8rem' }}>remover esta ameaça se não procede</span>
                            </div>
                          )}
                          <h5 style={{ fontWeight: '600', marginBottom: '0.5rem' }}>Componentes Afetados:</h5>
                          <ul style={{ listStyle: 'disc', paddingLeft: '1.5rem' }}>
                            {threat.affected_components.map((comp, i) => (
                              <li key={i}>{comp}</li>
                            ))}
                          </ul>
                        </AccordionContent>
                      </AccordionItem>
                    ))}
                  </Accordion>
                ) : (
                  <p style={{ textAlign: 'center', padding: '2rem', color: 'var(--bmg-text-secondary)' }}>Nenhum vetor de ameaça identificado</p>
                )}
              </CardContent>
            </Card>
          </TabsContent>

          {/* Frameworks Tab */}
          <TabsContent value="frameworks" data-testid="frameworks-content">
            <div style={{ display: 'grid', gap: '1.5rem' }}>
              {/* OWASP */}
              <Card>
                <CardHeader>
                  <CardTitle>OWASP Top 10</CardTitle>
                  <CardDescription>Riscos aplicados ao projeto</CardDescription>
                </CardHeader>
                <CardContent>
                  {project.analysis?.owasp_risks && project.analysis.owasp_risks.length > 0 ? (
                    <div style={{ display: 'grid', gap: '1rem' }}>
                      {project.analysis.owasp_risks.map((risk, idx) => (
                        <div key={idx} style={{ padding: '1rem', border: `2px solid ${getRiskColor(risk.severity)}`, borderRadius: '8px', background: 'white' }} data-testid={`owasp-risk-${idx}`}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'start', marginBottom: '0.5rem' }}>
                            <h4 style={{ fontWeight: '600' }}>{risk.risk_name}</h4>
                            <span style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
                              <OrigemItem item={risk} emRascunho={emRascunho} onRemover={removerItem} />
                              <span className={`risk-badge risk-${risk.severity.toLowerCase()}`}>{risk.severity}</span>
                            </span>
                          </div>
                          <p style={{ color: 'var(--bmg-text-secondary)' }}>{risk.description}</p>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p style={{ textAlign: 'center', padding: '2rem', color: 'var(--bmg-text-secondary)' }}>Nenhum risco OWASP identificado</p>
                  )}
                </CardContent>
              </Card>

              {/* MITRE ATT&CK */}
              <Card>
                <CardHeader>
                  <CardTitle>MITRE ATT&CK</CardTitle>
                  <CardDescription>Táticas e técnicas de ataque</CardDescription>
                </CardHeader>
                <CardContent>
                  {project.analysis?.mitre_tactics && project.analysis.mitre_tactics.length > 0 ? (
                    <div style={{ display: 'grid', gap: '1rem' }}>
                      {project.analysis.mitre_tactics.map((tactic, idx) => (
                        <div key={idx} style={{ padding: '1rem', border: '1px solid var(--bmg-border)', borderRadius: '8px', background: 'white' }} data-testid={`mitre-tactic-${idx}`}>
                          <h4 style={{ fontWeight: '600', marginBottom: '0.5rem', color: 'var(--bmg-primary)', display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
                            {tactic.tactic}
                            <OrigemItem item={tactic} emRascunho={emRascunho} onRemover={removerItem} />
                          </h4>
                          <p style={{ color: 'var(--bmg-text-secondary)', marginBottom: '0.75rem' }}>{tactic.description}</p>
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem' }}>
                            {tactic.techniques.map((tech, i) => (
                              <span key={i} style={{ padding: '0.25rem 0.75rem', background: '#F3F4F6', borderRadius: '12px', fontSize: '0.875rem' }}>
                                {tech}
                              </span>
                            ))}
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p style={{ textAlign: 'center', padding: '2rem', color: 'var(--bmg-text-secondary)' }}>Nenhuma tática MITRE identificada</p>
                  )}
                </CardContent>
              </Card>
            </div>
          </TabsContent>

          {/* PASTA Tab */}
          <TabsContent value="pasta" data-testid="pasta-content">
            <Card>
              <CardHeader>
                <CardTitle>Análise PASTA (Process for Attack Simulation and Threat Analysis)</CardTitle>
                <CardDescription>Metodologia estruturada em 7 estágios para análise de ameaças</CardDescription>
              </CardHeader>
              <CardContent>
                {project.analysis?.pasta_analysis && project.analysis.pasta_analysis.length > 0 ? (
                  <div style={{ display: 'grid', gap: '1.5rem' }}>
                    {project.analysis.pasta_analysis.map((stage, idx) => (
                      <div key={idx} style={{ padding: '1.5rem', border: '1px solid var(--bmg-border)', borderRadius: '8px', background: 'white', borderLeft: '4px solid var(--bmg-primary)' }} data-testid={`pasta-stage-${idx}`}>
                        <h3 style={{ fontSize: '1.125rem', fontWeight: '600', color: 'var(--bmg-primary)', marginBottom: '1rem' }}>
                          {stage.stage}
                        </h3>
                        <div style={{ marginBottom: '1rem' }}>
                          <h4 style={{ fontSize: '0.875rem', fontWeight: '600', color: 'var(--bmg-text-secondary)', marginBottom: '0.5rem', textTransform: 'uppercase' }}>
                            Descobertas:
                          </h4>
                          <p style={{ lineHeight: '1.6', color: 'var(--bmg-text)' }}>{stage.findings}</p>
                        </div>
                        <div style={{ padding: '1rem', background: '#FFF5F0', borderRadius: '6px' }}>
                          <h4 style={{ fontSize: '0.875rem', fontWeight: '600', color: 'var(--bmg-text-secondary)', marginBottom: '0.5rem', textTransform: 'uppercase' }}>
                            Recomendações:
                          </h4>
                          <p style={{ lineHeight: '1.6', color: 'var(--bmg-text)' }}>{stage.recommendations}</p>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p style={{ textAlign: 'center', padding: '2rem', color: 'var(--bmg-text-secondary)' }}>Nenhuma análise PASTA disponível</p>
                )}
              </CardContent>
            </Card>
          </TabsContent>

          {/* Action Plan Tab */}
          <TabsContent value="action-plan" data-testid="action-plan-content">
            <div style={{ display: 'grid', gap: '1.5rem' }}>
              {/* Final Recommendations */}
              {project.analysis?.final_recommendations && (
                <Card>
                  <CardHeader>
                    <CardTitle style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                      <CheckCircle className="w-6 h-6" style={{ color: 'var(--bmg-primary)' }} />
                      Recomendações Finais
                    </CardTitle>
                    <CardDescription>Diretrizes consolidadas para garantir a segurança do projeto</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <div style={{ padding: '1.5rem', background: '#FFF5F0', border: '2px solid var(--bmg-primary)', borderRadius: '8px' }}>
                      <p style={{ lineHeight: '1.8', fontSize: '1rem', color: 'var(--bmg-text)', whiteSpace: 'pre-wrap' }}>
                        {project.analysis.final_recommendations}
                      </p>
                    </div>
                  </CardContent>
                </Card>
              )}

              {/* Pentest Recommendation */}
              {project.analysis?.pentest_recommendation?.recommended && (
                <Card data-testid="pentest-recommendation">
                  <CardHeader>
                    <CardTitle style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                      <ShieldAlert className="w-6 h-6" style={{ color: '#EF4444' }} />
                      Recomendação de Pentest (Teste de Penetração)
                    </CardTitle>
                    <CardDescription>Validação prática da segurança através de testes de invasão controlados</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <div style={{ display: 'grid', gap: '1.5rem' }}>
                      <div style={{ padding: '1.5rem', background: '#FEF2F2', border: '2px solid #EF4444', borderRadius: '8px' }}>
                        <h4 style={{ fontSize: '1rem', fontWeight: '600', color: '#991B1B', marginBottom: '0.75rem' }}>
                          Justificativa
                        </h4>
                        <p style={{ lineHeight: '1.6', color: '#7F1D1D' }}>
                          {project.analysis.pentest_recommendation.justification}
                        </p>
                      </div>

                      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(250px, 1fr))', gap: '1rem' }}>
                        <div style={{ padding: '1rem', background: 'white', border: '1px solid var(--bmg-border)', borderRadius: '8px' }}>
                          <h5 style={{ fontSize: '0.875rem', fontWeight: '600', color: 'var(--bmg-text-secondary)', marginBottom: '0.5rem' }}>
                            Tipo de Pentest
                          </h5>
                          <p style={{ fontSize: '1rem', fontWeight: '600', color: 'var(--bmg-text)' }}>
                            {project.analysis.pentest_recommendation.pentest_type}
                          </p>
                        </div>

                        <div style={{ padding: '1rem', background: 'white', border: '1px solid var(--bmg-border)', borderRadius: '8px' }}>
                          <h5 style={{ fontSize: '0.875rem', fontWeight: '600', color: 'var(--bmg-text-secondary)', marginBottom: '0.5rem' }}>
                            Frequência
                          </h5>
                          <p style={{ fontSize: '1rem', fontWeight: '600', color: 'var(--bmg-text)' }}>
                            {project.analysis.pentest_recommendation.frequency}
                          </p>
                        </div>

                        <div style={{ padding: '1rem', background: 'white', border: '1px solid var(--bmg-border)', borderRadius: '8px' }}>
                          <h5 style={{ fontSize: '0.875rem', fontWeight: '600', color: 'var(--bmg-text-secondary)', marginBottom: '0.5rem' }}>
                            Momento de Execução
                          </h5>
                          <p style={{ fontSize: '1rem', fontWeight: '600', color: 'var(--bmg-text)' }}>
                            {project.analysis.pentest_recommendation.timing}
                          </p>
                        </div>
                      </div>

                      <div style={{ padding: '1rem', background: '#F9FAFB', borderLeft: '4px solid #EF4444', borderRadius: '6px' }}>
                        <h5 style={{ fontSize: '0.875rem', fontWeight: '600', color: 'var(--bmg-text-secondary)', marginBottom: '0.5rem' }}>
                          Escopo Recomendado
                        </h5>
                        <p style={{ lineHeight: '1.6', color: 'var(--bmg-text)' }}>
                          {project.analysis.pentest_recommendation.scope}
                        </p>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              )}

              {/* Action Plan */}
              <Card>
                <CardHeader>
                  <CardTitle>Plano de Ação Prioritizado</CardTitle>
                  <CardDescription>Ações ordenadas por prioridade e timeline de implementação</CardDescription>
                </CardHeader>
                <CardContent>
                  {project.analysis?.action_plan && project.analysis.action_plan.length > 0 ? (
                    <div style={{ display: 'grid', gap: '1rem' }}>
                      {/* Group by priority */}
                      {['Critical', 'High', 'Medium', 'Low'].map(priority => {
                        const actions = project.analysis.action_plan.filter(a => a.priority === priority);
                        if (actions.length === 0) return null;
                        
                        return (
                          <div key={priority}>
                            <h3 style={{ fontSize: '1.125rem', fontWeight: '600', marginBottom: '1rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                              <span className={`risk-badge risk-${priority.toLowerCase()}`} style={{ fontSize: '0.875rem' }}>
                                {priority}
                              </span>
                              <span>{actions.length} {actions.length === 1 ? 'Ação' : 'Ações'}</span>
                            </h3>
                            <div style={{ display: 'grid', gap: '1rem' }}>
                              {actions.map((action, idx) => (
                                <div 
                                  key={idx} 
                                  style={{ 
                                    padding: '1.5rem', 
                                    border: '1px solid var(--bmg-border)', 
                                    borderLeft: `4px solid ${priority === 'Critical' ? '#991B1B' : priority === 'High' ? '#C2410C' : priority === 'Medium' ? '#92400E' : '#065F46'}`,
                                    borderRadius: '8px',
                                    background: 'white'
                                  }}
                                  data-testid={`action-${priority}-${idx}`}
                                >
                                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'start', marginBottom: '1rem' }}>
                                    <h4 style={{ fontSize: '1rem', fontWeight: '600', color: 'var(--bmg-text)', flex: 1 }}>
                                      {action.action}
                                    </h4>
                                    <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', justifyContent: 'flex-end', alignItems: 'center' }}>
                                      <OrigemItem item={action} emRascunho={emRascunho} onRemover={removerItem} />
                                      <span style={{ padding: '0.25rem 0.75rem', background: '#DBEAFE', color: '#1E40AF', borderRadius: '12px', fontSize: '0.75rem', fontWeight: '600' }}>
                                        {action.framework}
                                      </span>
                                      <span style={{ padding: '0.25rem 0.75rem', background: '#FEF3C7', color: '#92400E', borderRadius: '12px', fontSize: '0.75rem', fontWeight: '600' }}>
                                        {action.timeline}
                                      </span>
                                    </div>
                                  </div>
                                  
                                  <div style={{ display: 'grid', gap: '0.75rem', fontSize: '0.875rem' }}>
                                    <div>
                                      <strong style={{ color: 'var(--bmg-text-secondary)' }}>Responsável:</strong>{' '}
                                      <span style={{ color: 'var(--bmg-text)' }}>{action.responsible}</span>
                                    </div>
                                    <div>
                                      <strong style={{ color: 'var(--bmg-text-secondary)' }}>Critérios de Sucesso:</strong>{' '}
                                      <span style={{ color: 'var(--bmg-text)' }}>{action.success_criteria}</span>
                                    </div>
                                  </div>
                                </div>
                              ))}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  ) : (
                    <p style={{ textAlign: 'center', padding: '2rem', color: 'var(--bmg-text-secondary)' }}>
                      Nenhum plano de ação disponível
                    </p>
                  )}
                </CardContent>
              </Card>
            </div>
          </TabsContent>

          {/* Mitigations Tab */}
          <TabsContent value="mitigations" data-testid="mitigations-content">
            <Card>
              <CardHeader>
                <CardTitle>Controles Mitigadores</CardTitle>
                <CardDescription>Recomendações de segurança e mitigação de riscos</CardDescription>
              </CardHeader>
              <CardContent>
                {project.analysis?.mitigation_controls && project.analysis.mitigation_controls.length > 0 ? (
                  <div style={{ display: 'grid', gap: '1rem' }}>
                    {project.analysis.mitigation_controls.map((control, idx) => (
                      <div key={idx} style={{ padding: '1.5rem', border: '1px solid var(--bmg-border)', borderRadius: '8px', background: 'white' }} data-testid={`mitigation-${idx}`}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'start', marginBottom: '1rem' }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
                            <CheckCircle className="w-6 h-6" style={{ color: 'var(--bmg-primary)' }} />
                            <div>
                              <h4 style={{ fontWeight: '600', fontSize: '1.125rem' }}>{control.control_type}</h4>
                              <p style={{ fontSize: '0.875rem', color: 'var(--bmg-text-secondary)' }}>{control.description}</p>
                            </div>
                          </div>
                          <span style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
                            <OrigemItem item={control} emRascunho={emRascunho} onRemover={removerItem} />
                            <span className={`risk-badge risk-${control.priority.toLowerCase()}`}>
                              Prioridade: {control.priority}
                            </span>
                          </span>
                        </div>
                        <div style={{ padding: '1rem', background: '#F9FAFB', borderRadius: '6px', borderLeft: '3px solid var(--bmg-primary)' }}>
                          <h5 style={{ fontWeight: '600', fontSize: '0.875rem', marginBottom: '0.5rem', color: 'var(--bmg-text-secondary)' }}>NOTAS DE IMPLEMENTAÇÃO</h5>
                          <p style={{ fontSize: '0.875rem', lineHeight: '1.6' }}>{control.implementation_notes}</p>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p style={{ textAlign: 'center', padding: '2rem', color: 'var(--bmg-text-secondary)' }}>Nenhum controle mitigador recomendado</p>
                )}
              </CardContent>
            </Card>
          </TabsContent>
        </Tabs>
        
        <div style={{ height: '4rem' }} />
      </div>
    </div>
    </>
  );
};

export default ProjectDetails;