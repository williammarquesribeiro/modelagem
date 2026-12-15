"""E10: cookie de sessão (some ao fechar o navegador), expiração por inatividade e 2FA obrigatório para admin."""
from datetime import datetime, timedelta, timezone

import pyotp
import pytest

from conftest import Cliente, Servidor


def _jti_da_sessao(servidor, email):
    return servidor.db.sessoes_atividade.find_one({"email": email}, sort=[("ultima_atividade", -1)])["jti"]


def _envelhecer(servidor, jti, minutos):
    """Simula a sessão parada: recua a última atividade."""
    quando = datetime.now(timezone.utc) - timedelta(minutes=minutos)
    servidor.db.sessoes_atividade.update_one({"jti": jti}, {"$set": {"ultima_atividade": quando}})


@pytest.fixture(scope="module")
def servidor_configurado():
    """Prazo de inatividade curto e 2FA de admin desligado, para conferir que as duas opções valem."""
    s = Servidor(cadastro_publico=False, ambiente_extra={
        "SESSAO_INATIVIDADE_MINUTOS": "5", "ADMIN_2FA_OBRIGATORIO": "false",
    })
    yield s
    s.encerrar()


# ---------------------------------------------------------------- cookie de sessão

def test_cookie_de_sessao_sem_max_age_nem_expires(servidor, usuario):
    r = Cliente(servidor).login(usuario["email"])
    assert r.status == 200
    set_cookie = r.headers.get("Set-Cookie", "").lower()
    assert "bmg_session=" in set_cookie
    assert "max-age" not in set_cookie and "expires" not in set_cookie


def test_cookie_de_sessao_tambem_depois_do_2fa(servidor):
    admin = servidor.criar_usuario(role="admin")
    r = Cliente(servidor).login(admin["email"])  # completa o 2FA
    assert r.status == 200
    set_cookie = r.headers.get("Set-Cookie", "").lower()
    assert "bmg_session=" in set_cookie and "max-age" not in set_cookie


# ---------------------------------------------------------------- inatividade

def test_sessao_parada_alem_do_prazo_expira_e_o_token_e_revogado(servidor, usuario):
    cli = Cliente(servidor)
    cli.login(usuario["email"])
    token = cli.cookie().value
    jti = _jti_da_sessao(servidor, usuario["email"])
    _envelhecer(servidor, jti, 31)

    r = cli.call("GET", "/projects")
    assert r.status == 401
    assert "inatividade" in r.json["detail"]
    # Revogado: nem o mesmo token reapresentado volta a valer.
    assert Cliente(servidor).call("GET", "/auth/me", bearer=token).status == 401
    assert servidor.db.revoked_tokens.find_one({"jti": jti}) is not None
    assert servidor.db.sessoes_atividade.find_one({"jti": jti}) is None
    assert servidor.db.audit_log.find_one({"evento": "sessao_expirada_inatividade", "ator": usuario["email"]})


def test_uso_dentro_do_prazo_renova_a_atividade(servidor, usuario):
    cli = Cliente(servidor)
    cli.login(usuario["email"])
    jti = _jti_da_sessao(servidor, usuario["email"])
    _envelhecer(servidor, jti, 25)

    r = cli.call("GET", "/projects")
    assert r.status == 200
    restante = int(r.headers["X-Sessao-Restante"])
    assert 30 * 60 - 5 <= restante <= 30 * 60  # renovou: o prazo voltou ao começo
    ultima = servidor.db.sessoes_atividade.find_one({"jti": jti})["ultima_atividade"].replace(tzinfo=timezone.utc)
    assert datetime.now(timezone.utc) - ultima < timedelta(minutes=1)


def test_resposta_autenticada_informa_o_tempo_restante(servidor, usuario):
    cli = Cliente(servidor)
    cli.login(usuario["email"])
    r = cli.call("GET", "/auth/me")
    assert 0 < int(r.headers["X-Sessao-Restante"]) <= 30 * 60
    # Sem sessão, não há tempo restante a informar.
    assert "X-Sessao-Restante" not in Cliente(servidor).call("GET", "/auth/config").headers


def test_logout_apaga_o_registro_de_atividade(servidor, usuario):
    cli = Cliente(servidor)
    cli.login(usuario["email"])
    jti = _jti_da_sessao(servidor, usuario["email"])
    assert cli.call("POST", "/auth/logout").status == 200
    assert servidor.db.sessoes_atividade.find_one({"jti": jti}) is None


def test_prazo_de_inatividade_vem_do_env(servidor_configurado):
    assert Cliente(servidor_configurado).call("GET", "/auth/config").json["sessao_inatividade_minutos"] == 5
    u = servidor_configurado.criar_usuario()
    cli = Cliente(servidor_configurado)
    cli.login(u["email"])
    assert int(cli.call("GET", "/auth/me").headers["X-Sessao-Restante"]) <= 5 * 60
    _envelhecer(servidor_configurado, _jti_da_sessao(servidor_configurado, u["email"]), 6)
    assert cli.call("GET", "/auth/me").status == 401


def test_config_padrao_informa_30_minutos(servidor):
    assert Cliente(servidor).call("GET", "/auth/config").json["sessao_inatividade_minutos"] == 30


# ---------------------------------------------------------------- 2FA obrigatório para admin

def test_admin_sem_2fa_so_consegue_ativar_o_2fa(servidor):
    admin = servidor.criar_usuario(role="admin", com_2fa=False)
    cli = Cliente(servidor)
    r = cli.login(admin["email"])
    assert r.status == 200 and r.json["user"]["precisa_ativar_2fa"] is True

    me = cli.call("GET", "/auth/me")
    assert me.status == 200 and me.json["precisa_ativar_2fa"] is True
    for metodo, rota in (("GET", "/projects"), ("GET", "/admin/users"), ("GET", "/admin/audit")):
        negado = cli.call(metodo, rota)
        assert negado.status == 403, rota
        assert negado.headers.get("X-2FA") == "obrigatorio"

    segredo = cli.call("POST", "/auth/setup-2fa").json["secret"]
    assert cli.call("POST", "/auth/enable-2fa", {"token": pyotp.TOTP(segredo).now()}).status == 200

    # Com o 2FA ativo, a mesma sessão já usa o sistema.
    assert cli.call("GET", "/auth/me").json["precisa_ativar_2fa"] is False
    assert cli.call("GET", "/admin/users").status == 200
    assert cli.call("GET", "/projects").status == 200


def test_bloqueio_do_admin_sem_2fa_fica_na_auditoria(servidor):
    admin = servidor.criar_usuario(role="admin", com_2fa=False)
    cli = Cliente(servidor)
    cli.login(admin["email"])
    cli.call("GET", "/admin/users")
    assert servidor.db.audit_log.find_one({"ator": admin["email"], "alvo": "GET /api/admin/users", "sucesso": False})


def test_usuario_comum_sem_2fa_tambem_precisa_ativar(servidor):
    # E13: o 2FA passou a ser obrigatório para todos, não só para admin (E10).
    u = servidor.criar_usuario(com_2fa=False)
    cli = Cliente(servidor)
    r = cli.login(u["email"])
    assert r.json["user"]["precisa_ativar_2fa"] is True
    r = cli.call("GET", "/projects")
    assert r.status == 403 and r.headers["X-2FA"] == "obrigatorio"
    secret = cli.call("POST", "/auth/setup-2fa").json["secret"]
    assert cli.call("POST", "/auth/enable-2fa", {"token": pyotp.TOTP(secret).now()}).status == 200
    assert cli.call("GET", "/projects").status == 200


def test_usuario_com_2fa_usa_o_sistema(servidor, usuario):
    cli = Cliente(servidor)
    r = cli.login(usuario["email"])
    assert r.json["user"]["precisa_ativar_2fa"] is False
    assert cli.call("GET", "/projects").status == 200


def test_2fa_de_admin_pode_ser_desligado_pelo_env(servidor_configurado):
    admin = servidor_configurado.criar_usuario(role="admin", com_2fa=False)
    cli = Cliente(servidor_configurado)
    r = cli.login(admin["email"])
    assert r.json["user"]["precisa_ativar_2fa"] is False
    assert cli.call("GET", "/admin/users").status == 200
