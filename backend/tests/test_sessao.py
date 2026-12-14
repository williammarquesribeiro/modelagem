"""Sessão em cookie HttpOnly, proteção CSRF, logout que revoga no servidor e troca da própria senha."""
from conftest import Cliente, SENHA_PADRAO


def test_login_grava_cookie_httponly_strict_sem_token_no_corpo(servidor, usuario):
    cli = Cliente(servidor)
    r = cli.login(usuario["email"])
    assert r.status == 200
    assert "access_token" not in r.json
    set_cookie = r.headers.get("Set-Cookie", "").lower()
    assert "bmg_session=" in set_cookie
    assert "httponly" in set_cookie
    assert "samesite=strict" in set_cookie
    assert "path=/api" in set_cookie


def test_me_pela_sessao_sem_segredos(servidor, usuario):
    cli = Cliente(servidor)
    cli.login(usuario["email"])
    r = cli.call("GET", "/auth/me")
    assert r.status == 200
    me = r.json
    assert me["email"] == usuario["email"]
    for campo in ("password_hash", "totp_secret", "token_version"):
        assert campo not in me


def test_sem_sessao_recebe_401(servidor):
    assert Cliente(servidor).call("GET", "/projects").status == 401


def test_alteracao_com_cookie_sem_x_requested_with_e_recusada(servidor, usuario):
    cli = Cliente(servidor)
    cli.login(usuario["email"])
    sem_cabecalho = Cliente(servidor, xrw=False, jar=cli.jar)
    r = sem_cabecalho.call("POST", "/projects", {"name": "x", "description": "x", "scope": {}})
    assert r.status == 403
    # Leitura (GET) com o cookie continua funcionando sem o cabeçalho.
    assert sem_cabecalho.call("GET", "/projects").status == 200


def test_logout_revoga_o_token_no_servidor(servidor, usuario):
    cli = Cliente(servidor)
    cli.login(usuario["email"])
    token = cli.cookie().value
    assert cli.call("POST", "/auth/logout").status == 200
    assert cli.cookie() is None
    # O mesmo token, reapresentado, não vale mais.
    assert Cliente(servidor).call("GET", "/auth/me", bearer=token).status == 401
    assert servidor.db.revoked_tokens.count_documents({}) >= 1


def test_logout_sem_sessao_nao_quebra(servidor):
    assert Cliente(servidor).call("POST", "/auth/logout").status == 200


def test_troca_de_senha_mantem_esta_sessao_e_derruba_as_outras(servidor):
    u = servidor.criar_usuario()
    esta, outra = Cliente(servidor), Cliente(servidor)
    esta.login(u["email"])
    outra.login(u["email"])
    r = esta.call("POST", "/auth/change-password", {"current_password": SENHA_PADRAO, "new_password": "NovaSenha456"})
    assert r.status == 200, r
    assert esta.call("GET", "/auth/me").status == 200
    assert outra.call("GET", "/auth/me").status == 401
    assert Cliente(servidor).login(u["email"], "NovaSenha456").status == 200
    assert Cliente(servidor).login(u["email"], SENHA_PADRAO).status == 401


def test_troca_de_senha_com_senha_atual_errada_da_400_e_nao_derruba(servidor, usuario):
    cli = Cliente(servidor)
    cli.login(usuario["email"])
    r = cli.call("POST", "/auth/change-password", {"current_password": "Errada9999", "new_password": "NovaSenha456"})
    assert r.status == 400
    assert cli.call("GET", "/auth/me").status == 200


def test_troca_de_senha_igual_a_atual_e_recusada(servidor, usuario):
    cli = Cliente(servidor)
    cli.login(usuario["email"])
    r = cli.call("POST", "/auth/change-password", {"current_password": SENHA_PADRAO, "new_password": SENHA_PADRAO})
    assert r.status == 400


def test_bearer_continua_aceito_para_scripts(servidor, usuario):
    cli = Cliente(servidor)
    cli.login(usuario["email"])
    token = cli.cookie().value
    assert Cliente(servidor, xrw=False).call("POST", "/projects", {"name": "via bearer", "description": "x", "scope": {}},
                                              bearer=token).status == 200
