"""Gestão de usuários pelo admin e trilha de auditoria."""
from conftest import Cliente, SENHA_PADRAO


def test_admin_lista_usuarios_sem_segredos(servidor, admin):
    _, cli = admin
    r = cli.call("GET", "/admin/users")
    assert r.status == 200
    for u in r.json:
        assert not {"password_hash", "totp_secret", "token_version"} & set(u)


def test_usuario_comum_nao_acessa_admin(servidor, usuario):
    cli = Cliente(servidor)
    cli.login(usuario["email"])
    assert cli.call("GET", "/admin/users").status == 403
    assert cli.call("GET", "/admin/audit").status == 403


def test_admin_cria_edita_e_exclui_usuario(servidor, admin):
    _, cli = admin
    assert cli.reautenticar().status == 200  # E08: ações sensíveis pedem a senha do admin
    # E13: o usuário entra por convite e escolhe a própria senha.
    r = cli.call("POST", "/admin/convites", {"email": "Criado.Pelo@Admin.com", "name": "Criado"})
    assert r.status == 200 and r.json["convite"]["email"] == "criado.pelo@admin.com"
    token = r.json["link"].split("#token=")[1]
    assert Cliente(servidor).call("POST", "/auth/aceitar-convite", {"token": token, "new_password": SENHA_PADRAO}).status == 200
    uid = servidor.db.users.find_one({"email": "criado.pelo@admin.com"})["id"]
    assert cli.call("PUT", f"/admin/users/{uid}", {"name": "Editado", "role": "admin"}).status == 200
    doc = servidor.db.users.find_one({"id": uid})
    assert doc["name"] == "Editado" and doc["role"] == "admin"
    assert cli.call("DELETE", f"/admin/users/{uid}").status == 200
    assert servidor.db.users.find_one({"id": uid}) is None


def test_desativar_derruba_a_sessao_e_login_fica_generico(servidor, admin):
    _, cli = admin
    u = servidor.criar_usuario()
    sessao = Cliente(servidor)
    sessao.login(u["email"])
    cli.reautenticar()
    assert cli.call("PUT", f"/admin/users/{u['id']}", {"is_active": False}).status == 200
    assert sessao.call("GET", "/auth/me").status == 401
    assert Cliente(servidor).login(u["email"]).json == {"detail": "Email ou senha incorretos"}


def test_reset_de_senha_por_link_derruba_a_sessao(servidor, admin):
    _, cli = admin
    u = servidor.criar_usuario()
    sessao = Cliente(servidor)
    sessao.login(u["email"])
    cli.reautenticar()
    assert cli.call("POST", f"/admin/users/{u['id']}/reset-password").status == 200
    token = servidor.ultimo_token_de_redefinicao(u["email"])
    assert Cliente(servidor).call("POST", "/auth/redefinir-senha", {"token": token, "new_password": "NovaSenha456"}).status == 200
    assert sessao.call("GET", "/auth/me").status == 401
    assert Cliente(servidor).login(u["email"], "NovaSenha456").status == 200


def test_admin_nao_tira_o_proprio_acesso(servidor, admin):
    doc, cli = admin
    cli.reautenticar()
    assert cli.call("PUT", f"/admin/users/{doc['id']}", {"role": "user"}).status == 400
    assert cli.call("PUT", f"/admin/users/{doc['id']}", {"is_active": False}).status == 400
    assert cli.call("DELETE", f"/admin/users/{doc['id']}").status == 400


def test_auditoria_registra_login_falhas_e_acoes_do_admin(servidor, admin):
    doc, cli = admin
    alvo = servidor.criar_usuario()
    Cliente(servidor).login(alvo["email"], "SenhaErrada99")
    Cliente(servidor).login("sem.conta.auditoria@example.com", "QualquerSenha1")
    cli.reautenticar()
    cli.call("POST", f"/admin/users/{alvo['id']}/reset-password")
    token = servidor.ultimo_token_de_redefinicao(alvo["email"])
    Cliente(servidor).call("POST", "/auth/redefinir-senha", {"token": token, "new_password": "NovaSenha456"})

    falhas = cli.call("GET", f"/admin/audit?ator={alvo['email']}&so_falhas=true").json
    assert any(r["evento"] == "login_falha" and r["detalhes"]["motivo"] == "senha_errada" for r in falhas)
    sem_conta = cli.call("GET", "/admin/audit?ator=sem.conta.auditoria@example.com").json
    assert sem_conta[0]["detalhes"]["motivo"] == "sem_conta"

    acoes = cli.call("GET", f"/admin/audit?ator={doc['email']}").json
    assert any(r["evento"] == "admin_link_redefinicao_enviado" and r["alvo"] == alvo["email"] for r in acoes)
    assert any(r["evento"] == "reautenticacao" and r["sucesso"] for r in acoes)
    assert any(r["evento"] == "login" for r in acoes)
    assert cli.call("GET", f"/admin/audit?ator={alvo['email']}&evento=senha_redefinida_por_link").json

    # Nada sensível vai para a trilha: nem senhas, nem o token do link.
    for r in servidor.db.audit_log.find({}, {"_id": 0}):
        texto = str(r)
        assert "SenhaErrada99" not in texto and "NovaSenha456" not in texto and "QualquerSenha1" not in texto
        assert token not in texto
