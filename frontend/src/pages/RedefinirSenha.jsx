import { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { KeyRound, Loader2 } from 'lucide-react';
import { toast } from 'sonner';
import { mensagemDeErro } from '../lib/erro';

const BACKEND_URL = import.meta.env.REACT_APP_BACKEND_URL || '';
const API = `${BACKEND_URL}/api`;

// E08: página pública aberta pelo link do e-mail. O token vem no fragmento (#token=...), que o navegador não envia
// ao servidor nem grava no histórico de acesso; ao abrir, ele sai da barra de endereço.
const lerToken = () => {
  const token = new URLSearchParams(window.location.hash.replace(/^#/, '')).get('token') || '';
  if (window.location.hash) window.history.replaceState(null, '', window.location.pathname);
  return token;
};

const RedefinirSenha = () => {
  const navigate = useNavigate();
  const [token] = useState(lerToken);
  const [senha, setSenha] = useState('');
  const [confirmacao, setConfirmacao] = useState('');
  const [enviando, setEnviando] = useState(false);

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
      const { data } = await axios.post(`${API}/auth/redefinir-senha`, { token, new_password: senha });
      toast.success(data.message);
      navigate('/login', { replace: true });
    } catch (error) {
      toast.error(mensagemDeErro(error, 'Não foi possível redefinir a senha'));
    } finally {
      setEnviando(false);
    }
  };

  return (
    <div className="min-h-screen" style={{ background: 'linear-gradient(135deg, #FFF5F0 0%, #F5F5F5 100%)', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '2rem' }}>
      <Card style={{ maxWidth: '450px', width: '100%' }} data-testid="reset-password-card">
        <CardHeader style={{ textAlign: 'center' }}>
          <div style={{ display: 'flex', justifyContent: 'center', marginBottom: '1rem' }}>
            <KeyRound className="w-14 h-14" style={{ color: 'var(--bmg-primary)' }} />
          </div>
          <CardTitle style={{ fontSize: '1.5rem', color: 'var(--bmg-secondary)' }}>Criar senha nova</CardTitle>
          <CardDescription>O link recebido por e-mail vale por 30 minutos e funciona uma única vez.</CardDescription>
        </CardHeader>
        <CardContent>
          {!token ? (
            <div style={{ textAlign: 'center', display: 'grid', gap: '1rem' }} data-testid="reset-password-no-token">
              <p>Link incompleto. Abra o link exatamente como chegou no e-mail ou peça um novo ao administrador.</p>
              <Link to="/login" style={{ color: 'var(--bmg-primary)', fontWeight: 600 }}>Ir para o login</Link>
            </div>
          ) : (
            <form onSubmit={enviar} style={{ display: 'grid', gap: '1.25rem' }}>
              <div>
                <Label htmlFor="senha-nova">Senha nova</Label>
                <Input id="senha-nova" type="password" autoComplete="new-password" value={senha}
                  onChange={(e) => setSenha(e.target.value)} placeholder="Mínimo 8 caracteres" data-testid="reset-new-password" />
              </div>
              <div>
                <Label htmlFor="senha-confirmacao">Confirme a senha nova</Label>
                <Input id="senha-confirmacao" type="password" autoComplete="new-password" value={confirmacao}
                  onChange={(e) => setConfirmacao(e.target.value)} data-testid="reset-confirm-password" />
              </div>
              <Button type="submit" disabled={enviando} style={{ background: 'var(--bmg-primary)' }} data-testid="reset-submit-btn">
                {enviando ? <><Loader2 className="w-5 h-5 mr-2 animate-spin" />Salvando...</> : 'Salvar senha nova'}
              </Button>
              <p style={{ fontSize: '0.8rem', color: 'var(--bmg-text-secondary)', textAlign: 'center' }}>
                Ao salvar, as sessões abertas com a senha antiga são encerradas.
              </p>
            </form>
          )}
        </CardContent>
      </Card>
    </div>
  );
};

export default RedefinirSenha;
