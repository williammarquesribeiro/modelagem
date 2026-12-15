"""E08: redefinição de senha por link enviado ao e-mail e reautenticação do admin com janela de 5 minutos."""
from datetime import datetime, timedelta, timezone

import pytest

from conftest import SENHA_PADRAO, Cliente, Servidor

NOVA = "NovaSenha456"


def _admin(servidor):
    doc = servidor.criar_usuario(role="admin")
    cli = Cliente(servidor)
    assert cli.login(doc["email"]).status == 200
    return doc, cli


def _pedir_link(servidor, cli_admin, alvo):
    assert cli_admin.reautenticar().status == 200
    r = cli_admin.call("POST", f"/admin/users/{alvo['id']}/reset-password")
    assert r.status == 200, r
    return servidor.ultimo_token_de_redefinicao(alvo["email"])


def _redefinir(servidor, token, senha=NOVA):
    return Cliente(servidor).call("POST", "/auth/redefinir-senha", {"token": token, "new_password": senha})


# ---------------------------------------------------------------- link de redefinição

def test_link_chega_por_email_e_o_admin_nao_ve_nem_define_a_senha(servidor):
    _, adm = _admin(servidor)
    alvo = servidor.criar_usuario()
    adm.reautenticar()
    # Mandar uma senha no corpo não tem efeito: a rota não aceita mais senha definida pelo admin.
    r = adm.call("POST", f"/admin/users/{alvo['id']}/reset-password", {"new_password": "SenhaDoAdmin1"})
    assert r.status == 200 and alvo["email"] in r.json["message"]
    assert Cliente(servidor).login(alvo["email"], "SenhaDoAdmin1").status == 401
    msg = servidor.emails_para(alvo["email"])[-1]
    corpo = msg.get_content()
    assert "http://localhost:3000/redefinir-senha#token=" in corpo and "30 minutos" in corpo
    token = servidor.ultimo_token_de_redefinicao(alvo["email"])
    assert token not in r.corpo.decode()  # o link só vai para o e-mail do usuário
    assert servidor.db.senha_links.find_one({"hash": token}) is None  # no banco, só o hash


def test_link_funciona_uma_vez_e_encerra_as_sessoes(servidor):
    _, adm = _admin(servidor)
    alvo = servidor.criar_usuario()
    sessao = Cliente(servidor)
    sessao.login(alvo["email"])
    token = _pedir_link(servidor, adm, alvo)
    assert _redefinir(servidor, token).status == 200
    assert sessao.call("GET", "/auth/me").status == 401
    assert Cliente(servidor).login(alvo["email"], NOVA).status == 200
    segunda = _redefinir(servidor, token, "OutraSenha789")
    assert segunda.status == 400 and "inválido" in segunda.json["detail"]


def test_link_expirado_adulterado_ou_substituido_e_recusado(servidor):
    _, adm = _admin(servidor)
    alvo = servidor.criar_usuario()
    primeiro = _pedir_link(servidor, adm, alvo)
    segundo = _pedir_link(servidor, adm, alvo)
    assert _redefinir(servidor, primeiro).status == 400  # o link novo invalida o anterior
    assert _redefinir(servidor, segundo + "x").status == 400  # adulterado
    servidor.db.senha_links.update_many({}, {"$set": {"expira_em": datetime.now(timezone.utc) - timedelta(minutes=1)}})
    assert _redefinir(servidor, segundo).status == 400  # expirado
    assert Cliente(servidor).login(alvo["email"]).status == 200  # a senha antiga continua valendo
    assert servidor.db.audit_log.count_documents({"evento": "link_redefinicao_invalido"}) >= 3


def test_link_respeita_a_politica_de_senha_e_conta_desativada(servidor):
    _, adm = _admin(servidor)
    alvo = servidor.criar_usuario()
    token = _pedir_link(servidor, adm, alvo)
    assert _redefinir(servidor, token, "curta").status == 422
    assert _redefinir(servidor, token).status == 200  # 422 não gasta o link
    inativo = servidor.criar_usuario(ativo=False)
    adm.reautenticar()
    assert adm.call("POST", f"/admin/users/{inativo['id']}/reset-password").status == 400


@pytest.fixture(scope="module")
def servidor_sem_smtp():
    s = Servidor(cadastro_publico=False, ambiente_extra={"EMAIL_MODO": "smtp", "EMAIL_SMTP_HOST": ""})
    yield s
    s.encerrar()


def test_falha_no_envio_nao_deixa_link_valido(servidor_sem_smtp):
    s = servidor_sem_smtp
    _, adm = _admin(s)
    alvo = s.criar_usuario()
    adm.reautenticar()
    r = adm.call("POST", f"/admin/users/{alvo['id']}/reset-password")
    assert r.status == 502 and "não foi enviado" in r.json["detail"]
    assert s.db.senha_links.count_documents({"user_id": alvo["id"]}) == 0


def test_link_invalido_tem_limite_por_ip(servidor_isolado):
    for _ in range(10):
        assert _redefinir(servidor_isolado, "token-que-nao-existe").status == 400
    assert _redefinir(servidor_isolado, "token-que-nao-existe").status == 429


# ---------------------------------------------------------------- reautenticação do admin

@pytest.mark.parametrize("metodo,caminho,corpo", [
    ("POST", "/admin/users/{id}/reset-password", None),
    ("DELETE", "/admin/users/{id}", None),
    ("PUT", "/admin/users/{id}", {"role": "admin"}),
    ("PUT", "/admin/users/{id}", {"is_active": False}),
    ("POST", "/admin/convites", {"email": "reauth.novo@example.com", "name": "N"}),
])
def test_acao_sensivel_sem_reautenticacao_pede_a_senha(servidor, metodo, caminho, corpo):
    _, adm = _admin(servidor)
    alvo = servidor.criar_usuario()
    r = adm.call(metodo, caminho.format(id=alvo["id"]), corpo)
    assert r.status == 428 and r.headers["X-Reautenticacao"] == "necessaria"
    assert servidor.db.users.find_one({"id": alvo["id"]})["is_active"] is True
    assert servidor.db.users.count_documents({"email": "reauth.novo@example.com"}) == 0
    assert servidor.db.convites.count_documents({"email": "reauth.novo@example.com"}) == 0


def test_trocar_so_o_nome_nao_pede_reautenticacao(servidor):
    _, adm = _admin(servidor)
    alvo = servidor.criar_usuario()
    assert adm.call("PUT", f"/admin/users/{alvo['id']}", {"name": "Só o nome"}).status == 200


def test_reautenticacao_vale_5_minutos_so_na_mesma_sessao(servidor):
    doc, adm = _admin(servidor)
    alvo = servidor.criar_usuario()
    errada = adm.reautenticar("SenhaErrada1")
    assert errada.status == 400
    assert adm.reautenticar().status == 200
    assert adm.call("PUT", f"/admin/users/{alvo['id']}", {"is_active": False}).status == 200
    assert adm.call("PUT", f"/admin/users/{alvo['id']}", {"is_active": True}).status == 200  # ainda na janela

    outra_sessao = Cliente(servidor)
    outra_sessao.login(doc["email"])
    assert outra_sessao.call("PUT", f"/admin/users/{alvo['id']}", {"is_active": False}).status == 428

    servidor.db.reautenticacoes.update_many({"email": doc["email"]},
                                            {"$set": {"ate": datetime.now(timezone.utc) - timedelta(seconds=1)}})
    assert adm.call("PUT", f"/admin/users/{alvo['id']}", {"is_active": False}).status == 428  # janela expirou
    eventos = [r["sucesso"] for r in servidor.db.audit_log.find({"evento": "reautenticacao", "ator": doc["email"]})]
    assert False in eventos and True in eventos
    # 428 não é acesso negado: não polui a trilha de acessos negados.
    assert servidor.db.audit_log.count_documents({"evento": "acesso_negado", "ator": doc["email"]}) == 0
