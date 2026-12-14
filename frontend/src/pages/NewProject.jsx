import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import axios from 'axios';
import { useDropzone } from 'react-dropzone';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Checkbox } from '@/components/ui/checkbox';
import { ArrowLeft, Upload, FileText, Loader2, Sparkles } from 'lucide-react';
import { toast } from 'sonner';
import { mensagemDeErro } from '../lib/erro';
import DeteccaoEscopo, { refsObrigatorias } from '../components/DeteccaoEscopo';

const BACKEND_URL = import.meta.env.REACT_APP_BACKEND_URL || '';
const API = `${BACKEND_URL}/api`;

const linhas = (texto) => texto.split('\n').map((s) => s.trim()).filter((s) => s.length > 0);

// Qual caixa do escopo cada tipo detectado marca quando o usuário confirma.
const CAIXA_DO_TIPO = { cash_in: 'has_cash_flow', cash_out: 'has_cash_flow', autenticacao: 'has_auth_flow', exposicao: 'has_external_access' };

const NewProject = () => {
  const navigate = useNavigate();
  const [loading, setLoading] = useState(false);
  const [uploadedFile, setUploadedFile] = useState(null);
  const [diagrama, setDiagrama] = useState(null);
  const [enviandoDiagrama, setEnviandoDiagrama] = useState(false);
  const [detectando, setDetectando] = useState(false);
  const [deteccao, setDeteccao] = useState(null);
  const [textoDetectado, setTextoDetectado] = useState('');
  const [decisoes, setDecisoes] = useState({});
  const [marcadasPelaDeteccao, setMarcadasPelaDeteccao] = useState({});

  const [formData, setFormData] = useState({
    name: '',
    description: '',
    scope: {
      has_cash_flow: false,
      has_external_access: false,
      has_auth_flow: false,
      description: ''
    },
    data_flow_description: '',
    architecture_components: '',
    integrations: '',
    data_types: ''
  });

  const limparDeteccao = () => {
    setDeteccao(null);
    setDecisoes({});
    setMarcadasPelaDeteccao({});
  };

  const onDrop = async (acceptedFiles) => {
    if (acceptedFiles.length > 0) {
      const file = acceptedFiles[0];
      const envio = new FormData();
      envio.append('file', file);
      setEnviandoDiagrama(true);
      try {
        const { data } = await axios.post(`${API}/diagrams`, envio, {
          headers: { 'Content-Type': 'multipart/form-data' }
        });
        setUploadedFile(file);
        setDiagrama(data);
        if (deteccao) {
          limparDeteccao();
          toast.info('Diagrama trocado: rode a detecção de novo para incluí-lo.');
        } else {
          toast.success('Diagrama carregado com sucesso');
        }
      } catch (error) {
        console.error('Error uploading file:', error);
        toast.error(mensagemDeErro(error, 'Erro ao carregar diagrama'));
      } finally {
        setEnviandoDiagrama(false);
      }
    }
  };

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: {
      'image/png': ['.png'],
      'image/jpeg': ['.jpg', '.jpeg'],
      'image/webp': ['.webp'],
      'image/svg+xml': ['.svg'],
      'application/pdf': ['.pdf']
    },
    maxFiles: 1
  });

  const camposDeTexto = () => ({
    description: formData.description,
    scope_description: formData.scope.description,
    data_flow_description: formData.data_flow_description,
    architecture_components: linhas(formData.architecture_components),
    integrations: linhas(formData.integrations),
    data_types: linhas(formData.data_types),
  });

  const detectar = async () => {
    setDetectando(true);
    try {
      const campos = camposDeTexto();
      const { data } = await axios.post(`${API}/deteccao-escopo`, { ...campos, diagram_id: diagrama?.id || null });
      // Caixas marcadas por uma detecção anterior voltam ao estado manual antes das novas decisões.
      const escopo = { ...formData.scope };
      Object.keys(marcadasPelaDeteccao).forEach((caixa) => { escopo[caixa] = false; });
      setFormData({ ...formData, scope: escopo });
      setDeteccao(data);
      setTextoDetectado(JSON.stringify(campos));
      setDecisoes({});
      setMarcadasPelaDeteccao({});
      toast.success('Detecção concluída: confirme ou descarte cada item.');
    } catch (error) {
      console.error('Error detecting scope:', error);
      toast.error(mensagemDeErro(error, 'Erro ao detectar o escopo'));
    } finally {
      setDetectando(false);
    }
  };

  const decidir = (ref, valor) => {
    const novas = { ...decisoes, [ref]: valor };
    setDecisoes(novas);
    const caixa = CAIXA_DO_TIPO[ref];
    if (!caixa) return;
    const confirmadaPorOutro = Object.entries(novas).some(([r, v]) => CAIXA_DO_TIPO[r] === caixa && v === 'confirmado');
    if (valor === 'confirmado' && !formData.scope[caixa]) {
      setFormData({ ...formData, scope: { ...formData.scope, [caixa]: true } });
      setMarcadasPelaDeteccao({ ...marcadasPelaDeteccao, [caixa]: true });
    } else if (valor === 'descartado' && marcadasPelaDeteccao[caixa] && !confirmadaPorOutro) {
      // Só desmarca o que a própria confirmação marcou; caixa marcada à mão fica como está.
      setFormData({ ...formData, scope: { ...formData.scope, [caixa]: false } });
      const resto = { ...marcadasPelaDeteccao };
      delete resto[caixa];
      setMarcadasPelaDeteccao(resto);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();

    if (!formData.name || !formData.description) {
      toast.error('Preencha nome e descrição do projeto');
      return;
    }

    if (deteccao) {
      const faltando = refsObrigatorias(deteccao).filter((r) => !decisoes[r]);
      if (faltando.length) {
        toast.error(`Confirme ou descarte cada item detectado (faltam ${faltando.length}).`);
        document.querySelector('[data-testid="deteccao-resultado"]')?.scrollIntoView({ behavior: 'smooth' });
        return;
      }
    }

    if (!formData.scope.has_cash_flow && !formData.scope.has_external_access && !formData.scope.has_auth_flow) {
      toast.error('Selecione pelo menos um critério de escopo');
      return;
    }

    setLoading(true);

    try {
      const campos = camposDeTexto();
      const projectData = {
        name: formData.name,
        description: formData.description,
        scope: formData.scope,
        data_flow_description: formData.data_flow_description,
        architecture_components: campos.architecture_components,
        integrations: campos.integrations,
        data_types: campos.data_types,
        diagram_id: diagrama?.id || null,
        deteccao_id: deteccao?.id || null,
        decisoes: deteccao ? Object.entries(decisoes).map(([ref, decisao]) => ({ ref, decisao })) : [],
      };
      
      // Create project
      const response = await axios.post(`${API}/projects`, projectData);
      const projectId = response.data.id;
      
      toast.success('Projeto criado com sucesso');
      
      // Navigate to project details
      navigate(`/project/${projectId}`);
      
    } catch (error) {
      console.error('Error creating project:', error);
      toast.error(mensagemDeErro(error, 'Erro ao criar projeto'));
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen" style={{ background: 'linear-gradient(135deg, #FFF5F0 0%, #F5F5F5 100%)' }}>
      {/* Header */}
      <div style={{ background: 'var(--bmg-secondary)', color: 'white', padding: '2rem 0', borderBottom: '4px solid var(--bmg-primary)' }}>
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
          <h1 style={{ fontSize: '2rem', fontWeight: '700' }} data-testid="new-project-title">Novo Projeto de Análise</h1>
          <p style={{ color: '#CCCCCC', marginTop: '0.5rem' }}>Crie um novo projeto para modelagem de ameaças</p>
        </div>
      </div>

      {/* Form */}
      <div className="container" style={{ marginTop: '2rem', maxWidth: '1000px' }}>
        <form onSubmit={handleSubmit}>
          <div style={{ display: 'grid', gap: '1.5rem' }}>
            {/* Basic Info */}
            <Card data-testid="basic-info-card">
              <CardHeader>
                <CardTitle>Informações Básicas</CardTitle>
                <CardDescription>Identifique e descreva o projeto</CardDescription>
              </CardHeader>
              <CardContent style={{ display: 'grid', gap: '1.5rem' }}>
                <div>
                  <Label htmlFor="name">Nome do Projeto *</Label>
                  <Input
                    id="name"
                    maxLength={200}
                    value={formData.name}
                    onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                    placeholder="Ex: Sistema de Transferência PIX"
                    required
                    data-testid="project-name-input"
                  />
                </div>
                
                <div>
                  <Label htmlFor="description">Descrição *</Label>
                  <Textarea
                    id="description"
                    maxLength={5000}
                    value={formData.description}
                    onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                    placeholder="Descreva o projeto, seus objetivos e funcionalidades principais..."
                    rows={4}
                    required
                    data-testid="project-description-input"
                  />
                </div>
              </CardContent>
            </Card>

            {/* Scope */}
            <Card data-testid="scope-card">
              <CardHeader>
                <CardTitle>Escopo do Projeto *</CardTitle>
                <CardDescription>
                  Selecione os critérios aplicáveis, ou deixe a ferramenta sugerir a partir do texto e do diagrama.
                  Dica: preencha os detalhes técnicos e envie o diagrama (abaixo) antes de detectar.
                </CardDescription>
              </CardHeader>
              <CardContent style={{ display: 'grid', gap: '1rem' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '1rem', flexWrap: 'wrap' }}>
                  <Button
                    type="button"
                    variant="outline"
                    onClick={detectar}
                    disabled={detectando || enviandoDiagrama || (!formData.description.trim() && !diagrama)}
                    data-testid="detectar-escopo-btn"
                  >
                    {detectando
                      ? <><Loader2 className="w-4 h-4 mr-2 animate-spin" />Analisando texto e diagrama...</>
                      : <><Sparkles className="w-4 h-4 mr-2" />{deteccao ? 'Detectar de novo' : 'Detectar escopo automaticamente'}</>}
                  </Button>
                  <span style={{ fontSize: '0.8rem', color: 'var(--bmg-text-secondary)' }}>
                    Lê {diagrama ? `o texto e o diagrama "${diagrama.filename}"` : 'o texto (nenhum diagrama enviado)'}.
                    Cada sugestão precisa da sua confirmação.
                  </span>
                </div>

                {deteccao && (
                  <DeteccaoEscopo
                    resultado={deteccao}
                    decisoes={decisoes}
                    onDecidir={decidir}
                    desatualizada={textoDetectado !== JSON.stringify(camposDeTexto())}
                  />
                )}

                <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', padding: '1rem', border: '1px solid var(--bmg-border)', borderRadius: '8px' }}>
                  <Checkbox
                    id="cash_flow"
                    checked={formData.scope.has_cash_flow}
                    onCheckedChange={(checked) => setFormData({
                      ...formData,
                      scope: { ...formData.scope, has_cash_flow: checked }
                    })}
                    data-testid="cash-flow-checkbox"
                  />
                  <Label htmlFor="cash_flow" style={{ cursor: 'pointer', flex: 1 }}>
                    <div style={{ fontWeight: '600', marginBottom: '0.25rem' }}>Fluxo de Entrada/Saída de Dinheiro (Cash-In/Out)</div>
                    <div style={{ fontSize: '0.875rem', color: 'var(--bmg-text-secondary)' }}>Projeto envolve movimentação financeira</div>
                  </Label>
                </div>
                
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', padding: '1rem', border: '1px solid var(--bmg-border)', borderRadius: '8px' }}>
                  <Checkbox
                    id="external_access"
                    checked={formData.scope.has_external_access}
                    onCheckedChange={(checked) => setFormData({
                      ...formData,
                      scope: { ...formData.scope, has_external_access: checked }
                    })}
                    data-testid="external-access-checkbox"
                  />
                  <Label htmlFor="external_access" style={{ cursor: 'pointer', flex: 1 }}>
                    <div style={{ fontWeight: '600', marginBottom: '0.25rem' }}>Aplicação com Acesso Externo</div>
                    <div style={{ fontSize: '0.875rem', color: 'var(--bmg-text-secondary)' }}>Web, API, Mobile ou Rede acessível externamente</div>
                  </Label>
                </div>
                
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', padding: '1rem', border: '1px solid var(--bmg-border)', borderRadius: '8px' }}>
                  <Checkbox
                    id="auth_flow"
                    checked={formData.scope.has_auth_flow}
                    onCheckedChange={(checked) => setFormData({
                      ...formData,
                      scope: { ...formData.scope, has_auth_flow: checked }
                    })}
                    data-testid="auth-flow-checkbox"
                  />
                  <Label htmlFor="auth_flow" style={{ cursor: 'pointer', flex: 1 }}>
                    <div style={{ fontWeight: '600', marginBottom: '0.25rem' }}>Fluxo de Autenticação/Autorização</div>
                    <div style={{ fontSize: '0.875rem', color: 'var(--bmg-text-secondary)' }}>Projeto inclui mecanismos de autenticação ou autorização</div>
                  </Label>
                </div>
                
                <div>
                  <Label htmlFor="scope_description">Contexto Adicional do Escopo</Label>
                  <Textarea
                    id="scope_description"
                    maxLength={5000}
                    value={formData.scope.description}
                    onChange={(e) => setFormData({
                      ...formData,
                      scope: { ...formData.scope, description: e.target.value }
                    })}
                    placeholder="Descreva detalhes específicos do escopo..."
                    rows={3}
                    data-testid="scope-description-input"
                  />
                </div>
              </CardContent>
            </Card>

            {/* Architecture Details */}
            <Card data-testid="architecture-card">
              <CardHeader>
                <CardTitle>Detalhes Técnicos</CardTitle>
                <CardDescription>Descreva a arquitetura e componentes (um por linha)</CardDescription>
              </CardHeader>
              <CardContent style={{ display: 'grid', gap: '1.5rem' }}>
                <div>
                  <Label htmlFor="data_flow">Descrição do Data Flow Diagram (DFD)</Label>
                  <Textarea
                    id="data_flow"
                    maxLength={10000}
                    value={formData.data_flow_description || ''}
                    onChange={(e) => setFormData({ ...formData, data_flow_description: e.target.value })}
                    placeholder={`Descreva o fluxo de dados do sistema:\nEx: Cliente -> Frontend -> API Gateway -> Backend -> Database\nIncluir entradas externas, processos, armazenamento de dados e fluxos entre componentes`}
                    rows={6}
                    data-testid="data-flow-input"
                  />
                  <p style={{ fontSize: '0.75rem', color: 'var(--bmg-text-secondary)', marginTop: '0.5rem' }}>
                    O DFD ajuda a identificar pontos críticos de entrada/saída de dados e potenciais vetores de ataque
                  </p>
                </div>
                
                <div>
                  <Label htmlFor="components">Componentes de Arquitetura</Label>
                  <Textarea
                    id="components"
                    value={formData.architecture_components}
                    onChange={(e) => setFormData({ ...formData, architecture_components: e.target.value })}
                    placeholder={`API Gateway\nServiço de Autenticação\nBanco de Dados PostgreSQL\nRedis Cache\nKafka Message Broker`}
                    rows={5}
                    data-testid="components-input"
                  />
                </div>
                
                <div>
                  <Label htmlFor="integrations">Integrações Externas</Label>
                  <Textarea
                    id="integrations"
                    value={formData.integrations}
                    onChange={(e) => setFormData({ ...formData, integrations: e.target.value })}
                    placeholder={`Bacen (Banco Central)\nSerasa\nGateway de Pagamento\nServiço de SMS`}
                    rows={4}
                    data-testid="integrations-input"
                  />
                </div>
                
                <div>
                  <Label htmlFor="data_types">Tipos de Dados Manipulados</Label>
                  <Textarea
                    id="data_types"
                    value={formData.data_types}
                    onChange={(e) => setFormData({ ...formData, data_types: e.target.value })}
                    placeholder={`CPF/CNPJ\nDados Bancários\nDados de Transações Financeiras\nDados Pessoais (Nome, Email, Telefone)`}
                    rows={4}
                    data-testid="data-types-input"
                  />
                </div>
              </CardContent>
            </Card>

            {/* Diagram Upload */}
            <Card data-testid="diagram-upload-card">
              <CardHeader>
                <CardTitle>Diagrama de Arquitetura (Opcional)</CardTitle>
                <CardDescription>Faça upload do diagrama de arquitetura do projeto</CardDescription>
              </CardHeader>
              <CardContent>
                <div
                  {...getRootProps()}
                  style={{
                    border: '2px dashed var(--bmg-border)',
                    borderRadius: '8px',
                    padding: '3rem 2rem',
                    textAlign: 'center',
                    cursor: 'pointer',
                    transition: 'all 0.2s',
                    background: isDragActive ? '#FFF5F0' : 'white'
                  }}
                  data-testid="diagram-dropzone"
                >
                  <input {...getInputProps()} />
                  <Upload className="w-12 h-12" style={{ margin: '0 auto 1rem', color: 'var(--bmg-primary)' }} />
                  {enviandoDiagrama ? (
                    <p style={{ fontWeight: '600' }}><Loader2 className="w-4 h-4 mr-2 animate-spin" style={{ display: 'inline' }} />Enviando...</p>
                  ) : uploadedFile ? (
                    <div>
                      <FileText className="w-8 h-8" style={{ margin: '0 auto 0.5rem', color: 'var(--bmg-success)' }} />
                      <p style={{ fontWeight: '600', color: 'var(--bmg-text)' }}>{uploadedFile.name}</p>
                      <p style={{ fontSize: '0.875rem', color: 'var(--bmg-text-secondary)' }}>Arquivo carregado com sucesso</p>
                    </div>
                  ) : (
                    <div>
                      <p style={{ fontWeight: '600', marginBottom: '0.5rem' }}>Arraste e solte ou clique para selecionar</p>
                      <p style={{ fontSize: '0.875rem', color: 'var(--bmg-text-secondary)' }}>PNG, JPG, WEBP, SVG ou PDF (até 10 MB)</p>
                    </div>
                  )}
                </div>
              </CardContent>
            </Card>

            {/* Submit */}
            <div style={{ display: 'flex', gap: '1rem', justifyContent: 'flex-end' }}>
              <Button
                type="button"
                variant="outline"
                onClick={() => navigate('/')}
                disabled={loading}
                data-testid="cancel-btn"
              >
                Cancelar
              </Button>
              <Button
                type="submit"
                disabled={loading}
                style={{ background: 'var(--bmg-primary)' }}
                data-testid="create-project-btn"
              >
                {loading ? (
                  <>
                    <Loader2 className="w-5 h-5 mr-2 animate-spin" />
                    Criando...
                  </>
                ) : (
                  'Criar Projeto'
                )}
              </Button>
            </div>
          </div>
        </form>
        
        <div style={{ height: '4rem' }} />
      </div>
    </div>
  );
};

export default NewProject;