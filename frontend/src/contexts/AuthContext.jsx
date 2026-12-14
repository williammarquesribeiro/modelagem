import { createContext, useContext, useState, useEffect, useCallback } from 'react';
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

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  // null enquanto carrega; depois true/false conforme o backend (CADASTRO_PUBLICO).
  const [cadastroPublico, setCadastroPublico] = useState(null);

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
      .then((response) => setCadastroPublico(!!response.data.cadastro_publico))
      .catch(() => setCadastroPublico(false));
  }, [loadUser]);

  // Sessão expirada ou encerrada no servidor (logout em outra aba, senha resetada pelo admin):
  // limpa o usuário e a tela protegida volta para o login.
  useEffect(() => {
    const id = axios.interceptors.response.use(
      (response) => response,
      (error) => {
        const url = error.config?.url || '';
        if (error.response?.status === 401 && !AUTH_SEM_SESSAO.some((rota) => url.includes(rota))) {
          setUser(null);
        }
        return Promise.reject(error);
      }
    );
    return () => axios.interceptors.response.eject(id);
  }, []);

  const login = async (email, password) => {
    const response = await axios.post(`${API}/auth/login`, { email, password });
    return response.data;
  };

  const verify2FA = async (email, token, tempToken) => {
    const response = await axios.post(`${API}/auth/verify-2fa`, { email, token, temp_token: tempToken });
    setUser(response.data.user);
    return response.data.user;
  };

  // Login sem 2FA: o backend já gravou o cookie; só falta guardar os dados do usuário.
  const completeLogin = (userData) => {
    setUser(userData);
  };

  const register = async (name, email, password) => {
    const response = await axios.post(`${API}/auth/register`, { name, email, password });
    return response.data;
  };

  // Encerra a sessão no servidor (o token deixa de valer) e limpa a tela.
  const logout = async () => {
    try {
      await axios.post(`${API}/auth/logout`);
    } catch (error) {
      // Mesmo sem resposta do servidor, a tela sai da conta.
    } finally {
      setUser(null);
    }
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
