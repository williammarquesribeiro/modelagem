"""E13: acesso por convite com perfil definido pelo admin e 2FA obrigatório no primeiro acesso."""
from datetime import datetime, timedelta, timezone

import pyotp
import pytest

import convites
from conftest import SENHA_PADRAO, Cliente, Servidor


def _admin(servidor):
    doc = servidor.criar_usuario(role="admin")
    cli = Cliente(servidor)
    assert cli.login(doc["email"]).status == 200
    assert cli.reautenticar().status == 200
    return doc, cli


def _convidar(cli, email, nome="Convidado", perfil="user"):
    r = cli.call("POST", "/admin/convites", {"email": email, "name": nome, "role": perfil})
    assert r.status == 200, r
    return r.json["convite"], r.json["link"].split("#token=")[1]


def _aceitar(servidor, token, senha=SENHA_PADRAO):
    return Cliente(servidor).call("POST", "/auth/aceitar-convite", {"token": token, "new_password": senha})


def _email_unico(prefixo):
    return f"{prefixo}.{datetime.now().strftime('%H%M%S%f')}@example.com"


# ---------------------------------------------------------------- fluxo completo

def test_convite_cria_conta_com_perfil_do_admin_e_exige_2fa(servidor):
    adm, cli = _admin(servidor)
    email = _email_unico("convidado")
    convite, token = _convidar(cli, email, "Fulana", "admin")
    assert convite["status"] == "pendente" and convite["perfil"] == "admin"

    # O email chegou com o link; o banco guarda só o hash do token, nunca uma senha.
    msgs = servidor.emails_para(email)
    assert msgs and token in msgs[-1].get_content()
    doc = servidor.db.convites.find_one({"email": email})
    assert token not in str(doc) and "password" not in str(doc)

    # A página de aceite mostra quem foi convidado e com qual perfil.
    r = Cliente(servidor).call("POST", "/auth/convite", {"token": token})
    assert r.status == 200 and r.json["email"] == email and r.json["perfil"] == "admin"

    assert _aceitar(servidor, token).status == 200
    user = servidor.db.users.find_one({"email": email})
    assert user["role"] == "admin" and user["name"] == "Fulana" and user["totp_enabled"] is False

    # Primeiro acesso: só consegue configurar o 2FA.
    novo = Cliente(servidor)
    r = novo.login(email)
    assert r.status == 200 and r.json["user"]["precisa_ativar_2fa"] is True
    assert novo.call("GET", "/projects").status == 403
    secret = novo.call("POST", "/auth/setup-2fa").json["secret"]
    assert novo.call("POST", "/auth/enable-2fa", {"token": pyotp.TOTP(secret).now()}).status == 200
    assert novo.call("GET", "/projects").status == 200

    eventos = {d["evento"] for d in servidor.db.audit_log.find({"alvo": email})}
    assert {"convite_criado", "convite_aceito"} <= eventos


def test_convite_vale_uma_unica_vez(servidor):
    _, cli = _admin(servidor)
    _, token = _convidar(cli, _email_unico("uma.vez"))
    assert _aceitar(servidor, token).status == 200
    r = _aceitar(servidor, token, "OutraSenha#2026")
    assert r.status == 400 and "já foi usado" in r.json["detail"]


def test_convidado_nao_escolhe_o_proprio_perfil(servidor):
    _, cli = _admin(servidor)
    email = _email_unico("perfil")
    _, token = _convidar(cli, email, perfil="user")
    r = Cliente(servidor).call("POST", "/auth/aceitar-convite",
                               {"token": token, "new_password": SENHA_PADRAO, "role": "admin"})
    assert r.status == 422
    assert _aceitar(servidor, token).status == 200
    assert servidor.db.users.find_one({"email": email})["role"] == "user"


# ---------------------------------------------------------------- cancelar, vencer, reenviar

def test_convite_cancelado_e_recusado_e_auditado(servidor):
    _, cli = _admin(servidor)
    email = _email_unico("cancelado")
    convite, token = _convidar(cli, email)
    assert cli.call("DELETE", f"/admin/convites/{convite['id']}").status == 200
    r = _aceitar(servidor, token)
    assert r.status == 400 and "cancelado" in r.json["detail"]
    assert servidor.db.users.find_one({"email": email}) is None
    assert servidor.db.audit_log.find_one({"evento": "convite_cancelado", "alvo": email})
    # Cancelar de novo: já encerrado.
    assert cli.call("DELETE", f"/admin/convites/{convite['id']}").status == 404


def test_convite_vencido_e_recusado_e_reenviar_gera_link_novo(servidor):
    _, cli = _admin(servidor)
    email = _email_unico("vencido")
    convite, token = _convidar(cli, email)
    servidor.db.convites.update_one({"id": convite["id"]},
                                    {"$set": {"expira_em": datetime.now(timezone.utc) - timedelta(minutes=1)}})
    r = Cliente(servidor).call("POST", "/auth/convite", {"token": token})
    assert r.status == 400 and "venceu" in r.json["detail"]
    assert servidor.db.audit_log.find_one({"evento": "convite_expirado", "alvo": email})
    lista = {c["id"]: c for c in cli.call("GET", "/admin/convites").json}
    assert lista[convite["id"]]["status"] == "expirado"

    r = cli.call("POST", f"/admin/convites/{convite['id']}/reenviar")
    assert r.status == 200 and r.json["convite"]["status"] == "pendente"
    novo_token = r.json["link"].split("#token=")[1]
    assert novo_token != token
    assert _aceitar(servidor, token).status == 400  # o link antigo deixou de valer
    assert _aceitar(servidor, novo_token).status == 200
    assert servidor.db.audit_log.find_one({"evento": "convite_reenviado", "alvo": email})


def test_novo_convite_para_o_mesmo_email_cancela_o_anterior(servidor):
    _, cli = _admin(servidor)
    email = _email_unico("duas.vezes")
    primeiro, token1 = _convidar(cli, email, perfil="admin")
    _, token2 = _convidar(cli, email, perfil="user")
    assert servidor.db.convites.find_one({"id": primeiro["id"]})["status"] == "cancelado"
    assert _aceitar(servidor, token1).status == 400
    assert _aceitar(servidor, token2).status == 200
    assert servidor.db.users.find_one({"email": email})["role"] == "user"


# ---------------------------------------------------------------- regras do admin

def test_nao_convida_email_ja_cadastrado(servidor):
    _, cli = _admin(servidor)
    existente = servidor.criar_usuario()
    r = cli.call("POST", "/admin/convites", {"email": existente["email"], "name": "X"})
    assert r.status == 400


def test_convidar_exige_admin_e_reautenticacao(servidor):
    u = servidor.criar_usuario()
    comum = Cliente(servidor)
    comum.login(u["email"])
    assert comum.call("POST", "/admin/convites", {"email": "a@example.com", "name": "A"}).status == 403
    assert comum.call("GET", "/admin/convites").status == 403

    adm = servidor.criar_usuario(role="admin")
    cli = Cliente(servidor)
    cli.login(adm["email"])
    r = cli.call("POST", "/admin/convites", {"email": "b@example.com", "name": "B"})
    assert r.status == 428


def test_token_invalido_e_recusado_sem_dizer_de_quem_e(servidor):
    r = Cliente(servidor).call("POST", "/auth/convite", {"token": "nao-existe"})
    assert r.status == 400 and "inválido" in r.json["detail"]


# ---------------------------------------------------------------- link fora do laboratório

@pytest.fixture(scope="module")
def servidor_smtp():
    """Email por SMTP sem servidor configurado: o envio falha, como num SMTP fora do ar."""
    s = Servidor(cadastro_publico=False, ambiente_extra={"EMAIL_MODO": "smtp", "EMAIL_SMTP_HOST": ""})
    yield s
    s.encerrar()


def test_email_fora_do_ar_nao_deixa_convite_pendente_nem_mostra_o_link(servidor_smtp):
    _, cli = _admin(servidor_smtp)
    email = _email_unico("sem.smtp")
    r = cli.call("POST", "/admin/convites", {"email": email, "name": "Sem SMTP"})
    assert r.status == 502 and "#token=" not in r.corpo.decode()
    assert servidor_smtp.db.convites.count_documents({"email": email}) == 0
    assert servidor_smtp.db.audit_log.find_one({"evento": "convite_criado", "alvo": email, "sucesso": False})


@pytest.mark.parametrize("modo,visivel", [("arquivo", True), ("", True), ("smtp", False), ("SMTP", False),
                                          ("outro", False)])
def test_link_so_aparece_na_console_no_modo_arquivo(monkeypatch, modo, visivel):
    monkeypatch.setenv("EMAIL_MODO", modo)
    assert convites.link_visivel_na_console() is visivel


# ---------------------------------------------------------------- primeiro admin pelo servidor

def test_script_convida_o_primeiro_admin(servidor):
    import os
    import subprocess
    import sys

    from conftest import BACKEND_DIR, MONGO_URL

    email = _email_unico("primeiro.admin")
    env = {**os.environ, "MONGO_URL": MONGO_URL, "DB_NAME": servidor.db_name}
    r = subprocess.run([sys.executable, "convidar_admin.py", email, "Primeira Admin"], cwd=BACKEND_DIR, env=env,
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr
    token = r.stdout.split("#token=")[1].split()[0]
    assert _aceitar(servidor, token).status == 200
    assert servidor.db.users.find_one({"email": email})["role"] == "admin"
    # De novo para quem já tem conta: recusa e aponta o promover_admin.py.
    r = subprocess.run([sys.executable, "convidar_admin.py", email, "Primeira Admin"], cwd=BACKEND_DIR, env=env,
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 1 and "promover_admin.py" in r.stdout
