import { Button } from '@/components/ui/button';
import { AlertTriangle, CheckCircle2, FileText, Image as ImageIcon, Info, XCircle } from 'lucide-react';

// Resultado da detecção do escopo (E04): divergências no topo, uma sugestão por tipo com a evidência e a origem,
// e os botões de decisão. Nada é salvo sem uma decisão em cada item (o backend também confere).

const CONFIANCA = {
  alta: { texto: 'Confiança alta: texto e diagrama concordam', cor: '#15803d', fundo: '#f0fdf4' },
  a_confirmar: { texto: 'A confirmar: só uma das fontes mostra', cor: '#b45309', fundo: '#fffbeb' },
  nao_encontrado: { texto: 'Nada encontrado: marque a caixa abaixo se ainda assim se aplica', cor: '#6b7280', fundo: '#f9fafb' },
};

const ROTULO_FONTE = { regra: 'regra local', ia: 'IA' };
const EXPOSTO = { sim: 'exposto', nao: 'interno', a_confirmar: 'exposição a confirmar' };
const DINHEIRO = { cash_in: 'cash-in', cash_out: 'cash-out', nenhum: 'sem dinheiro', a_confirmar: 'dinheiro a confirmar' };

export const refsObrigatorias = (resultado) => [
  ...resultado.sugestoes.filter((s) => s.confianca !== 'nao_encontrado').map((s) => s.tipo),
  ...resultado.divergencias.map((d) => d.id),
];

const Evidencia = ({ e }) => (
  <li style={{ display: 'flex', gap: '0.5rem', alignItems: 'flex-start', fontSize: '0.875rem', padding: '0.35rem 0' }}>
    {e.origem === 'diagrama'
      ? <ImageIcon className="w-4 h-4" style={{ flexShrink: 0, marginTop: 2, color: '#2563eb' }} />
      : <FileText className="w-4 h-4" style={{ flexShrink: 0, marginTop: 2, color: '#7c3aed' }} />}
    <div>
      <span style={{ fontWeight: 600 }}>{e.local}</span>
      <span style={{ color: 'var(--bmg-text-secondary)' }}> · {ROTULO_FONTE[e.fonte] || e.fonte}</span>
      <div style={{ fontStyle: 'italic' }}>“{e.trecho}”</div>
      {e.descricao && <div style={{ color: 'var(--bmg-text-secondary)' }}>{e.descricao}</div>}
    </div>
  </li>
);

const Decisao = ({ valor, onDecidir, rotuloConfirmar = 'Confirmar', rotuloDescartar = 'Descartar', testid }) => (
  <div style={{ display: 'flex', gap: '0.5rem', flexShrink: 0 }}>
    <Button type="button" size="sm" variant={valor === 'confirmado' ? 'default' : 'outline'}
      style={valor === 'confirmado' ? { background: '#15803d' } : undefined}
      onClick={() => onDecidir('confirmado')} data-testid={`${testid}-confirmar`}>
      <CheckCircle2 className="w-4 h-4 mr-1" />{rotuloConfirmar}
    </Button>
    <Button type="button" size="sm" variant={valor === 'descartado' ? 'default' : 'outline'}
      style={valor === 'descartado' ? { background: '#6b7280' } : undefined}
      onClick={() => onDecidir('descartado')} data-testid={`${testid}-descartar`}>
      <XCircle className="w-4 h-4 mr-1" />{rotuloDescartar}
    </Button>
  </div>
);

const DeteccaoEscopo = ({ resultado, decisoes, onDecidir, desatualizada }) => {
  const pendentes = refsObrigatorias(resultado).filter((r) => !decisoes[r]);
  const { ia } = resultado;

  return (
    <div style={{ display: 'grid', gap: '1rem' }} data-testid="deteccao-resultado">
      {desatualizada && (
        <div style={{ display: 'flex', gap: '0.5rem', padding: '0.75rem', borderRadius: 8, background: '#fffbeb', border: '1px solid #f59e0b', fontSize: '0.875rem' }}>
          <Info className="w-4 h-4" style={{ flexShrink: 0, marginTop: 2 }} />
          O texto mudou depois da detecção. Rode a detecção de novo para as sugestões refletirem o texto atual.
        </div>
      )}

      {resultado.avisos.length > 0 && (
        <div style={{ padding: '0.75rem', borderRadius: 8, background: '#fffbeb', border: '1px solid #f59e0b', fontSize: '0.875rem' }} data-testid="deteccao-avisos">
          {resultado.avisos.map((a) => (
            <div key={a} style={{ display: 'flex', gap: '0.5rem' }}>
              <AlertTriangle className="w-4 h-4" style={{ flexShrink: 0, marginTop: 2, color: '#b45309' }} />{a}
            </div>
          ))}
        </div>
      )}

      {resultado.divergencias.map((d) => (
        <div key={d.id} style={{ padding: '1rem', borderRadius: 8, border: '2px solid #dc2626', background: '#fef2f2' }} data-testid={`divergencia-${d.id}`}>
          <div style={{ display: 'flex', justifyContent: 'space-between', gap: '1rem', alignItems: 'flex-start' }}>
            <div>
              <div style={{ fontWeight: 700, color: '#b91c1c', display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
                <AlertTriangle className="w-5 h-5" /> Divergência entre as fontes
              </div>
              <div style={{ marginTop: '0.25rem' }}>{d.descricao}</div>
            </div>
            <Decisao valor={decisoes[d.id]} onDecidir={(v) => onDecidir(d.id, v)}
              rotuloConfirmar="Ciente, procede" rotuloDescartar="Não procede" testid={`divergencia-${d.id}`} />
          </div>
          <ul style={{ marginTop: '0.5rem' }}>{d.evidencias.map((e, i) => <Evidencia key={i} e={e} />)}</ul>
        </div>
      ))}

      {resultado.sugestoes.map((s) => {
        const c = CONFIANCA[s.confianca];
        return (
          <div key={s.tipo} style={{ padding: '1rem', borderRadius: 8, border: `1px solid ${c.cor}`, background: c.fundo }} data-testid={`sugestao-${s.tipo}`}>
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: '1rem', alignItems: 'flex-start' }}>
              <div>
                <div style={{ fontWeight: 600 }}>{s.rotulo}</div>
                <div style={{ fontSize: '0.8rem', color: c.cor, fontWeight: 600 }}>{c.texto}</div>
              </div>
              {s.confianca !== 'nao_encontrado' && (
                <Decisao valor={decisoes[s.tipo]} onDecidir={(v) => onDecidir(s.tipo, v)} testid={`sugestao-${s.tipo}`} />
              )}
            </div>
            {s.evidencias.length > 0 && (
              <ul style={{ marginTop: '0.5rem' }}>{s.evidencias.map((e, i) => <Evidencia key={i} e={e} />)}</ul>
            )}
          </div>
        );
      })}

      {resultado.fluxos.length > 0 && (
        <div>
          <div style={{ fontWeight: 600, marginBottom: '0.5rem' }}>Fluxos encontrados</div>
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', fontSize: '0.8rem', borderCollapse: 'collapse' }} data-testid="deteccao-fluxos">
              <thead>
                <tr style={{ textAlign: 'left', borderBottom: '1px solid var(--bmg-border)' }}>
                  <th style={{ padding: '0.4rem' }}>Fluxo</th><th>Origem → destino</th><th>Entrada</th>
                  <th>Autenticação</th><th>Exposição</th><th>Dinheiro</th><th>Fonte</th>
                </tr>
              </thead>
              <tbody>
                {resultado.fluxos.map((f, i) => (
                  <tr key={i} style={{ borderBottom: '1px solid var(--bmg-border)' }} title={f.trecho}>
                    <td style={{ padding: '0.4rem' }}>{f.nome || '—'}</td>
                    <td>{f.origem_fluxo || '?'} → {f.destino || '?'}</td>
                    <td>{f.ponto_de_entrada || '—'}</td>
                    <td>{f.autenticacao || '—'}</td>
                    <td>{EXPOSTO[f.exposto]}</td>
                    <td>{DINHEIRO[f.dinheiro]}</td>
                    <td>{f.fonte === 'diagrama' ? 'diagrama' : f.local}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div style={{ fontSize: '0.75rem', color: 'var(--bmg-text-secondary)' }}>
        Lido por: {ia.usada ? `regras locais e IA (${ia.modelo}, ${ia.versao_prompt})` : 'regras locais'}
        {resultado.uso?.chamadas > 0 && (
          ` · ${(resultado.uso.entrada + resultado.uso.cache_leitura + resultado.uso.cache_escrita).toLocaleString('pt-BR')} tokens de entrada, `
          + `${resultado.uso.saida.toLocaleString('pt-BR')} de saída`
          + (resultado.uso.custo_usd !== null ? ` (US$ ${resultado.uso.custo_usd.toLocaleString('pt-BR', { minimumFractionDigits: 4, maximumFractionDigits: 4 })})` : '')
        )}
        {pendentes.length > 0
          ? <span style={{ color: '#b45309', fontWeight: 600 }}> · Falta decidir {pendentes.length} item(ns)</span>
          : <span style={{ color: '#15803d', fontWeight: 600 }}> · Todos os itens decididos</span>}
      </div>
    </div>
  );
};

export default DeteccaoEscopo;
