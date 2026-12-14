import { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import axios from 'axios';
import { useAuth } from '../contexts/AuthContext';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Shield, Loader2 } from 'lucide-react';
import { toast } from 'sonner';
import { mensagemDeErro } from '../lib/erro';

const Register = () => {
  const navigate = useNavigate();
  const { cadastroPublico } = useAuth();
  const [loading, setLoading] = useState(false);
  const [formData, setFormData] = useState({
    name: '',
    email: '',
    password: '',
    confirmPassword: ''
  });

  const handleSubmit = async (e) => {
    e.preventDefault();
    
    if (!formData.name || !formData.email || !formData.password) {
      toast.error('Preencha todos os campos');
      return;
    }

    if (formData.password !== formData.confirmPassword) {
      toast.error('As senhas não coincidem');
      return;
    }

    if (formData.password.length < 8) {
      toast.error('A senha deve ter no mínimo 8 caracteres');
      return;
    }

    setLoading(true);
    try {
      const response = await axios.post(`${import.meta.env.REACT_APP_BACKEND_URL || ''}/api/auth/register`, {
        name: formData.name,
        email: formData.email,
        password: formData.password
      });
      toast.success('Cadastro realizado com sucesso! Faça login.');
      navigate('/login');
    } catch (error) {
      console.error('Register error:', error);
      toast.error(mensagemDeErro(error, 'Erro ao cadastrar'));
    } finally {
      setLoading(false);
    }
  };

  if (cadastroPublico === false) {
    return (
      <div className="min-h-screen" style={{ background: 'linear-gradient(135deg, #FFF5F0 0%, #F5F5F5 100%)', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '2rem' }}>
        <Card style={{ maxWidth: '450px', width: '100%' }} data-testid="register-disabled-card">
          <CardHeader style={{ textAlign: 'center' }}>
            <div style={{ display: 'flex', justifyContent: 'center', marginBottom: '1rem' }}>
              <Shield className="w-16 h-16" style={{ color: 'var(--bmg-primary)' }} />
            </div>
            <CardTitle style={{ fontSize: '1.5rem', color: 'var(--bmg-secondary)' }}>Acesso pelo administrador</CardTitle>
            <CardDescription>As contas deste sistema são criadas por um administrador. Peça o seu acesso a ele.</CardDescription>
          </CardHeader>
          <CardContent style={{ textAlign: 'center' }}>
            <Link to="/login" style={{ color: 'var(--bmg-primary)', fontWeight: '600' }}>Voltar para o login</Link>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="min-h-screen" style={{ background: 'linear-gradient(135deg, #FFF5F0 0%, #F5F5F5 100%)', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '2rem' }}>
      <Card style={{ maxWidth: '450px', width: '100%' }} data-testid="register-card">
        <CardHeader style={{ textAlign: 'center' }}>
          <div style={{ display: 'flex', justifyContent: 'center', marginBottom: '1rem' }}>
            <Shield className="w-16 h-16" style={{ color: 'var(--bmg-primary)' }} />
          </div>
          <CardTitle style={{ fontSize: '1.75rem', color: 'var(--bmg-secondary)' }}>Criar Conta</CardTitle>
          <CardDescription>Banco BMG - Sistema de Modelagem de Ameaças</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} style={{ display: 'grid', gap: '1.5rem' }}>
            <div>
              <Label htmlFor="name">Nome Completo</Label>
              <Input
                id="name"
                type="text"
                value={formData.name}
                onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                placeholder="João Silva"
                required
                data-testid="name-input"
              />
            </div>

            <div>
              <Label htmlFor="email">Email Corporativo</Label>
              <Input
                id="email"
                type="email"
                value={formData.email}
                onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                placeholder="seu.email@bancobmg.com.br"
                required
                data-testid="email-input"
              />
            </div>

            
            <div>
              <Label htmlFor="password">Senha</Label>
              <Input
                id="password"
                type="password"
                value={formData.password}
                onChange={(e) => setFormData({ ...formData, password: e.target.value })}
                placeholder="Mínimo 8 caracteres"
                required
                data-testid="password-input"
              />
            </div>

            <div>
              <Label htmlFor="confirmPassword">Confirmar Senha</Label>
              <Input
                id="confirmPassword"
                type="password"
                value={formData.confirmPassword}
                onChange={(e) => setFormData({ ...formData, confirmPassword: e.target.value })}
                placeholder="Digite a senha novamente"
                required
                data-testid="confirm-password-input"
              />
            </div>

            <Button
              type="submit"
              disabled={loading}
              style={{ background: 'var(--bmg-primary)', width: '100%' }}
              data-testid="register-btn"
            >
              {loading ? (
                <>
                  <Loader2 className="w-5 h-5 mr-2 animate-spin" />
                  Cadastrando...
                </>
              ) : (
                'Criar Conta'
              )}
            </Button>

            <div style={{ textAlign: 'center', fontSize: '0.875rem' }}>
              <span style={{ color: 'var(--bmg-text-secondary)' }}>Já tem uma conta? </span>
              <Link to="/login" style={{ color: 'var(--bmg-primary)', fontWeight: '600' }}>
                Faça login
              </Link>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
};

export default Register;
