import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { ScrollText, RefreshCw } from 'lucide-react';
import { toast } from 'sonner';

const BACKEND_URL = import.meta.env.REACT_APP_BACKEND_URL || '';
const API = `${BACKEND_URL}/api`;

// Nomes legíveis dos eventos gravados pelo backend (auditoria.py).
const EVENTOS = {
  login: 'Login',
  login_falha: 'Falha de login',
  login_bloqueado: 'Login bloqueado (muitas tentativas)',
  login_senha_ok_aguarda_2fa: 'Senha correta, aguardando 2FA',
  '2fa_falha': 'Código 2FA inválido',
  '2fa_bloqueado': '2FA bloqueado (muitas tentativas)',
  '2fa_ativado': '2FA ativado',
  '2fa_desativado': '2FA desativado',
  logout: 'Saída',
  cadastro: 'Cadastro',
  senha_alterada: 'Troca de senha',
  admin_usuario_criado: 'Admin criou usuário',
  admin_usuario_editado: 'Admin editou usuário',
  admin_senha_resetada: 'Admin resetou senha',
  admin_usuario_excluido: 'Admin excluiu usuário',
  projeto_criado: 'Projeto criado',
  projeto_excluido: 'Projeto excluído',
  laudo_baixado: 'Laudo baixado',
  diagrama_enviado: 'Diagrama enviado',
  escopo_detectado: 'Escopo detectado (regras/IA)',
  analise_gerada: 'Análise gerada (rascunho)',
  analise_item_removido: 'Item removido da análise',
  analise_editada: 'Análise editada',
  analise_aprovada: 'Análise aprovada',
  '2fa_desativacao_recusada': 'Desativação do 2FA recusada',
  acesso_negado: 'Acesso negado (403)',
  acesso_nao_autenticado: 'Acesso sem sessão (401)',
  sessao_expirada_inatividade: 'Sessão expirada por inatividade',
};

const MOTIVOS = {
  sem_conta: 'email sem conta',
  senha_errada: 'senha errada',
  conta_desativada: 'conta desativada',
  senha_atual_errada: 'senha atual errada',
  codigo: 'código errado',
  token_temporario: 'sessão de 2FA expirada',
};

const formatar = (iso) =>
  new Date(iso).toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit' });

const resumoDetalhes = (detalhes) => {
  if (!detalhes) return '';
  const partes = [];
  if (detalhes.motivo) partes.push(MOTIVOS[detalhes.motivo] || detalhes.motivo);
  if (detalhes.com_2fa) partes.push('com 2FA');
  if (detalhes.role) partes.push(`função: ${detalhes.role}`);
  if (detalhes.name) partes.push(`nome: ${detalhes.name}`);
  if (detalhes.is_active === false) partes.push('desativado');
  if (detalhes.is_active === true) partes.push('reativado');
  if (detalhes.modo) partes.push(detalhes.modo === 'regras_e_agente' ? `regras e IA (${detalhes.modelo})` : 'só regras');
  if (detalhes.tentativas_nao_registradas_na_janela_anterior) {
    partes.push(`+${detalhes.tentativas_nao_registradas_na_janela_anterior} tentativa(s) do mesmo IP nos ${detalhes.janela_minutos} min anteriores`);
  }
  return partes.join(' · ');
};

const AuditTrail = () => {
  const [registros, setRegistros] = useState([]);
  const [carregando, setCarregando] = useState(false);
  const [ator, setAtor] = useState('');
  const [soFalhas, setSoFalhas] = useState(false);
  const [soNegados, setSoNegados] = useState(false);

  const carregar = useCallback(async () => {
    setCarregando(true);
    try {
      const params = { limit: 200 };
      if (ator.trim()) params.ator = ator.trim();
      if (soFalhas) params.so_falhas = true;
      if (soNegados) params.so_acessos_negados = true;
      const response = await axios.get(`${API}/admin/audit`, { params });
      setRegistros(response.data);
    } catch (error) {
      toast.error('Erro ao carregar a auditoria');
    } finally {
      setCarregando(false);
    }
  }, [ator, soFalhas, soNegados]);

  useEffect(() => {
    carregar();
    // Recarrega só ao trocar os filtros de caixa; o filtro por email é aplicado no botão.
  }, [soFalhas, soNegados]);

  return (
    <Card style={{ marginTop: '2rem' }} data-testid="audit-card">
      <CardHeader>
        <CardTitle style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <ScrollText className="w-5 h-5" style={{ color: 'var(--bmg-primary)' }} />
          Auditoria
        </CardTitle>
        <CardDescription>Logins, falhas, acessos negados, ações de administradores, análises e laudos (mais recentes primeiro).</CardDescription>
      </CardHeader>
      <CardContent>
        <form
          onSubmit={(e) => { e.preventDefault(); carregar(); }}
          style={{ display: 'flex', gap: '1rem', alignItems: 'center', flexWrap: 'wrap', marginBottom: '1rem' }}
        >
          <Input
            placeholder="Filtrar por email"
            value={ator}
            onChange={(e) => setAtor(e.target.value)}
            style={{ maxWidth: '280px' }}
            data-testid="audit-filter-email"
          />
          <label style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: '0.875rem' }}>
            <input type="checkbox" checked={soFalhas} onChange={(e) => setSoFalhas(e.target.checked)} data-testid="audit-only-failures" />
            Só falhas
          </label>
          <label style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: '0.875rem' }}>
            <input type="checkbox" checked={soNegados} onChange={(e) => setSoNegados(e.target.checked)} data-testid="audit-only-denied" />
            Só acessos negados
          </label>
          <Button type="submit" variant="outline" disabled={carregando} data-testid="audit-refresh-btn">
            <RefreshCw className={`w-4 h-4 mr-2 ${carregando ? 'animate-spin' : ''}`} />
            Atualizar
          </Button>
        </form>

        {registros.length === 0 ? (
          <p style={{ color: 'var(--bmg-text-secondary)', fontSize: '0.875rem' }}>
            {carregando ? 'Carregando…' : 'Nenhum registro encontrado.'}
          </p>
        ) : (
          <div style={{ overflowX: 'auto', maxHeight: '480px', overflowY: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.8125rem' }}>
              <thead>
                <tr style={{ textAlign: 'left', borderBottom: '2px solid #E0E0E0', position: 'sticky', top: 0, background: 'white' }}>
                  <th style={{ padding: '0.5rem' }}>Quando</th>
                  <th style={{ padding: '0.5rem' }}>Evento</th>
                  <th style={{ padding: '0.5rem' }}>Quem</th>
                  <th style={{ padding: '0.5rem' }}>Alvo</th>
                  <th style={{ padding: '0.5rem' }}>IP</th>
                  <th style={{ padding: '0.5rem' }}>Detalhes</th>
                </tr>
              </thead>
              <tbody>
                {registros.map((r, i) => (
                  <tr key={`${r.quando}-${i}`} style={{ borderBottom: '1px solid #F0F0F0', background: r.sucesso ? 'transparent' : '#FEF2F2' }}>
                    <td style={{ padding: '0.5rem', whiteSpace: 'nowrap' }}>{formatar(r.quando)}</td>
                    <td style={{ padding: '0.5rem', color: r.sucesso ? 'inherit' : '#B91C1C', fontWeight: r.sucesso ? 400 : 600 }}>
                      {EVENTOS[r.evento] || r.evento}
                    </td>
                    <td style={{ padding: '0.5rem' }}>{r.ator || '—'}</td>
                    <td style={{ padding: '0.5rem' }}>{r.alvo && r.alvo !== r.ator ? r.alvo : '—'}</td>
                    <td style={{ padding: '0.5rem', whiteSpace: 'nowrap' }}>{r.ip || '—'}</td>
                    <td style={{ padding: '0.5rem', color: 'var(--bmg-text-secondary)' }}>{resumoDetalhes(r.detalhes)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  );
};

export default AuditTrail;
