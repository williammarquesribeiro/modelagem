import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import axios from 'axios';
import { useAuth } from '../contexts/AuthContext';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { PlusCircle, Shield, AlertTriangle, Clock, CheckCircle, XCircle, User, LogOut, Users } from 'lucide-react';
import { toast } from 'sonner';

import Paginacao, { totalDaResposta } from '../components/Paginacao';

const BACKEND_URL = import.meta.env.REACT_APP_BACKEND_URL || '';
const API = `${BACKEND_URL}/api`;
const POR_PAGINA = 20;

const Dashboard = () => {
  const { user, logout } = useAuth();
  const [projects, setProjects] = useState([]);
  const [loading, setLoading] = useState(true);
  const [stats, setStats] = useState({
    total: 0,
    pending: 0,
    analyzing: 0,
    completed: 0,
    high_risk: 0
  });
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    toast.success('Você saiu da sua conta');
    navigate('/login', { replace: true });
  };

  const [pagina, setPagina] = useState(1);
  const [totalProjetos, setTotalProjetos] = useState(0);

  useEffect(() => {
    fetchProjects(pagina);
  }, [pagina]);

  const fetchProjects = async (paginaAtual) => {
    try {
      setLoading(true);
      // A lista é paginada; as contagens vêm do resumo calculado no servidor sobre todos os projetos.
      const [response, resumo] = await Promise.all([
        axios.get(`${API}/projects`, { params: { limite: POR_PAGINA, pagina: paginaAtual } }),
        axios.get(`${API}/projects/resumo`),
      ]);
      setProjects(response.data);
      setTotalProjetos(totalDaResposta(response));
      setStats(resumo.data);
    } catch (error) {
      console.error('Error fetching projects:', error);
      toast.error('Erro ao carregar projetos');
    } finally {
      setLoading(false);
    }
  };

  const getStatusIcon = (status) => {
    switch (status) {
      case 'pending':
        return <Clock className="w-4 h-4" />;
      case 'analyzing':
        return <Shield className="w-4 h-4 animate-pulse" />;
      case 'completed':
        return <CheckCircle className="w-4 h-4" />;
      case 'failed':
        return <XCircle className="w-4 h-4" />;
      default:
        return null;
    }
  };

  const formatDate = (dateString) => {
    return new Date(dateString).toLocaleDateString('pt-BR', {
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit'
    });
  };

  return (
    <div className="min-h-screen" style={{ background: 'linear-gradient(135deg, #FFF5F0 0%, #F5F5F5 100%)' }}>
      {/* Header */}
      <div style={{ background: 'var(--bmg-secondary)', color: 'white', padding: '2rem 0', borderBottom: '4px solid var(--bmg-primary)' }}>
        <div className="container">
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <div>
              <h1 style={{ fontSize: '2rem', fontWeight: '700', marginBottom: '0.5rem' }} data-testid="dashboard-title">
                Sistema de Modelagem de Ameaças
              </h1>
              <p style={{ color: '#CCCCCC', fontSize: '1rem' }}>
                Banco BMG - Segurança by Design
                {user && <span style={{ marginLeft: '1rem' }}>• Olá, {user.name.split(' ')[0]}</span>}
              </p>
            </div>
            <div style={{ display: 'flex', gap: '1rem' }}>
              <Button 
                onClick={() => navigate('/profile')}
                variant="outline"
                style={{ borderColor: 'white', color: 'white' }}
                data-testid="profile-btn"
              >
                <User className="w-5 h-5 mr-2" />
                Perfil
              </Button>
              {user?.role === 'admin' && (
                <Button
                  onClick={() => navigate('/admin')}
                  variant="outline"
                  style={{ borderColor: 'white', color: 'white' }}
                  data-testid="admin-panel-btn"
                >
                  <Users className="w-5 h-5 mr-2" />
                  Usuários
                </Button>
              )}
              <Button 
                onClick={() => navigate('/new-project')}
                style={{ background: 'var(--bmg-primary)', color: 'white', fontWeight: '600' }}
                data-testid="new-project-btn"
              >
                <PlusCircle className="w-5 h-5 mr-2" />
                Novo Projeto
              </Button>
              <Button
                onClick={handleLogout}
                variant="outline"
                style={{ borderColor: 'white', color: 'white' }}
                data-testid="header-logout-btn"
              >
                <LogOut className="w-5 h-5 mr-2" />
                Sair
              </Button>
            </div>
          </div>
        </div>
      </div>

      {/* Stats Cards */}
      <div className="container" style={{ marginTop: '2rem' }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '1.5rem', marginBottom: '2rem' }}>
          <Card style={{ borderLeft: '4px solid var(--bmg-primary)' }} data-testid="stats-total">
            <CardHeader>
              <CardTitle style={{ fontSize: '0.875rem', color: 'var(--bmg-text-secondary)' }}>Total de Projetos</CardTitle>
              <p style={{ fontSize: '2rem', fontWeight: '700', color: 'var(--bmg-text)' }}>{stats.total}</p>
            </CardHeader>
          </Card>
          
          <Card style={{ borderLeft: '4px solid #3B82F6' }} data-testid="stats-analyzing">
            <CardHeader>
              <CardTitle style={{ fontSize: '0.875rem', color: 'var(--bmg-text-secondary)' }}>Em Análise</CardTitle>
              <p style={{ fontSize: '2rem', fontWeight: '700', color: 'var(--bmg-text)' }}>{stats.analyzing}</p>
            </CardHeader>
          </Card>
          
          <Card style={{ borderLeft: '4px solid #10B981' }} data-testid="stats-completed">
            <CardHeader>
              <CardTitle style={{ fontSize: '0.875rem', color: 'var(--bmg-text-secondary)' }}>Concluídos</CardTitle>
              <p style={{ fontSize: '2rem', fontWeight: '700', color: 'var(--bmg-text)' }}>{stats.completed}</p>
            </CardHeader>
          </Card>
          
          <Card style={{ borderLeft: '4px solid #EF4444' }} data-testid="stats-high-risk">
            <CardHeader>
              <CardTitle style={{ fontSize: '0.875rem', color: 'var(--bmg-text-secondary)' }}>Risco Alto/Crítico</CardTitle>
              <p style={{ fontSize: '2rem', fontWeight: '700', color: 'var(--bmg-text)' }}>{stats.high_risk}</p>
            </CardHeader>
          </Card>
        </div>

        {/* Projects List */}
        <Card data-testid="projects-list">
          <CardHeader>
            <CardTitle>Projetos Recentes</CardTitle>
            <CardDescription>Visualize e gerencie suas análises de ameaças</CardDescription>
          </CardHeader>
          <CardContent>
            {loading ? (
              <div style={{ textAlign: 'center', padding: '2rem' }}>
                <p style={{ color: 'var(--bmg-text-secondary)' }}>Carregando projetos...</p>
              </div>
            ) : projects.length === 0 ? (
              <div style={{ textAlign: 'center', padding: '3rem' }} data-testid="no-projects">
                <Shield className="w-16 h-16" style={{ margin: '0 auto 1rem', color: 'var(--bmg-text-secondary)' }} />
                <h3 style={{ fontSize: '1.25rem', fontWeight: '600', marginBottom: '0.5rem' }}>Nenhum projeto ainda</h3>
                <p style={{ color: 'var(--bmg-text-secondary)', marginBottom: '1.5rem' }}>Comece criando seu primeiro projeto de análise de ameaças</p>
                <Button onClick={() => navigate('/new-project')} style={{ background: 'var(--bmg-primary)' }} data-testid="create-first-project-btn">
                  <PlusCircle className="w-5 h-5 mr-2" />
                  Criar Primeiro Projeto
                </Button>
              </div>
            ) : (
              <div style={{ display: 'grid', gap: '1rem' }}>
                {projects.map((project) => (
                  <div
                    key={project.id}
                    onClick={() => navigate(`/project/${project.id}`)}
                    style={{
                      padding: '1.5rem',
                      border: '1px solid var(--bmg-border)',
                      borderRadius: '8px',
                      cursor: 'pointer',
                      transition: 'all 0.2s',
                      background: 'white'
                    }}
                    onMouseEnter={(e) => {
                      e.currentTarget.style.borderColor = 'var(--bmg-primary)';
                      e.currentTarget.style.boxShadow = '0 4px 12px rgba(255, 107, 0, 0.1)';
                    }}
                    onMouseLeave={(e) => {
                      e.currentTarget.style.borderColor = 'var(--bmg-border)';
                      e.currentTarget.style.boxShadow = 'none';
                    }}
                    data-testid={`project-card-${project.id}`}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'start', marginBottom: '1rem' }}>
                      <div>
                        <h3 style={{ fontSize: '1.125rem', fontWeight: '600', marginBottom: '0.25rem' }} data-testid={`project-name-${project.id}`}>{project.name}</h3>
                        <p style={{ color: 'var(--bmg-text-secondary)', fontSize: '0.875rem' }}>{project.description}</p>
                      </div>
                      <span className={`status-badge status-${project.status}`} style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }} data-testid={`project-status-${project.id}`}>
                        {getStatusIcon(project.status)}
                        {project.status === 'pending' ? 'Pendente' : 
                         project.status === 'analyzing' ? 'Analisando' :
                         project.status === 'completed' ? 'Concluído' : 'Falhou'}
                      </span>
                    </div>
                    
                    <div style={{ display: 'flex', gap: '1rem', fontSize: '0.875rem', color: 'var(--bmg-text-secondary)' }}>
                      <span>Criado: {formatDate(project.created_at)}</span>
                      {project.analysis && (
                        <span className={`risk-badge risk-${project.analysis.risk_score?.toLowerCase()}`}>
                          Risco: {project.analysis.risk_score}
                        </span>
                      )}
                    </div>
                    
                    <div style={{ display: 'flex', gap: '0.5rem', marginTop: '1rem', flexWrap: 'wrap' }}>
                      {project.scope.has_cash_flow && (
                        <span style={{ padding: '0.25rem 0.75rem', background: '#FEF3C7', color: '#92400E', borderRadius: '12px', fontSize: '0.75rem', fontWeight: '600' }}>
                          Cash Flow
                        </span>
                      )}
                      {project.scope.has_external_access && (
                        <span style={{ padding: '0.25rem 0.75rem', background: '#DBEAFE', color: '#1E40AF', borderRadius: '12px', fontSize: '0.75rem', fontWeight: '600' }}>
                          Acesso Externo
                        </span>
                      )}
                      {project.scope.has_auth_flow && (
                        <span style={{ padding: '0.25rem 0.75rem', background: '#E9D5FF', color: '#6B21A8', borderRadius: '12px', fontSize: '0.75rem', fontWeight: '600' }}>
                          Autenticação
                        </span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
            <Paginacao pagina={pagina} total={totalProjetos} porPagina={POR_PAGINA} onMudar={setPagina} testid="projects-pagination" />
          </CardContent>
        </Card>
      </div>
      
      <div style={{ height: '4rem' }} />
    </div>
  );
};

export default Dashboard;