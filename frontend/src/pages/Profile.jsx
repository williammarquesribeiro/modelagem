import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { ArrowLeft, Shield, ShieldCheck, ShieldOff, Loader2, QrCode, LogOut, KeyRound } from 'lucide-react';
import { toast } from 'sonner';
import { mensagemDeErro } from '../lib/erro';

const Profile = () => {
  const navigate = useNavigate();
  const { user, logout, setup2FA, enable2FA, disable2FA, changePassword } = useAuth();
  const [loading, setLoading] = useState(false);
  const [showSetup2FA, setShowSetup2FA] = useState(false);
  const [showDisable2FA, setShowDisable2FA] = useState(false);
  const [qrCode, setQrCode] = useState('');
  const [secret, setSecret] = useState('');
  const [totpToken, setTotpToken] = useState('');
  const [disablePassword, setDisablePassword] = useState('');
  const [disableToken, setDisableToken] = useState('');

  const [senhas, setSenhas] = useState({ atual: '', nova: '', confirmacao: '' });
  const [trocandoSenha, setTrocandoSenha] = useState(false);

  const handleChangePassword = async (e) => {
    e.preventDefault();
    if (!senhas.atual || !senhas.nova) {
      toast.error('Preencha a senha atual e a nova');
      return;
    }
    if (senhas.nova.length < 8) {
      toast.error('A nova senha deve ter no mínimo 8 caracteres');
      return;
    }
    if (senhas.nova !== senhas.confirmacao) {
      toast.error('A confirmação não confere com a nova senha');
      return;
    }
    setTrocandoSenha(true);
    try {
      const resposta = await changePassword(senhas.atual, senhas.nova);
      toast.success(resposta.message || 'Senha alterada');
      setSenhas({ atual: '', nova: '', confirmacao: '' });
    } catch (error) {
      toast.error(mensagemDeErro(error, 'Não foi possível alterar a senha'));
    } finally {
      setTrocandoSenha(false);
    }
  };

  const handleLogout = async () => {
    await logout();
    toast.success('Você saiu da sua conta');
    navigate('/login', { replace: true });
  };

  const handleSetup2FA = async () => {
    setLoading(true);
    try {
      const response = await setup2FA();
      setQrCode(response.qr_code);
      setSecret(response.secret);
      setShowSetup2FA(true);
      toast.success('Escaneie o QR code com seu aplicativo');
    } catch (error) {
      console.error('Setup 2FA error:', error);
      toast.error('Erro ao configurar 2FA');
    } finally {
      setLoading(false);
    }
  };

  const handleEnable2FA = async () => {
    if (!totpToken || totpToken.length !== 6) {
      toast.error('Digite o código de 6 dígitos');
      return;
    }

    setLoading(true);
    try {
      await enable2FA(totpToken);
      toast.success('2FA habilitado com sucesso!');
      setShowSetup2FA(false);
      setTotpToken('');
    } catch (error) {
      console.error('Enable 2FA error:', error);
      toast.error(mensagemDeErro(error, 'Código inválido'));
    } finally {
      setLoading(false);
    }
  };

  const handleDisable2FA = async () => {
    if (!disablePassword || !disableToken) {
      toast.error('Digite sua senha e o código do autenticador para confirmar');
      return;
    }

    setLoading(true);
    try {
      await disable2FA(disablePassword, disableToken);
      toast.success('2FA desabilitado');
      setShowDisable2FA(false);
      setDisablePassword('');
      setDisableToken('');
    } catch (error) {
      console.error('Disable 2FA error:', error);
      toast.error(mensagemDeErro(error, 'Erro ao desabilitar 2FA'));
    } finally {
      setLoading(false);
    }
  };

  if (!user) return null;

  return (
    <div className="min-h-screen" style={{ background: 'linear-gradient(135deg, #FFF5F0 0%, #F5F5F5 100%)' }}>
      {/* Header */}
      <div style={{ background: 'var(--bmg-secondary)', color: 'white', padding: '2rem 0', borderBottom: '4px solid var(--bmg-primary)' }}>
        <div className="container">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
            <Button
              variant="ghost"
              onClick={() => navigate('/')}
              style={{ color: 'white' }}
              data-testid="back-to-dashboard-btn"
            >
              <ArrowLeft className="w-5 h-5 mr-2" />
              Voltar ao Dashboard
            </Button>
            <Button
              variant="outline"
              onClick={handleLogout}
              style={{ borderColor: 'white', color: 'white', background: 'transparent' }}
              data-testid="header-logout-btn"
            >
              <LogOut className="w-5 h-5 mr-2" />
              Sair
            </Button>
          </div>
          <h1 style={{ fontSize: '2rem', fontWeight: '700' }} data-testid="profile-title">Meu Perfil</h1>
          <p style={{ color: '#CCCCCC', marginTop: '0.5rem' }}>Gerencie suas configurações de segurança</p>
        </div>
      </div>

      {/* Content */}
      <div className="container" style={{ marginTop: '2rem', maxWidth: '800px' }}>
        <div style={{ display: 'grid', gap: '1.5rem' }}>
          {/* User Info */}
          <Card>
            <CardHeader>
              <CardTitle>Informações da Conta</CardTitle>
              <CardDescription>Seus dados cadastrados</CardDescription>
            </CardHeader>
            <CardContent style={{ display: 'grid', gap: '1rem' }}>
              <div>
                <Label>Nome</Label>
                <p style={{ fontSize: '1.125rem', fontWeight: '600' }}>{user.name}</p>
              </div>
              <div>
                <Label>Email</Label>
                <p style={{ fontSize: '1.125rem', fontWeight: '600' }}>{user.email}</p>
              </div>
              <div>
                <Label>Função</Label>
                <p style={{ fontSize: '1.125rem', fontWeight: '600' }}>
                  {user.role === 'admin' ? 'Administrador' : 'Usuário'}
                  {user.role === 'admin' && (
                    <span style={{ marginLeft: '0.5rem', padding: '0.25rem 0.75rem', background: '#FF6B00', color: 'white', borderRadius: '12px', fontSize: '0.75rem', fontWeight: '600' }}>
                      ADMIN
                    </span>
                  )}
                </p>
              </div>
            </CardContent>
          </Card>

          {/* E10: administrador sem 2FA só usa o sistema depois de ativá-lo. */}
          {user.precisa_ativar_2fa && (
            <div role="alert" data-testid="aviso-2fa-obrigatorio"
              style={{ padding: '1rem 1.25rem', borderRadius: '8px', background: '#FEE2E2', border: '2px solid #EF4444', color: '#7F1D1D' }}>
              <strong>Ative o 2FA para continuar.</strong> Administradores precisam da autenticação de dois fatores:
              sem ela, quem tiver só a sua senha (inclusive a salva no navegador) entraria no painel de administração.
              Até ativar, o restante do sistema fica bloqueado.
            </div>
          )}

          {/* 2FA Settings */}
          <Card>
            <CardHeader>
              <CardTitle>Autenticação de Dois Fatores (2FA)</CardTitle>
              <CardDescription>
                Adicione uma camada extra de segurança à sua conta
              </CardDescription>
            </CardHeader>
            <CardContent>
              {user.totp_enabled ? (
                <div style={{ padding: '1.5rem', background: '#D1FAE5', border: '2px solid #10B981', borderRadius: '8px' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '1rem', marginBottom: '1rem' }}>
                    <ShieldCheck className="w-8 h-8" style={{ color: '#10B981' }} />
                    <div>
                      <h3 style={{ fontSize: '1.125rem', fontWeight: '600', color: '#065F46' }}>2FA Ativo</h3>
                      <p style={{ fontSize: '0.875rem', color: '#065F46' }}>Sua conta está protegida</p>
                    </div>
                  </div>
                  <Button
                    variant="outline"
                    onClick={() => setShowDisable2FA(true)}
                    style={{ borderColor: '#10B981', color: '#065F46' }}
                    data-testid="disable-2fa-btn"
                  >
                    <ShieldOff className="w-5 h-5 mr-2" />
                    Desabilitar 2FA
                  </Button>
                </div>
              ) : (
                <div style={{ padding: '1.5rem', background: '#FEF3C7', border: '2px solid #F59E0B', borderRadius: '8px' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '1rem', marginBottom: '1rem' }}>
                    <Shield className="w-8 h-8" style={{ color: '#F59E0B' }} />
                    <div>
                      <h3 style={{ fontSize: '1.125rem', fontWeight: '600', color: '#92400E' }}>2FA Não Configurado</h3>
                      <p style={{ fontSize: '0.875rem', color: '#92400E' }}>
                        {user.role === 'admin' ? 'Obrigatório para administradores' : 'Recomendamos ativar para maior segurança'}
                      </p>
                    </div>
                  </div>
                  <Button
                    onClick={handleSetup2FA}
                    disabled={loading}
                    style={{ background: 'var(--bmg-primary)' }}
                    data-testid="setup-2fa-btn"
                  >
                    {loading ? (
                      <>
                        <Loader2 className="w-5 h-5 mr-2 animate-spin" />
                        Configurando...
                      </>
                    ) : (
                      <>
                        <ShieldCheck className="w-5 h-5 mr-2" />
                        Configurar 2FA
                      </>
                    )}
                  </Button>
                </div>
              )}
            </CardContent>
          </Card>

          {/* Trocar senha */}
          <Card>
            <CardHeader>
              <CardTitle style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <KeyRound className="w-5 h-5" style={{ color: 'var(--bmg-primary)' }} />
                Trocar senha
              </CardTitle>
              <CardDescription>Ao trocar, as suas outras sessões abertas são encerradas.</CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleChangePassword} style={{ display: 'grid', gap: '1rem', maxWidth: '400px' }}>
                <div>
                  <Label htmlFor="senha-atual">Senha atual</Label>
                  <Input id="senha-atual" type="password" autoComplete="current-password" value={senhas.atual}
                    onChange={(e) => setSenhas({ ...senhas, atual: e.target.value })} data-testid="current-password-input" />
                </div>
                <div>
                  <Label htmlFor="senha-nova">Nova senha</Label>
                  <Input id="senha-nova" type="password" autoComplete="new-password" value={senhas.nova}
                    onChange={(e) => setSenhas({ ...senhas, nova: e.target.value })} data-testid="new-password-input" />
                </div>
                <div>
                  <Label htmlFor="senha-confirmacao">Confirme a nova senha</Label>
                  <Input id="senha-confirmacao" type="password" autoComplete="new-password" value={senhas.confirmacao}
                    onChange={(e) => setSenhas({ ...senhas, confirmacao: e.target.value })} data-testid="confirm-password-input" />
                </div>
                <div>
                  <Button type="submit" disabled={trocandoSenha} style={{ background: 'var(--bmg-primary)' }} data-testid="change-password-btn">
                    {trocandoSenha ? <Loader2 className="w-5 h-5 mr-2 animate-spin" /> : <KeyRound className="w-5 h-5 mr-2" />}
                    Trocar senha
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>

          {/* Logout */}
          <Card>
            <CardHeader>
              <CardTitle>Sessão</CardTitle>
            </CardHeader>
            <CardContent>
              <Button
                variant="outline"
                onClick={handleLogout}
                style={{ borderColor: '#EF4444', color: '#EF4444' }}
                data-testid="logout-btn"
              >
                Sair da Conta
              </Button>
            </CardContent>
          </Card>
        </div>
      </div>

      {/* Setup 2FA Dialog */}
      <Dialog open={showSetup2FA} onOpenChange={setShowSetup2FA}>
        <DialogContent style={{ maxWidth: '500px' }}>
          <DialogHeader>
            <DialogTitle style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <QrCode className="w-6 h-6" style={{ color: 'var(--bmg-primary)' }} />
              Configurar Autenticação de Dois Fatores
            </DialogTitle>
            <DialogDescription>
              Escaneie o QR code com Google Authenticator ou Authy
            </DialogDescription>
          </DialogHeader>
          
          <div style={{ display: 'grid', gap: '1.5rem', padding: '1rem 0' }}>
            {/* QR Code */}
            {qrCode && (
              <div style={{ textAlign: 'center', padding: '1rem', background: '#F9FAFB', borderRadius: '8px' }}>
                <img src={qrCode} alt="QR Code" style={{ maxWidth: '250px', margin: '0 auto' }} />
              </div>
            )}

            {/* Secret Key */}
            {secret && (
              <div>
                <Label>Chave Secreta (caso não consiga escanear)</Label>
                <Input
                  value={secret}
                  readOnly
                  style={{ fontFamily: 'monospace', fontSize: '0.875rem' }}
                />
              </div>
            )}

            {/* Verify Token */}
            <div>
              <Label htmlFor="verify-token">Digite o código de 6 dígitos</Label>
              <Input
                id="verify-token"
                type="text"
                value={totpToken}
                onChange={(e) => setTotpToken(e.target.value.replace(/\D/g, '').substring(0, 6))}
                placeholder="000000"
                maxLength={6}
                style={{ fontSize: '1.5rem', textAlign: 'center', letterSpacing: '0.5rem' }}
                data-testid="verify-token-input"
              />
            </div>

            <div style={{ display: 'flex', gap: '1rem' }}>
              <Button
                variant="outline"
                onClick={() => {
                  setShowSetup2FA(false);
                  setTotpToken('');
                }}
                style={{ flex: 1 }}
              >
                Cancelar
              </Button>
              <Button
                onClick={handleEnable2FA}
                disabled={loading}
                style={{ background: 'var(--bmg-primary)', flex: 1 }}
                data-testid="confirm-2fa-btn"
              >
                {loading ? (
                  <>
                    <Loader2 className="w-5 h-5 mr-2 animate-spin" />
                    Verificando...
                  </>
                ) : (
                  'Confirmar e Ativar'
                )}
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>

      {/* Disable 2FA Dialog */}
      <Dialog open={showDisable2FA} onOpenChange={setShowDisable2FA}>
        <DialogContent style={{ maxWidth: '450px' }}>
          <DialogHeader>
            <DialogTitle style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <ShieldOff className="w-6 h-6" style={{ color: '#EF4444' }} />
              Desabilitar 2FA
            </DialogTitle>
            <DialogDescription>
              Digite sua senha e o código atual do aplicativo autenticador para confirmar a desativação
              {user.role === 'admin' && '. Como administrador, você só volta a usar o sistema depois de configurar o 2FA de novo (por exemplo, num celular novo).'}
            </DialogDescription>
          </DialogHeader>

          <div style={{ display: 'grid', gap: '1.5rem', padding: '1rem 0' }}>
            <div>
              <Label htmlFor="disable-password">Senha</Label>
              <Input
                id="disable-password"
                type="password"
                autoComplete="current-password"
                value={disablePassword}
                onChange={(e) => setDisablePassword(e.target.value)}
                placeholder="••••••••"
                data-testid="disable-password-input"
              />
            </div>
            <div>
              <Label htmlFor="disable-token">Código do autenticador</Label>
              <Input
                id="disable-token"
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={6}
                value={disableToken}
                onChange={(e) => setDisableToken(e.target.value.replace(/\D/g, ''))}
                placeholder="000000"
                data-testid="disable-token-input"
              />
            </div>

            <div style={{ display: 'flex', gap: '1rem' }}>
              <Button
                variant="outline"
                onClick={() => {
                  setShowDisable2FA(false);
                  setDisablePassword('');
                  setDisableToken('');
                }}
                style={{ flex: 1 }}
              >
                Cancelar
              </Button>
              <Button
                onClick={handleDisable2FA}
                disabled={loading}
                style={{ background: '#EF4444', flex: 1 }}
                data-testid="confirm-disable-btn"
              >
                {loading ? (
                  <>
                    <Loader2 className="w-5 h-5 mr-2 animate-spin" />
                    Desabilitando...
                  </>
                ) : (
                  'Confirmar'
                )}
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
};

export default Profile;
