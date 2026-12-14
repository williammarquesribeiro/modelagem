import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { ArrowLeft, Users, Shield, Plus, Edit, Trash2, Key, CheckCircle, XCircle } from 'lucide-react';
import { toast } from 'sonner';
import { mensagemDeErro } from '../lib/erro';
import AuditTrail from '../components/AuditTrail';
import Paginacao, { totalDaResposta } from '../components/Paginacao';
import { useReautenticacao, CANCELADO } from '../components/ConfirmarSenha';

const USUARIOS_POR_PAGINA = 50;

const BACKEND_URL = import.meta.env.REACT_APP_BACKEND_URL || '';
const API = `${BACKEND_URL}/api`;

const AdminPanel = () => {
  const navigate = useNavigate();
  const { user } = useAuth();
  const [users, setUsers] = useState([]);
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [showCreateUser, setShowCreateUser] = useState(false);
  const [showEditUser, setShowEditUser] = useState(false);
  const [showResetPassword, setShowResetPassword] = useState(false);
  const [selectedUser, setSelectedUser] = useState(null);
  
  const [newUser, setNewUser] = useState({
    name: '',
    email: '',
    password: '',
    role: 'user'
  });
  
  const [editData, setEditData] = useState({
    name: '',
    role: ''
  });
  
  const [pagina, setPagina] = useState(1);
  const [totalUsuarios, setTotalUsuarios] = useState(0);

  useEffect(() => {
    // Check if user is admin
    if (user && user.role !== 'admin') {
      toast.error('Acesso negado');
      navigate('/');
      return;
    }

    if (user) {
      loadData();
    }
  }, [user, navigate, pagina]);

  const loadData = async () => {
    try {
      setLoading(true);
      const [usersRes, statsRes] = await Promise.all([
        axios.get(`${API}/admin/users`, { params: { limite: USUARIOS_POR_PAGINA, pagina } }),
        axios.get(`${API}/admin/stats`)
      ]);

      setUsers(usersRes.data);
      setTotalUsuarios(totalDaResposta(usersRes));
      setStats(statsRes.data);
    } catch (error) {
      console.error('Error loading admin data:', error);
      toast.error('Erro ao carregar dados');
    } finally {
      setLoading(false);
    }
  };

  // E08: criar, excluir, mudar papel, ativar/desativar e enviar link pedem a senha do admin (vale 5 minutos).
  const { comReautenticacao, dialogo: dialogoConfirmarSenha } = useReautenticacao();
  const avisarErro = (error, padrao) => {
    if (error === CANCELADO) return;  // o admin fechou o diálogo de senha
    toast.error(mensagemDeErro(error, padrao));
  };

  const handleCreateUser = async () => {
    if (!newUser.name || !newUser.email || !newUser.password) {
      toast.error('Preencha todos os campos');
      return;
    }

    try {
      await comReautenticacao(() => axios.post(`${API}/admin/users`, newUser));
      toast.success('Usuário criado com sucesso');
      setShowCreateUser(false);
      setNewUser({ name: '', email: '', password: '', role: 'user' });
      loadData();
    } catch (error) {
      avisarErro(error, 'Erro ao criar usuário');
    }
  };

  const handleEditUser = async () => {
    if (!editData.name || !editData.role) {
      toast.error('Preencha todos os campos');
      return;
    }

    // Só manda o papel se ele mudou: trocar apenas o nome não pede a senha do admin.
    const corpo = { name: editData.name };
    if (editData.role !== selectedUser.role) corpo.role = editData.role;
    try {
      await comReautenticacao(() => axios.put(`${API}/admin/users/${selectedUser.id}`, corpo));
      toast.success('Usuário atualizado');
      setShowEditUser(false);
      loadData();
    } catch (error) {
      avisarErro(error, 'Erro ao atualizar usuário');
    }
  };

  const handleToggleActive = async (userId, currentStatus) => {
    try {
      await comReautenticacao(() => axios.put(`${API}/admin/users/${userId}`, { is_active: !currentStatus }));
      toast.success(currentStatus ? 'Usuário desabilitado' : 'Usuário habilitado');
      loadData();
    } catch (error) {
      avisarErro(error, 'Erro ao alterar status');
    }
  };

  const handleResetPassword = async () => {
    try {
      const { data } = await comReautenticacao(() => axios.post(`${API}/admin/users/${selectedUser.id}/reset-password`));
      toast.success(data.message);
      setShowResetPassword(false);
    } catch (error) {
      avisarErro(error, 'Erro ao enviar o link de redefinição');
    }
  };

  const handleDeleteUser = async (userId, userName) => {
    if (!window.confirm(`Tem certeza que deseja deletar o usuário ${userName}?`)) {
      return;
    }

    try {
      await comReautenticacao(() => axios.delete(`${API}/admin/users/${userId}`));
      toast.success('Usuário deletado');
      loadData();
    } catch (error) {
      avisarErro(error, 'Erro ao deletar usuário');
    }
  };

  if (!user || user.role !== 'admin') {
    return null;
  }

  return (
    <div className="min-h-screen" style={{ background: 'linear-gradient(135deg, #FFF5F0 0%, #F5F5F5 100%)' }}>
      {/* Header */}
      <div style={{ background: 'var(--bmg-secondary)', color: 'white', padding: '2rem 0', borderBottom: '4px solid var(--bmg-primary)' }}>
        <div className="container">
          <Button
            variant="ghost"
            onClick={() => navigate('/')}
            style={{ color: 'white', marginBottom: '1rem' }}
            data-testid="back-btn"
          >
            <ArrowLeft className="w-5 h-5 mr-2" />
            Voltar ao Dashboard
          </Button>
          <h1 style={{ fontSize: '2rem', fontWeight: '700' }} data-testid="admin-title">Painel Administrativo</h1>
          <p style={{ color: '#CCCCCC', marginTop: '0.5rem' }}>Gerenciamento de usuários e sistema</p>
        </div>
      </div>

      {/* Content */}
      <div className="container" style={{ marginTop: '2rem', maxWidth: '1400px' }}>
        {/* Stats */}
        {stats && (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '1.5rem', marginBottom: '2rem' }}>
            <Card>
              <CardHeader>
                <CardTitle style={{ fontSize: '0.875rem', color: 'var(--bmg-text-secondary)' }}>Total de Usuários</CardTitle>
                <p style={{ fontSize: '2rem', fontWeight: '700', color: 'var(--bmg-text)' }}>{stats.users.total}</p>
              </CardHeader>
            </Card>
            
            <Card>
              <CardHeader>
                <CardTitle style={{ fontSize: '0.875rem', color: 'var(--bmg-text-secondary)' }}>Administradores</CardTitle>
                <p style={{ fontSize: '2rem', fontWeight: '700', color: 'var(--bmg-text)' }}>{stats.users.admins}</p>
              </CardHeader>
            </Card>
            
            <Card>
              <CardHeader>
                <CardTitle style={{ fontSize: '0.875rem', color: 'var(--bmg-text-secondary)' }}>Usuários Ativos</CardTitle>
                <p style={{ fontSize: '2rem', fontWeight: '700', color: 'var(--bmg-text)' }}>{stats.users.active}</p>
              </CardHeader>
            </Card>
            
            <Card>
              <CardHeader>
                <CardTitle style={{ fontSize: '0.875rem', color: 'var(--bmg-text-secondary)' }}>Projetos Totais</CardTitle>
                <p style={{ fontSize: '2rem', fontWeight: '700', color: 'var(--bmg-text)' }}>{stats.projects.total}</p>
              </CardHeader>
            </Card>
          </div>
        )}

        {/* Users Table */}
        <Card>
          <CardHeader>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div>
                <CardTitle>Gerenciamento de Usuários</CardTitle>
                <CardDescription>Criar, editar e remover usuários do sistema</CardDescription>
              </div>
              <Button onClick={() => setShowCreateUser(true)} style={{ background: 'var(--bmg-primary)' }} data-testid="create-user-btn">
                <Plus className="w-5 h-5 mr-2" />
                Novo Usuário
              </Button>
            </div>
          </CardHeader>
          <CardContent>
            {loading ? (
              <p>Carregando...</p>
            ) : (
              <div style={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                  <thead>
                    <tr style={{ borderBottom: '2px solid var(--bmg-border)' }}>
                      <th style={{ padding: '1rem', textAlign: 'left', fontWeight: '600' }}>Nome</th>
                      <th style={{ padding: '1rem', textAlign: 'left', fontWeight: '600' }}>Email</th>
                      <th style={{ padding: '1rem', textAlign: 'left', fontWeight: '600' }}>Função</th>
                      <th style={{ padding: '1rem', textAlign: 'left', fontWeight: '600' }}>Status</th>
                      <th style={{ padding: '1rem', textAlign: 'left', fontWeight: '600' }}>2FA</th>
                      <th style={{ padding: '1rem', textAlign: 'right', fontWeight: '600' }}>Ações</th>
                    </tr>
                  </thead>
                  <tbody>
                    {users.map((u) => (
                      <tr key={u.id} style={{ borderBottom: '1px solid var(--bmg-border)' }}>
                        <td style={{ padding: '1rem' }}>{u.name}</td>
                        <td style={{ padding: '1rem' }}>{u.email}</td>
                        <td style={{ padding: '1rem' }}>
                          <span style={{ padding: '0.25rem 0.75rem', background: u.role === 'admin' ? '#FF6B00' : '#E0E0E0', color: u.role === 'admin' ? 'white' : '#666', borderRadius: '12px', fontSize: '0.75rem', fontWeight: '600' }}>
                            {u.role === 'admin' ? 'Admin' : 'Usuário'}
                          </span>
                        </td>
                        <td style={{ padding: '1rem' }}>
                          {u.is_active ? (
                            <CheckCircle className="w-5 h-5" style={{ color: '#10B981' }} />
                          ) : (
                            <XCircle className="w-5 h-5" style={{ color: '#EF4444' }} />
                          )}
                        </td>
                        <td style={{ padding: '1rem' }}>
                          {u.totp_enabled ? (
                            <Shield className="w-5 h-5" style={{ color: '#10B981' }} />
                          ) : (
                            <span style={{ fontSize: '0.875rem', color: '#999' }}>-</span>
                          )}
                        </td>
                        <td style={{ padding: '1rem', textAlign: 'right' }}>
                          <div style={{ display: 'flex', gap: '0.5rem', justifyContent: 'flex-end' }}>
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() => {
                                setSelectedUser(u);
                                setEditData({ name: u.name, role: u.role });
                                setShowEditUser(true);
                              }}
                              data-testid={`edit-user-${u.id}`}
                            >
                              <Edit className="w-4 h-4" />
                            </Button>
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() => {
                                setSelectedUser(u);
                                setShowResetPassword(true);
                              }}
                              data-testid={`reset-password-${u.id}`}
                              title="Enviar link de redefinição de senha"
                            >
                              <Key className="w-4 h-4" />
                            </Button>
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() => handleToggleActive(u.id, u.is_active)}
                            >
                              {u.is_active ? <XCircle className="w-4 h-4" /> : <CheckCircle className="w-4 h-4" />}
                            </Button>
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() => handleDeleteUser(u.id, u.name)}
                              style={{ color: '#EF4444', borderColor: '#EF4444' }}
                              data-testid={`delete-user-${u.id}`}
                            >
                              <Trash2 className="w-4 h-4" />
                            </Button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <Paginacao pagina={pagina} total={totalUsuarios} porPagina={USUARIOS_POR_PAGINA} onMudar={setPagina} testid="users-pagination" />
          </CardContent>
        </Card>

        {/* Trilha de auditoria */}
        <AuditTrail />
      </div>

      {/* Create User Dialog */}
      <Dialog open={showCreateUser} onOpenChange={setShowCreateUser}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Criar Novo Usuário</DialogTitle>
            <DialogDescription>Adicione um novo usuário ao sistema</DialogDescription>
          </DialogHeader>
          <div style={{ display: 'grid', gap: '1.5rem', padding: '1rem 0' }}>
            <div>
              <Label htmlFor="new-name">Nome Completo</Label>
              <Input
                id="new-name"
                value={newUser.name}
                onChange={(e) => setNewUser({ ...newUser, name: e.target.value })}
                placeholder="João Silva"
                data-testid="new-user-name"
              />
            </div>
            <div>
              <Label htmlFor="new-email">Email</Label>
              <Input
                id="new-email"
                type="email"
                value={newUser.email}
                onChange={(e) => setNewUser({ ...newUser, email: e.target.value })}
                placeholder="joao@bancobmg.com.br"
                data-testid="new-user-email"
              />
            </div>
            <div>
              <Label htmlFor="new-password">Senha</Label>
              <Input
                id="new-password"
                type="password"
                value={newUser.password}
                onChange={(e) => setNewUser({ ...newUser, password: e.target.value })}
                placeholder="Mínimo 8 caracteres"
                data-testid="new-user-password"
              />
            </div>
            <div>
              <Label htmlFor="new-role">Função</Label>
              <Select value={newUser.role} onValueChange={(value) => setNewUser({ ...newUser, role: value })}>
                <SelectTrigger data-testid="new-user-role">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="user">Usuário</SelectItem>
                  <SelectItem value="admin">Administrador</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div style={{ display: 'flex', gap: '1rem', justifyContent: 'flex-end' }}>
              <Button variant="outline" onClick={() => setShowCreateUser(false)}>
                Cancelar
              </Button>
              <Button onClick={handleCreateUser} style={{ background: 'var(--bmg-primary)' }} data-testid="confirm-create-user">
                Criar Usuário
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>

      {/* Edit User Dialog */}
      <Dialog open={showEditUser} onOpenChange={setShowEditUser}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Editar Usuário</DialogTitle>
            <DialogDescription>Atualizar informações do usuário</DialogDescription>
          </DialogHeader>
          <div style={{ display: 'grid', gap: '1.5rem', padding: '1rem 0' }}>
            <div>
              <Label htmlFor="edit-name">Nome</Label>
              <Input
                id="edit-name"
                value={editData.name}
                onChange={(e) => setEditData({ ...editData, name: e.target.value })}
              />
            </div>
            <div>
              <Label htmlFor="edit-role">Função</Label>
              <Select value={editData.role} onValueChange={(value) => setEditData({ ...editData, role: value })}>
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="user">Usuário</SelectItem>
                  <SelectItem value="admin">Administrador</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div style={{ display: 'flex', gap: '1rem', justifyContent: 'flex-end' }}>
              <Button variant="outline" onClick={() => setShowEditUser(false)}>
                Cancelar
              </Button>
              <Button onClick={handleEditUser} style={{ background: 'var(--bmg-primary)' }}>
                Salvar
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>

      {/* Envio do link de redefinição de senha (E08) */}
      <Dialog open={showResetPassword} onOpenChange={setShowResetPassword}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Redefinir senha</DialogTitle>
            <DialogDescription>
              {selectedUser && `Enviar para ${selectedUser.email} um link para ${selectedUser.name} criar uma senha nova.`}
            </DialogDescription>
          </DialogHeader>
          <div style={{ display: 'grid', gap: '1.5rem', padding: '1rem 0' }}>
            <p style={{ fontSize: '0.875rem', color: 'var(--bmg-text-secondary)' }}>
              O link vale por 30 minutos e funciona uma única vez. Você não vê nem define a senha do usuário;
              quando ele usar o link, as sessões abertas dele são encerradas.
            </p>
            <div style={{ display: 'flex', gap: '1rem', justifyContent: 'flex-end' }}>
              <Button variant="outline" onClick={() => setShowResetPassword(false)}>
                Cancelar
              </Button>
              <Button onClick={handleResetPassword} style={{ background: 'var(--bmg-primary)' }} data-testid="send-reset-link-btn">
                Enviar link
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>

      {dialogoConfirmarSenha}
    </div>
  );
};

export default AdminPanel;
