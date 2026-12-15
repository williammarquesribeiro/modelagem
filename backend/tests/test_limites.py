"""Limite de tentativas (força bruta) e limites de tamanho das entradas. Usa um servidor só deste módulo."""
import pyotp

from conftest import Cliente, SENHA_PADRAO


def test_sexta_senha_errada_bloqueia_a_conta(servidor_isolado):
    u = servidor_isolado.criar_usuario()
    codigos = [Cliente(servidor_isolado).login(u["email"], f"errada{i}").status for i in range(6)]
    assert codigos == [401] * 5 + [429]
    # Bloqueada até a senha certa (a janela é de 15 minutos).
    r = Cliente(servidor_isolado).login(u["email"])
    assert r.status == 429 and "Retry-After" in r.headers
    # Fica na auditoria.
    assert servidor_isolado.db.audit_log.count_documents({"evento": "login_bloqueado", "ator": u["email"]}) >= 1


def test_codigo_2fa_bloqueia_apos_5_falhas(servidor_isolado):
    u = servidor_isolado.criar_usuario(com_2fa=False)
    cli = Cliente(servidor_isolado)
    cli.login(u["email"])
    secret = cli.call("POST", "/auth/setup-2fa").json["secret"]
    cli.call("POST", "/auth/enable-2fa", {"token": pyotp.TOTP(secret).now()})
    temp = Cliente(servidor_isolado).login(u["email"]).json["temp_token"]
    corpo = {"email": u["email"], "token": "000000", "temp_token": temp}
    codigos = [Cliente(servidor_isolado).call("POST", "/auth/verify-2fa", corpo).status for _ in range(6)]
    assert codigos == [401] * 5 + [429]


def test_limites_de_tamanho(servidor_isolado):
    admin = servidor_isolado.criar_usuario(role="admin")
    cli = Cliente(servidor_isolado)
    assert cli.login(admin["email"]).status == 200
    assert cli.reautenticar().status == 200  # E08: convidar pede a senha do admin

    def convidar(**campos):
        corpo = {"email": "limite@example.com", "name": "Nome", **campos}
        return cli.call("POST", "/admin/convites", corpo).status

    assert convidar(name="x" * 101) == 422
    assert convidar(role="root") == 422
    assert convidar(email="sem-arroba") == 422

    def aceitar(senha):  # E13: a senha é do convidado, com as mesmas regras
        return cli.call("POST", "/auth/aceitar-convite", {"token": "qualquer", "new_password": senha}).status

    assert aceitar("a" * 73) == 422  # bcrypt só usa 72 bytes
    assert aceitar("curta") == 422

    def criar_projeto(**campos):
        corpo = {"name": "Projeto", "description": "d", "scope": {}, **campos}
        return cli.call("POST", "/projects", corpo).status

    assert criar_projeto(name="x" * 201) == 422
    assert criar_projeto(description="x" * 5001) == 422
    assert criar_projeto(architecture_components=["c"] * 51) == 422
    assert criar_projeto(architecture_components=["x" * 201]) == 422
    assert criar_projeto(data_flow_description="x" * 10001) == 422
    assert criar_projeto(name="x" * 200, architecture_components=["c"] * 50) == 200
