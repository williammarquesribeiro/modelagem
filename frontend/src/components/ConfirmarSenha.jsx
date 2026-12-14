import { useState, useRef, useCallback } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Lock, Loader2 } from 'lucide-react';
import { mensagemDeErro } from '../lib/erro';

const BACKEND_URL = import.meta.env.REACT_APP_BACKEND_URL || '';
const API = `${BACKEND_URL}/api`;

// E08: ações sensíveis do admin pedem a senha dele de novo. A confirmação vale 5 minutos na sessão, então o diálogo
// só aparece quando o servidor responde 428 (reautenticação necessária); depois a ação é repetida sozinha.

export const CANCELADO = { cancelado: true };

export const useReautenticacao = () => {
  const [aberto, setAberto] = useState(false);
  const pendente = useRef(null);

  const pedirSenha = () => new Promise((resolve, reject) => {
    pendente.current = { resolve, reject };
    setAberto(true);
  });

  const comReautenticacao = useCallback(async (acao) => {
    try {
      return await acao();
    } catch (error) {
      if (error?.response?.status !== 428) throw error;
      await pedirSenha();
      return await acao();
    }
  }, []);

  const fechar = (confirmado) => {
    setAberto(false);
    const p = pendente.current;
    pendente.current = null;
    if (p) (confirmado ? p.resolve() : p.reject(CANCELADO));
  };

  const dialogo = <DialogoConfirmarSenha aberto={aberto} onFechar={fechar} />;
  return { comReautenticacao, dialogo };
};

const DialogoConfirmarSenha = ({ aberto, onFechar }) => {
  const [senha, setSenha] = useState('');
  const [erro, setErro] = useState('');
  const [enviando, setEnviando] = useState(false);

  const confirmar = async (e) => {
    e.preventDefault();
    setEnviando(true);
    setErro('');
    try {
      await axios.post(`${API}/auth/reautenticar`, { password: senha });
      setSenha('');
      onFechar(true);
    } catch (error) {
      setErro(mensagemDeErro(error, 'Não foi possível confirmar a senha'));
    } finally {
      setEnviando(false);
    }
  };

  return (
    <Dialog open={aberto} onOpenChange={(abrir) => { if (!abrir) { setSenha(''); setErro(''); onFechar(false); } }}>
      <DialogContent style={{ maxWidth: '420px' }} data-testid="reauth-dialog">
        <DialogHeader>
          <DialogTitle style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <Lock className="w-5 h-5" /> Confirme sua senha
          </DialogTitle>
          <DialogDescription>
            Esta ação altera contas de usuários. Confirme a sua senha para continuar; ela vale por 5 minutos.
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={confirmar} style={{ display: 'grid', gap: '1rem', paddingTop: '0.5rem' }}>
          <div>
            <Label htmlFor="reauth-senha">Sua senha</Label>
            <Input id="reauth-senha" type="password" autoComplete="current-password" autoFocus value={senha}
              onChange={(e) => setSenha(e.target.value)} data-testid="reauth-password-input" />
            {erro && <p style={{ color: '#B91C1C', fontSize: '0.875rem', marginTop: '0.5rem' }}>{erro}</p>}
          </div>
          <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'flex-end' }}>
            <Button type="button" variant="outline" onClick={() => { setSenha(''); setErro(''); onFechar(false); }}>Cancelar</Button>
            <Button type="submit" disabled={enviando || !senha} style={{ background: 'var(--bmg-primary)' }} data-testid="reauth-confirm-btn">
              {enviando ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Confirmar'}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
};
