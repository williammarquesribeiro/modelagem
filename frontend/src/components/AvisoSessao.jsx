import { useEffect, useState } from 'react';
import {
  AlertDialog, AlertDialogContent, AlertDialogHeader, AlertDialogTitle, AlertDialogDescription,
  AlertDialogFooter, AlertDialogAction, AlertDialogCancel,
} from '@/components/ui/alert-dialog';
import { useAuth } from '../contexts/AuthContext';

// E10: a sessão expira no servidor depois de um tempo sem uso. Dois minutos antes, este aviso pergunta se a pessoa
// quer continuar; sem resposta, a sessão é encerrada e a tela volta para o login.
const AVISO_SEGUNDOS = 120;

const formatar = (segundos) => {
  const s = Math.max(0, Math.ceil(segundos));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
};

const AvisoSessao = () => {
  const { user, sessaoExpiraEm, inatividadeMinutos, renovarSessao, logout } = useAuth();
  const [agora, setAgora] = useState(Date.now());

  useEffect(() => {
    if (!user || !sessaoExpiraEm) return undefined;
    const id = setInterval(() => setAgora(Date.now()), 1000);
    return () => clearInterval(id);
  }, [user, sessaoExpiraEm]);

  const restante = sessaoExpiraEm ? (sessaoExpiraEm - agora) / 1000 : null;

  useEffect(() => {
    if (user && restante !== null && restante <= 0) {
      logout('inatividade');
    }
  }, [user, restante]); // eslint-disable-line react-hooks/exhaustive-deps

  const aberto = !!user && restante !== null && restante > 0 && restante <= AVISO_SEGUNDOS;

  return (
    <AlertDialog open={aberto}>
      <AlertDialogContent data-testid="aviso-sessao">
        <AlertDialogHeader>
          <AlertDialogTitle>Sua sessão vai expirar</AlertDialogTitle>
          <AlertDialogDescription>
            Por segurança, a sessão termina depois de {inatividadeMinutos} minutos sem uso.
            Ela expira em <strong>{formatar(restante || 0)}</strong>.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel onClick={() => logout()} data-testid="aviso-sessao-sair">Sair agora</AlertDialogCancel>
          <AlertDialogAction onClick={() => renovarSessao()} data-testid="aviso-sessao-continuar">
            Continuar conectado
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
};

export default AvisoSessao;
