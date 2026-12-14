import { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Shield, Loader2, Lock } from 'lucide-react';
import { toast } from 'sonner';
import { mensagemDeErro } from '../lib/erro';

const Login = () => {
  const navigate = useNavigate();
  const { login, verify2FA, completeLogin, cadastroPublico, motivoSaida } = useAuth();
  const [loading, setLoading] = useState(false);
  const [requires2FA, setRequires2FA] = useState(false);
  const [tempToken, setTempToken] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [totpToken, setTotpToken] = useState('');

  const handleLogin = async (e) => {
    e.preventDefault();
    
    if (!email || !password) {
      toast.error('Preencha email e senha');
      return;
    }

    setLoading(true);
    try {
      const response = await login(email, password);
      
      if (response.requires_2fa) {
        setTempToken(response.temp_token || '');
        setRequires2FA(true);
        toast.success(response.message);
      } else {
        completeLogin(response.user);
        toast.success('Login realizado com sucesso');
        navigate('/');
      }
    } catch (error) {
      console.error('Login error:', error);
      toast.error(mensagemDeErro(error, 'Erro ao fazer login'));
    } finally {
      setLoading(false);
    }
  };

  const handle2FAVerification = async (e) => {
    e.preventDefault();
    
    if (!totpToken || totpToken.length !== 6) {
      toast.error('Digite o código de 6 dígitos');
      return;
    }

    setLoading(true);
    try {
      await verify2FA(email, totpToken, tempToken);
      toast.success('Autenticação concluída');
      navigate('/');
    } catch (error) {
      console.error('2FA error:', error);
      toast.error(mensagemDeErro(error, 'Código inválido'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen" style={{ background: 'linear-gradient(135deg, #FFF5F0 0%, #F5F5F5 100%)', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '2rem' }}>
      <Card style={{ maxWidth: '450px', width: '100%' }} data-testid="login-card">
        <CardHeader style={{ textAlign: 'center' }}>
          <div style={{ display: 'flex', justifyContent: 'center', marginBottom: '1rem' }}>
            <Shield className="w-16 h-16" style={{ color: 'var(--bmg-primary)' }} />
          </div>
          <CardTitle style={{ fontSize: '1.75rem', color: 'var(--bmg-secondary)' }}>
            {requires2FA ? 'Autenticação de Dois Fatores' : 'Sistema de Modelagem de Ameaças'}
          </CardTitle>
          <CardDescription>
            {requires2FA ? 'Digite o código do Google Authenticator' : 'Banco BMG - Login Seguro'}
          </CardDescription>
        </CardHeader>
        <CardContent>
          {motivoSaida === 'inatividade' && !requires2FA && (
            <div role="status" data-testid="aviso-sessao-expirada"
              style={{ marginBottom: '1.25rem', padding: '0.75rem 1rem', borderRadius: '0.5rem',
                background: '#FEF3C7', border: '1px solid #FCD34D', color: '#92400E', fontSize: '0.9rem' }}>
              Sua sessão expirou por inatividade. Entre novamente.
            </div>
          )}
          {!requires2FA ? (
            <form onSubmit={handleLogin} style={{ display: 'grid', gap: '1.5rem' }}>
              <div>
                <Label htmlFor="email">Email</Label>
                <Input
                  id="email"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="seu.email@bancobmg.com.br"
                  autoComplete="username"
                  required
                  data-testid="email-input"
                />
              </div>
              
              <div>
                <Label htmlFor="password">Senha</Label>
                <Input
                  id="password"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  autoComplete="current-password"
                  required
                  data-testid="password-input"
                />
              </div>

              <Button
                type="submit"
                disabled={loading}
                style={{ background: 'var(--bmg-primary)', width: '100%' }}
                data-testid="login-btn"
              >
                {loading ? (
                  <>
                    <Loader2 className="w-5 h-5 mr-2 animate-spin" />
                    Entrando...
                  </>
                ) : (
                  'Entrar'
                )}
              </Button>

              <div style={{ textAlign: 'center', fontSize: '0.875rem' }}>
                <span style={{ color: 'var(--bmg-text-secondary)' }}>Não tem uma conta? </span>
                {cadastroPublico ? (
                  <Link to="/register" style={{ color: 'var(--bmg-primary)', fontWeight: '600' }}>
                    Cadastre-se
                  </Link>
                ) : (
                  <span style={{ color: 'var(--bmg-text-secondary)' }}>Peça o acesso a um administrador.</span>
                )}
              </div>
            </form>
          ) : (
            <form onSubmit={handle2FAVerification} style={{ display: 'grid', gap: '1.5rem' }}>
              <div style={{ textAlign: 'center', padding: '1rem', background: '#FFF5F0', borderRadius: '8px' }}>
                <Lock className="w-12 h-12" style={{ margin: '0 auto 1rem', color: 'var(--bmg-primary)' }} />
                <p style={{ fontSize: '0.875rem', color: 'var(--bmg-text-secondary)' }}>
                  Abra o Google Authenticator ou Authy e digite o código de 6 dígitos
                </p>
              </div>

              <div>
                <Label htmlFor="totp">Código de Verificação</Label>
                <Input
                  id="totp"
                  type="text"
                  value={totpToken}
                  onChange={(e) => setTotpToken(e.target.value.replace(/\D/g, '').substring(0, 6))}
                  placeholder="000000"
                  autoComplete="one-time-code"
                  inputMode="numeric"
                  maxLength={6}
                  required
                  data-testid="totp-input"
                  style={{ fontSize: '1.5rem', textAlign: 'center', letterSpacing: '0.5rem' }}
                />
              </div>

              <Button
                type="submit"
                disabled={loading}
                style={{ background: 'var(--bmg-primary)', width: '100%' }}
                data-testid="verify-2fa-btn"
              >
                {loading ? (
                  <>
                    <Loader2 className="w-5 h-5 mr-2 animate-spin" />
                    Verificando...
                  </>
                ) : (
                  'Verificar Código'
                )}
              </Button>

              <Button
                type="button"
                variant="outline"
                onClick={() => setRequires2FA(false)}
                style={{ width: '100%' }}
              >
                Voltar
              </Button>
            </form>
          )}
        </CardContent>
      </Card>
    </div>
  );
};

export default Login;
