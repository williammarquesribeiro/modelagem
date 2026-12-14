import { createContext, useContext, useState, useEffect, useCallback, useRef } from 'react';
import axios from 'axios';

const AuthContext = createContext(null);

const BACKEND_URL = import.meta.env.REACT_APP_BACKEND_URL || '';
const API = `${BACKEND_URL}/api`;

// A sessão fica num cookie HttpOnly gravado pelo backend: o JavaScript da página não vê o token,
// então um XSS não consegue roubá-lo. O navegador manda o cookie sozinho nas chamadas à API.
axios.defaults.withCredentials = true;
// O backend exige este cabeçalho nas alterações feitas com o cookie (proteção contra CSRF).
axios.defaults.headers.common['X-Requested-With'] = 'XMLHttpRequest';

// Versões antigas guardavam o token no localStorage: apaga o que tiver sobrado.
try {
  localStorage.removeItem('token');
} catch (e) {
  // localStorage indisponível (modo privado restrito): nada a limpar.
}

// Rotas de /auth em que 401 é resposta normal (senha ou código errado), não sessão expirada.
const AUTH_SEM_SESSAO = ['/auth/login', '/auth/verify-2fa', '/auth/register', '/auth/logout'];

// E10: as abas abertas do sistema conversam por este canal. Sair (ou a sessão expirar) numa aba
// leva todas para o login; entrar numa aba atualiza as outras.
const CANAL_SESSAO = 'modelagem-sessao';
const abrirCanal = () => {
  try {
    return typeof BroadcastChannel !== 'undefined' ? new BroadcastChannel(CANAL_SESSAO) : null;
  } catch (e) {
    return null;
  }
};

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  // null enquanto carrega; depois true/false conforme o backend (CADASTRO_PUBLICO).
  const [cadastroPublico, setCadastroPublico] = useState(null);
  // E10: quando a sessão expira por inatividade (instante em ms, vindo do cabeçalho X-Sessao-Restante).
  const [sessaoExpiraEm, setSessaoExpiraEm] = useState(null);
  const [inatividadeMinutos, setInatividadeMinutos] = useState(30);
  // Por que a última sessão terminou ('inatividade' ou null): a tela de login explica.
  const [motivoSaida, setMotivoSaida] = useState(null);
  const canal = useRef(null);

  const loadUser = useCallback(async () => {
    try {
      const response = await axios.get(`${API}/auth/me`);
      setUser(response.data);
    } catch (error) {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadUser();
    axios.get(`${API}/auth/config`)
      .then((response) => {
        setCadastroPublico(!!response.data.cadastro_publico);
        if (response.data.sessao_inatividade_minutos) setInatividadeMinutos(response.data.sessao_inatividade_minutos);
      })
      .catch(() => setCadastroPublico(false));
  }, [loadUser]);

  // Mensagens das outras abas.
  useEffect(() => {
    const c = abrirCanal();
    canal.current = c;
    if (!c) return undefined;
    c.onmessage = (evento) => {
      const tipo = evento.data?.tipo;
      if (tipo === 'saiu') {
        if (evento.data.motivo) setMotivoSaida(evento.data.motivo);
        setSessaoExpiraEm(null);
        setUser(null);
      } else if (tipo === 'entrou') {
        loadUser();
      } else if (tipo === 'atividade' && evento.data.expiraEm) {
        setSessaoExpiraEm((atual) => Math.max(atual || 0, evento.data.expiraEm));
      }
    };
    return () => {
      c.close();
      canal.current = null;
    };
  }, [loadUser]);

  const avisarAbas = (mensagem) => {
    try {
      canal.current?.postMessage(mensagem);
    } catch (e) {
      // Canal fechado: as outras abas descobrem na próxima chamada ao servidor.
    }
  };

  // Sessão expirada ou encerrada no servidor (logout em outra aba, senha resetada pelo admin):
  // limpa o usuário e a tela protegida volta para o login.
  useEffect(() => {
    const id = axios.interceptors.response.use(
      (response) => {
        // Toda resposta com sessão diz quanto falta para expirar por inatividade.
        const restante = response.headers?.['x-sessao-restante'];
        if (restante !== undefined && restante !== null && restante !== '') {
          const expiraEm = Date.now() + Number(restante) * 1000;
          setSessaoExpiraEm(expiraEm);
          // As outras abas usam a mesma sessão: o uso aqui também adia o aviso lá.
          try {
            canal.current?.postMessage({ tipo: 'atividade', expiraEm });
          } catch (e) {
            // Canal fechado: sem problema, cada aba confere o prazo na próxima chamada.
          }
        }
        return response;
      },
      (error) => {
        const url = error.config?.url || '';
        const status = error.response?.status;
        if (status === 401 && !AUTH_SEM_SESSAO.some((rota) => url.includes(rota))) {
          const detalhe = String(error.response?.data?.detail || '');
          if (detalhe.includes('inatividade')) setMotivoSaida('inatividade');
          setSessaoExpiraEm(null);
          setUser(null);
        } else if (status === 403 && error.response?.headers?.['x-2fa'] === 'obrigatorio') {
          // Admin sem 2FA (por exemplo, promovido agora): recarrega o usuário e a tela leva ao perfil.
          loadUser();
        }
        return Promise.reject(error);
      }
    );
    return () => axios.interceptors.response.eject(id);
  }, []);

  // Uma chamada enviada já conta como uso no servidor, mas a resposta pode demorar (a análise leva minutos).
  // Enquanto ela não volta, o aviso é adiado como se o prazo tivesse recomeçado, com um minuto de folga
  // (o servidor renova a atividade no máximo uma vez por minuto).
  const inatividadeRef = useRef(inatividadeMinutos);
  inatividadeRef.current = inatividadeMinutos;
  useEffect(() => {
    const id = axios.interceptors.request.use((config) => {
      const url = config.url || '';
      if (!AUTH_SEM_SESSAO.some((rota) => url.includes(rota)) && !url.includes('/auth/config')) {
        const previsto = Date.now() + (inatividadeRef.current * 60 - 60) * 1000;
        setSessaoExpiraEm((atual) => (atual ? Math.max(atual, previsto) : atual));
      }
      return config;
    });
    return () => axios.interceptors.request.eject(id);
  }, []);

  const login = async (email, password) => {
    const response = await axios.post(`${API}/auth/login`, { email, password });
    return response.data;
  };

  const verify2FA = async (email, token, tempToken) => {
    const response = await axios.post(`${API}/auth/verify-2fa`, { email, token, temp_token: tempToken });
    setUser(response.data.user);
    setMotivoSaida(null);
    avisarAbas({ tipo: 'entrou' });
    return response.data.user;
  };

  // Login sem 2FA: o backend já gravou o cookie; só falta guardar os dados do usuário.
  const completeLogin = (userData) => {
    setUser(userData);
    setMotivoSaida(null);
    avisarAbas({ tipo: 'entrou' });
  };

  const register = async (name, email, password) => {
    const response = await axios.post(`${API}/auth/register`, { name, email, password });
    return response.data;
  };

  // Encerra a sessão no servidor (o token deixa de valer), limpa a tela e leva as outras abas ao login.
  // motivo: 'inatividade' quando o aviso de expiração chegou ao fim sem resposta.
  const logout = async (motivo = null) => {
    try {
      await axios.post(`${API}/auth/logout`);
    } catch (error) {
      // Mesmo sem resposta do servidor, a tela sai da conta.
    } finally {
      setMotivoSaida(motivo);
      setSessaoExpiraEm(null);
      setUser(null);
      avisarAbas({ tipo: 'saiu', motivo });
    }
  };

  // "Continuar conectado": qualquer chamada com a sessão renova a atividade no servidor.
  const renovarSessao = async () => {
    await loadUser();
  };

  const setup2FA = async () => {
    const response = await axios.post(`${API}/auth/setup-2fa`);
    return response.data;
  };

  const enable2FA = async (totpToken) => {
    const response = await axios.post(`${API}/auth/enable-2fa`, { token: totpToken });
    await loadUser(); // Reload user to get updated 2FA status
    return response.data;
  };

  // Troca da própria senha: o backend encerra as outras sessões e renova o cookie desta.
  const changePassword = async (currentPassword, newPassword) => {
    const response = await axios.post(`${API}/auth/change-password`, {
      current_password: currentPassword,
      new_password: newPassword
    });
    return response.data;
  };

  const disable2FA = async (password, token) => {
    const response = await axios.post(`${API}/auth/disable-2fa`, { password, token });
    await loadUser();
    return response.data;
  };

  const value = {
    user,
    loading,
    login,
    verify2FA,
    completeLogin,
    register,
    logout,
    setup2FA,
    enable2FA,
    disable2FA,
    changePassword,
    cadastroPublico,
    sessaoExpiraEm,
    inatividadeMinutos,
    motivoSaida,
    renovarSessao,
    isAuthenticated: !!user
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within AuthProvider');
  }
  return context;
};
