import { useEffect, useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { MailCheck, Loader2 } from 'lucide-react';
import { toast } from 'sonner';
import { mensagemDeErro } from '../lib/erro';

const BACKEND_URL = import.meta.env.REACT_APP_BACKEND_URL || '';
const API = `${BACKEND_URL}/api`;

// E13: página pública aberta pelo link do convite. Como na redefinição de senha (E08), o token vem no fragmento
// (#token=...), que o navegador não envia ao servidor nem grava no histórico de acesso; ao abrir, sai da barra.
const lerToken = () => {
  const token = new URLSearchParams(window.location.hash.replace(/^#/, '')).get('token') || '';
  if (window.location.hash) window.history.replaceState(null, '', window.location.pathname);
  return token;
};

const PERFIL = { admin: 'Administrador', user: 'Usuário' };

const AceitarConvite = () => {
  const navigate = useNavigate();
  const [token] = useState(lerToken);
  const [convite, setConvite] = useState(null);
  const [erro, setErro] = useState(token ? '' : 'Link incompleto. Abra o link exatamente como chegou no email ou peça um novo ao administrador.');
  const [senha, setSenha] = useState('');
  const [confirmacao, setConfirmacao] = useState('');
  const [enviando, setEnviando] = useState(false);

  useEffect(() => {
    if (!token) return;
    axios.post(`${API}/auth/convite`, { token })
      .then(({ data }) => setConvite(data))
      .catch((error) => setErro(mensagemDeErro(error, 'Convite inválido')));
  }, [token]);

  const enviar = async (e) => {
    e.preventDefault();
    if (senha.length < 8) {
      toast.error('A senha deve ter pelo menos 8 caracteres');
      return;
    }
    if (senha !== confirmacao) {
      toast.error('As senhas não conferem');
      return;
    }
    setEnviando(true);
    try {
      const { data } = await axios.post(`${API}/auth/aceitar-convite`, { token, new_password: senha });
      toast.success(data.message);
      navigate('/login', { replace: true });
    } catch (error) {
      toast.error(mensagemDeErro(error, 'Não foi possível aceitar o convite'));
    } finally {
      setEnviando(false);
    }
  };

  return (
    <div className="min-h-screen" style={{ background: 'linear-gradient(135deg, #FFF5F0 0%, #F5F5F5 100%)', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '2rem' }}>
      <Card style={{ maxWidth: '450px', width: '100%' }} data-testid="accept-invite-card">
        <CardHeader style={{ textAlign: 'center' }}>
          <div style={{ display: 'flex', justifyContent: 'center', marginBottom: '1rem' }}>
            <MailCheck className="w-14 h-14" style={{ color: 'var(--bmg-primary)' }} />
          </div>
          <CardTitle style={{ fontSize: '1.5rem', color: 'var(--bmg-secondary)' }}>Aceitar convite</CardTitle>
          <CardDescription>Crie sua senha. No primeiro acesso você vai configurar o 2FA com um aplicativo autenticador.</CardDescription>
        </CardHeader>
        <CardContent>
          {erro ? (
            <div style={{ textAlign: 'center', display: 'grid', gap: '1rem' }} data-testid="accept-invite-error">
              <p>{erro}</p>
              <Link to="/login" style={{ color: 'var(--bmg-primary)', fontWeight: 600 }}>Ir para o login</Link>
            </div>
          ) : !convite ? (
            <p style={{ textAlign: 'center' }}><Loader2 className="w-5 h-5 inline animate-spin" /> Conferindo o convite...</p>
          ) : (
            <form onSubmit={enviar} style={{ display: 'grid', gap: '1.25rem' }}>
              <div style={{ background: '#F5F5F5', borderRadius: '8px', padding: '0.75rem 1rem', fontSize: '0.875rem' }} data-testid="accept-invite-info">
                <div><strong>{convite.nome}</strong></div>
                <div>{convite.email}</div>
                <div>Perfil: {PERFIL[convite.perfil] || convite.perfil}</div>
              </div>
              <div>
                <Label htmlFor="senha-convite">Senha</Label>
                <Input id="senha-convite" type="password" autoComplete="new-password" value={senha}
                  onChange={(e) => setSenha(e.target.value)} placeholder="Mínimo 8 caracteres" data-testid="accept-invite-password" />
              </div>
              <div>
                <Label htmlFor="senha-convite-confirmacao">Confirme a senha</Label>
                <Input id="senha-convite-confirmacao" type="password" autoComplete="new-password" value={confirmacao}
                  onChange={(e) => setConfirmacao(e.target.value)} data-testid="accept-invite-confirm" />
              </div>
              <Button type="submit" disabled={enviando} style={{ background: 'var(--bmg-primary)' }} data-testid="accept-invite-submit">
                {enviando ? <><Loader2 className="w-5 h-5 mr-2 animate-spin" />Criando conta...</> : 'Criar conta'}
              </Button>
            </form>
          )}
        </CardContent>
      </Card>
    </div>
  );
};

export default AceitarConvite;
