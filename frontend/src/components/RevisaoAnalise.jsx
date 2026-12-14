import { useState, useEffect } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { AlertTriangle, CheckCircle2, FileEdit, Trash2 } from 'lucide-react';
import { toast } from 'sonner';
import { mensagemDeErro } from '../lib/erro';

const BACKEND_URL = import.meta.env.REACT_APP_BACKEND_URL || '';
const API = `${BACKEND_URL}/api`;

// E05: a análise nasce como rascunho. O analista remove o que o agente sugeriu e não procede, ajusta resumo e
// recomendações e aprova. Itens das regras são o piso e não podem ser removidos. Aprovada, a análise vai para o PDF.

const data = (iso) => (iso ? new Date(iso).toLocaleString('pt-BR') : '');

export const OrigemItem = ({ item, emRascunho, onRemover }) => {
  if (!item?.origem) return null;
  const agente = item.origem === 'agente';
  return (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
      <span
        title={agente ? 'Proposto pela IA' : 'Motor de regras: piso obrigatório da análise'}
        style={{ padding: '0.15rem 0.6rem', borderRadius: 12, fontSize: '0.7rem', fontWeight: 700,
          background: agente ? '#DBEAFE' : '#F3F4F6', color: agente ? '#1D4ED8' : '#4B5563' }}
        data-testid={`origem-${item.id}`}
      >
        {agente ? 'Agente' : 'Regras'}
      </span>
      {agente && emRascunho && onRemover && (
        <Button type="button" variant="ghost" size="sm" style={{ height: 24, padding: '0 0.4rem', color: '#B91C1C' }}
          onClick={(e) => { e.stopPropagation(); onRemover(item.id); }} data-testid={`remover-${item.id}`}
          title="Remover da análise (não procede)">
          <Trash2 className="w-4 h-4" />
        </Button>
      )}
    </span>
  );
};

export const criarRemoverItem = (projectId, onAtualizar) => async (itemId) => {
  if (!window.confirm('Remover este item sugerido pela IA da análise?')) return;
  try {
    await axios.post(`${API}/projects/${projectId}/analise/remover`, { itens: [itemId] });
    toast.success('Item removido do rascunho');
    onAtualizar();
  } catch (error) {
    toast.error(mensagemDeErro(error, 'Erro ao remover o item'));
  }
};

const RevisaoAnalise = ({ project, onAtualizar }) => {
  const meta = project.analise_meta || {};
  const rascunho = project.analise_status === 'rascunho';
  const [editando, setEditando] = useState(false);
  const [resumo, setResumo] = useState('');
  const [recomendacoes, setRecomendacoes] = useState('');
  const [salvando, setSalvando] = useState(false);

  useEffect(() => {
    setResumo(project.analysis?.summary || '');
    setRecomendacoes(project.analysis?.final_recommendations || '');
  }, [project.analysis?.summary, project.analysis?.final_recommendations]);

  if (!project.analysis || !project.analise_status) return null;

  const origem = meta.modo === 'regras_e_agente'
    ? `regras e agente de IA (${meta.modelo}, ${meta.versao_prompt})`
    : 'regras (sem IA)';

  const salvarTextos = async () => {
    setSalvando(true);
    try {
      await axios.put(`${API}/projects/${project.id}/analise/textos`, { summary: resumo, final_recommendations: recomendacoes });
      toast.success('Textos atualizados');
      setEditando(false);
      onAtualizar();
    } catch (error) {
      toast.error(mensagemDeErro(error, 'Erro ao salvar'));
    } finally {
      setSalvando(false);
    }
  };

  const aprovar = async () => {
    if (!window.confirm('Aprovar a análise? Depois de aprovada ela não muda; para revisar de novo será preciso gerar outra.')) return;
    try {
      await axios.post(`${API}/projects/${project.id}/analise/aprovar`);
      toast.success('Análise aprovada: o laudo em PDF está liberado');
      onAtualizar();
    } catch (error) {
      toast.error(mensagemDeErro(error, 'Erro ao aprovar'));
    }
  };

  if (!rascunho) {
    return (
      <div className="no-print" style={{ display: 'flex', gap: '0.75rem', alignItems: 'center', padding: '1rem', marginBottom: '1.5rem',
        borderRadius: 8, background: '#F0FDF4', border: '1px solid #15803D' }} data-testid="analise-aprovada">
        <CheckCircle2 className="w-5 h-5" style={{ color: '#15803D', flexShrink: 0 }} />
        <div style={{ fontSize: '0.9rem' }}>
          <strong>Análise aprovada</strong> por {meta.aprovada_por} em {data(meta.aprovada_em)}.
          {' '}Gerada por {origem} em {data(meta.gerada_em)}.
          {meta.itens_removidos > 0 && ` ${meta.itens_removidos} item(ns) da IA removido(s) na revisão.`}
        </div>
      </div>
    );
  }

  return (
    <div className="no-print" style={{ padding: '1.25rem', marginBottom: '1.5rem', borderRadius: 8, background: '#FFFBEB',
      border: '2px solid #F59E0B', display: 'grid', gap: '0.75rem' }} data-testid="analise-rascunho">
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: '1rem', alignItems: 'flex-start', flexWrap: 'wrap' }}>
        <div>
          <div style={{ fontWeight: 700, fontSize: '1.05rem', display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
            <FileEdit className="w-5 h-5" /> Rascunho: revise antes de aprovar
          </div>
          <div style={{ fontSize: '0.875rem', color: 'var(--bmg-text-secondary)', marginTop: '0.25rem' }}>
            Gerada por {origem} em {data(meta.gerada_em)}. Itens marcados como <strong>Agente</strong> podem ser removidos
            se não procedem; os marcados como <strong>Regras</strong> são o piso e ficam. O PDF só sai depois da aprovação.
          </div>
        </div>
        <div style={{ display: 'flex', gap: '0.5rem' }}>
          <Button variant="outline" onClick={() => setEditando(!editando)} data-testid="editar-textos-btn">
            <FileEdit className="w-4 h-4 mr-2" />{editando ? 'Fechar edição' : 'Editar resumo e recomendações'}
          </Button>
          <Button onClick={aprovar} style={{ background: '#15803D' }} data-testid="aprovar-analise-btn">
            <CheckCircle2 className="w-4 h-4 mr-2" />Aprovar análise
          </Button>
        </div>
      </div>

      {(meta.avisos || []).map((a) => (
        <div key={a} style={{ display: 'flex', gap: '0.5rem', fontSize: '0.875rem' }}>
          <AlertTriangle className="w-4 h-4" style={{ color: '#B45309', flexShrink: 0, marginTop: 2 }} />{a}
        </div>
      ))}

      {editando && (
        <div style={{ display: 'grid', gap: '0.75rem' }}>
          <div>
            <div style={{ fontWeight: 600, fontSize: '0.875rem', marginBottom: '0.25rem' }}>Sumário executivo</div>
            <Textarea rows={4} maxLength={5000} value={resumo} onChange={(e) => setResumo(e.target.value)} data-testid="editar-resumo" />
          </div>
          <div>
            <div style={{ fontWeight: 600, fontSize: '0.875rem', marginBottom: '0.25rem' }}>Recomendações finais</div>
            <Textarea rows={4} maxLength={5000} value={recomendacoes} onChange={(e) => setRecomendacoes(e.target.value)} data-testid="editar-recomendacoes" />
          </div>
          <div><Button onClick={salvarTextos} disabled={salvando} data-testid="salvar-textos-btn">Salvar textos</Button></div>
        </div>
      )}
    </div>
  );
};

export default RevisaoAnalise;
