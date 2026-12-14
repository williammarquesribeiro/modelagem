import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { AlertTriangle, Coins, Info, RefreshCw } from 'lucide-react';
import { toast } from 'sonner';
import { mensagemDeErro } from '../lib/erro';

const BACKEND_URL = import.meta.env.REACT_APP_BACKEND_URL || '';
const API = `${BACKEND_URL}/api`;

// Custo da IA (E06): estimativa a partir dos preços do backend/.env, não a fatura da AWS.

const OPERACOES = { deteccao_escopo: 'Detecção do escopo' };

const numero = (v) => (v ?? 0).toLocaleString('pt-BR');

const dinheiro = (v, moeda = 'US$') => {
  if (v === null || v === undefined) return '—';
  const casas = Math.abs(v) < 1 ? 4 : 2;
  return `${moeda} ${v.toLocaleString('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas })}`;
};

const Tabela = ({ colunas, linhas, testid }) => (
  <div style={{ overflowX: 'auto' }}>
    <table style={{ width: '100%', fontSize: '0.85rem', borderCollapse: 'collapse' }} data-testid={testid}>
      <thead>
        <tr style={{ textAlign: 'left', borderBottom: '2px solid var(--bmg-border)' }}>
          {colunas.map((c) => <th key={c} style={{ padding: '0.5rem' }}>{c}</th>)}
        </tr>
      </thead>
      <tbody>
        {linhas.length === 0 && (
          <tr><td colSpan={colunas.length} style={{ padding: '0.5rem', color: 'var(--bmg-text-secondary)' }}>Nenhum uso neste mês.</td></tr>
        )}
        {linhas.map((l, i) => (
          <tr key={i} style={{ borderBottom: '1px solid var(--bmg-border)' }}>
            {l.map((v, j) => <td key={j} style={{ padding: '0.5rem' }}>{v}</td>)}
          </tr>
        ))}
      </tbody>
    </table>
  </div>
);

const CustoIA = () => {
  const [mes, setMes] = useState('');
  const [rel, setRel] = useState(null);
  const [carregando, setCarregando] = useState(false);

  const carregar = useCallback(async (m) => {
    setCarregando(true);
    try {
      const { data } = await axios.get(`${API}/admin/custo-ia`, { params: m ? { mes: m } : {} });
      setRel(data);
      setMes(data.mes);
    } catch (error) {
      toast.error(mensagemDeErro(error, 'Erro ao carregar o custo da IA'));
    } finally {
      setCarregando(false);
    }
  }, []);

  useEffect(() => { carregar(''); }, [carregar]);

  const emReais = (v) => (rel?.cotacao_brl && v !== null && v !== undefined ? dinheiro(v * rel.cotacao_brl, 'R$') : null);
  const comReais = (v) => (emReais(v) ? `${dinheiro(v)} (${emReais(v)})` : dinheiro(v));

  return (
    <Card style={{ marginTop: '2rem' }} data-testid="custo-ia-card">
      <CardHeader>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '1rem', flexWrap: 'wrap' }}>
          <div>
            <CardTitle style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}><Coins className="w-5 h-5" />Custo da IA</CardTitle>
            <CardDescription>Tokens e custo estimado pelos preços configurados no servidor (não é a fatura da AWS).</CardDescription>
          </div>
          <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
            <select value={mes} onChange={(e) => carregar(e.target.value)} disabled={!rel}
              style={{ border: '1px solid var(--bmg-border)', borderRadius: 6, padding: '0.4rem' }} data-testid="custo-ia-mes">
              {(rel?.meses || []).map((m) => <option key={m} value={m}>{m}</option>)}
            </select>
            <Button variant="outline" size="sm" onClick={() => carregar(mes)} disabled={carregando}>
              <RefreshCw className={`w-4 h-4 ${carregando ? 'animate-spin' : ''}`} />
            </Button>
          </div>
        </div>
      </CardHeader>
      {rel && (
        <CardContent style={{ display: 'grid', gap: '1.5rem' }}>
          {rel.ia_bloqueada_por_teto && (
            <div style={{ display: 'flex', gap: '0.5rem', padding: '0.75rem', borderRadius: 8, background: '#fef2f2', border: '2px solid #dc2626' }} data-testid="custo-ia-bloqueada">
              <AlertTriangle className="w-5 h-5" style={{ color: '#dc2626', flexShrink: 0 }} />
              Teto do mês atingido: a IA está desligada até o mês virar. A detecção segue só com as regras locais.
            </div>
          )}
          {!rel.ia_bloqueada_por_teto && rel.aviso_80 && (
            <div style={{ display: 'flex', gap: '0.5rem', padding: '0.75rem', borderRadius: 8, background: '#fffbeb', border: '1px solid #f59e0b' }} data-testid="custo-ia-aviso-80">
              <AlertTriangle className="w-5 h-5" style={{ color: '#b45309', flexShrink: 0 }} />
              O gasto do mês passou de 80% do teto.
            </div>
          )}
          {!rel.precos_usd_mtok && (
            <div style={{ display: 'flex', gap: '0.5rem', padding: '0.75rem', borderRadius: 8, background: '#f9fafb', border: '1px solid var(--bmg-border)', fontSize: '0.875rem' }}>
              <Info className="w-5 h-5" style={{ flexShrink: 0 }} />
              Preços não configurados: os tokens são contados, mas o custo fica em branco. Defina IA_PRECO_ENTRADA_USD_MTOK e
              IA_PRECO_SAIDA_USD_MTOK no backend/.env com os valores do contrato do Bedrock.
            </div>
          )}

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '1rem' }}>
            {[
              ['Gasto no mês', comReais(rel.gasto_usd)],
              ['Teto do mês', rel.teto_usd ? `${dinheiro(rel.teto_usd)} · ${rel.percentual_teto}% usado` : 'sem teto'],
              ['Chamadas à IA', numero(rel.totais.chamadas)],
              ['Tokens (entrada / saída)', `${numero(rel.totais.entrada + rel.totais.cache_leitura + rel.totais.cache_escrita)} / ${numero(rel.totais.saida)}`],
            ].map(([rotulo, valor]) => (
              <div key={rotulo} style={{ padding: '1rem', border: '1px solid var(--bmg-border)', borderRadius: 8 }}>
                <div style={{ fontSize: '0.8rem', color: 'var(--bmg-text-secondary)' }}>{rotulo}</div>
                <div style={{ fontSize: '1.15rem', fontWeight: 700 }} data-testid={`custo-ia-${rotulo}`}>{valor}</div>
              </div>
            ))}
          </div>

          <div>
            <div style={{ fontWeight: 600, marginBottom: '0.5rem' }}>Custo por análise</div>
            <Tabela testid="custo-ia-por-analise"
              colunas={['Operação', 'Modelo', 'Quantidade', 'Média', 'Mínimo', 'Máximo', 'Tokens médios (entrada / saída)']}
              linhas={rel.por_operacao.map((o) => [OPERACOES[o.operacao] || o.operacao, o.modelos, numero(o.quantidade),
                comReais(o.media), dinheiro(o.minimo), dinheiro(o.maximo), `${numero(o.media_entrada)} / ${numero(o.media_saida)}`])} />
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '1.5rem' }}>
            <div>
              <div style={{ fontWeight: 600, marginBottom: '0.5rem' }}>Por modelo</div>
              <Tabela colunas={['Modelo', 'Chamadas', 'Custo']}
                linhas={rel.por_modelo.map((g) => [g.modelo, numero(g.chamadas), dinheiro(g.sem_preco ? null : g.custo_usd)])} />
            </div>
            <div>
              <div style={{ fontWeight: 600, marginBottom: '0.5rem' }}>Por usuário</div>
              <Tabela colunas={['Usuário', 'Chamadas', 'Custo']}
                linhas={rel.por_usuario.map((g) => [g.usuario, numero(g.chamadas), dinheiro(g.sem_preco ? null : g.custo_usd)])} />
            </div>
          </div>

          <div>
            <div style={{ fontWeight: 600, marginBottom: '0.5rem' }}>Por projeto (os 20 mais caros)</div>
            <Tabela colunas={['Projeto', 'Chamadas', 'Custo']}
              linhas={rel.por_projeto.map((g) => [g.nome, numero(g.chamadas), dinheiro(g.sem_preco ? null : g.custo_usd)])} />
            <div style={{ fontSize: '0.75rem', color: 'var(--bmg-text-secondary)', marginTop: '0.5rem' }}>
              Detecções que não viraram projeto entram no total do mês, mas não nesta lista.
              {rel.precos_usd_mtok && ` Preços atuais por milhão de tokens: entrada ${dinheiro(rel.precos_usd_mtok.entrada)}, saída ${dinheiro(rel.precos_usd_mtok.saida)}.`}
            </div>
          </div>
        </CardContent>
      )}
    </Card>
  );
};

export default CustoIA;
