"""E07: endurecimento complementar. Cadastro sem papel, 2FA, acessos negados na auditoria, paginação, limites de uso
e regressão de controle de acesso (sem sessão, objeto de outro usuário) e de injeção NoSQL."""
import io

import pyotp
from PIL import Image

from conftest import SENHA_PADRAO, Cliente

ROTAS_DE_OBJETO = [
    ("GET", "/projects/{pid}", None),
    ("DELETE", "/projects/{pid}", None),
    ("POST", "/projects/{pid}/analyze", None),
    ("GET", "/projects/{pid}/download-pdf", None),
    ("POST", "/projects/{pid}/analise/remover", {"itens": ["x"]}),
    ("PUT", "/projects/{pid}/analise/textos", {"summary": "s", "final_recommendations": "r"}),
    ("POST", "/projects/{pid}/analise/aprovar", None),
    ("GET", "/diagrams/{did}", None),
]


def _logado(servidor, role="user", com_2fa=None):
    u = servidor.criar_usuario(role=role, com_2fa=com_2fa)
    cli = Cliente(servidor)
    assert cli.login(u["email"]).status == 200
    return u, cli


def _png() -> bytes:
    saida = io.BytesIO()
    Image.new("RGB", (8, 8), "white").save(saida, format="PNG")
    return saida.getvalue()


def _projeto_com_diagrama_e_analise(cli):
    did = cli.enviar_arquivo("/diagrams", "a.png", _png()).json["id"]
    pid = cli.call("POST", "/projects", {"name": "P", "description": "d", "scope": {"has_auth_flow": True},
                                         "diagram_id": did}).json["id"]
    assert cli.call("POST", f"/projects/{pid}/analyze").status == 200
    return pid, did


# ---------------------------------------------------------------- controle de acesso (regressão)

def test_todas_as_rotas_protegidas_exigem_sessao(servidor):
    anonimo = Cliente(servidor)
    rotas = [("GET", "/projects", None), ("GET", "/projects/resumo", None),
             ("POST", "/projects", {"name": "x", "description": "x", "scope": {}}),
             ("POST", "/deteccao-escopo", {"description": "x"})]
    rotas += [(m, p.format(pid="qualquer", did="qualquer"), c) for m, p, c in ROTAS_DE_OBJETO]
    for metodo, caminho, corpo in rotas:
        assert anonimo.call(metodo, caminho, corpo).status == 401, (metodo, caminho)
    assert anonimo.enviar_arquivo("/diagrams", "a.png", _png()).status == 401


def test_objeto_de_outro_usuario_e_negado_em_todas_as_rotas(servidor):
    _, dono = _logado(servidor)
    _, outro = _logado(servidor)
    pid, did = _projeto_com_diagrama_e_analise(dono)
    for metodo, caminho, corpo in ROTAS_DE_OBJETO:
        r = outro.call(metodo, caminho.format(pid=pid, did=did), corpo)
        assert r.status == 403, (metodo, caminho, r)
    assert all(p["id"] != pid for p in outro.call("GET", "/projects").json)
    assert dono.call("GET", f"/projects/{pid}").status == 200  # o dono continua com acesso


def test_operadores_de_consulta_no_corpo_sao_recusados(servidor):
    anonimo = Cliente(servidor)
    assert anonimo.call("POST", "/auth/login", {"email": {"$ne": ""}, "password": {"$ne": ""}}).status == 422
    assert anonimo.call("POST", "/auth/login", {"email": "a@b.com", "password": {"$gt": ""}}).status == 422
    _, cli = _logado(servidor)
    assert cli.call("POST", "/projects", {"name": {"$gt": ""}, "description": "d", "scope": {}}).status == 422
    assert cli.call("GET", "/projects/%7B%22%24ne%22%3A%22%22%7D").status == 404  # id com operador é só texto


# ---------------------------------------------------------------- cadastro e criação pelo admin

def test_admin_convida_com_papel_e_campo_extra_e_recusado(servidor, admin):
    _, cli = admin
    cli.reautenticar()  # E08
    r = cli.call("POST", "/admin/convites", {"email": "novo.admin@example.com", "name": "Novo", "role": "admin"})
    assert r.status == 200 and servidor.db.convites.find_one({"email": "novo.admin@example.com"})["perfil"] == "admin"
    # E13: o admin não define senha (nem ativa/desativa) no convite.
    for extra in ({"password": SENHA_PADRAO}, {"is_active": False}):
        r = cli.call("POST", "/admin/convites", {"email": "x@example.com", "name": "X", **extra})
        assert r.status == 422
    assert cli.call("POST", "/admin/users", {"email": "y@example.com", "password": SENHA_PADRAO, "name": "Y"}).status == 405


# ---------------------------------------------------------------- 2FA

def test_desativar_2fa_sem_codigo_valido_e_recusado_e_auditado(servidor):
    u, cli = _logado(servidor, com_2fa=False)
    secret = cli.call("POST", "/auth/setup-2fa").json["secret"]
    cli.call("POST", "/auth/enable-2fa", {"token": pyotp.TOTP(secret).now()})
    invalido = "000000" if pyotp.TOTP(secret).now() != "000000" else "111111"
    r = cli.call("POST", "/auth/disable-2fa", {"password": SENHA_PADRAO, "token": invalido})
    assert r.status == 400 and r.json["detail"] == "Senha ou código incorretos"
    assert servidor.db.users.find_one({"email": u["email"]})["totp_enabled"] is True
    assert servidor.db.audit_log.count_documents({"evento": "2fa_desativacao_recusada", "ator": u["email"]}) == 1


def test_configurar_2fa_tem_limite_por_hora(servidor):
    _, cli = _logado(servidor, com_2fa=False)
    for _ in range(10):
        assert cli.call("POST", "/auth/setup-2fa").status == 200
    assert cli.call("POST", "/auth/setup-2fa").status == 429


def test_envio_de_diagramas_tem_limite_por_hora(servidor):
    _, cli = _logado(servidor)
    for _ in range(30):
        assert cli.enviar_arquivo("/diagrams", "a.png", _png()).status == 200
    assert cli.enviar_arquivo("/diagrams", "a.png", _png()).status == 429


# ---------------------------------------------------------------- acessos negados na auditoria

def test_acesso_negado_de_usuario_comum_vai_para_a_trilha(servidor, admin):
    u, comum = _logado(servidor)
    assert comum.call("GET", "/admin/stats").status == 403
    reg = servidor.db.audit_log.find_one({"evento": "acesso_negado", "ator": u["email"]})
    assert reg and reg["alvo"] == "GET /api/admin/stats" and reg["sucesso"] is False
    _, cli_admin = admin
    negados = cli_admin.call("GET", "/admin/audit?so_acessos_negados=true").json
    assert negados and all(r["evento"] in ("acesso_negado", "acesso_nao_autenticado") for r in negados)


def test_401_em_rota_protegida_e_agregado_por_ip(servidor_isolado):
    anonimo = Cliente(servidor_isolado)
    for _ in range(3):
        assert anonimo.call("GET", "/projects").status == 401
    assert anonimo.call("GET", "/auth/me").status == 401  # checagem normal de sessão: não registra
    regs = list(servidor_isolado.db.audit_log.find({"evento": "acesso_nao_autenticado"}))
    assert len(regs) == 1 and regs[0]["alvo"] == "GET /api/projects"


# ---------------------------------------------------------------- paginação

def test_listagem_de_projetos_paginada_com_total_e_resumo(servidor):
    _, cli = _logado(servidor)
    for i in range(3):
        cli.call("POST", "/projects", {"name": f"P{i}", "description": "d", "scope": {}})
    pag1 = cli.call("GET", "/projects?limite=2&pagina=1")
    assert len(pag1.json) == 2 and pag1.headers["X-Total-Count"] == "3"
    assert pag1.json[0]["name"] == "P2"  # mais novo primeiro
    assert len(cli.call("GET", "/projects?limite=2&pagina=2").json) == 1
    assert cli.call("GET", "/projects?limite=101").status == 422
    resumo = cli.call("GET", "/projects/resumo").json
    assert resumo["total"] == 3 and resumo["pending"] == 3 and resumo["high_risk"] == 0


def test_listagem_de_usuarios_do_admin_paginada(servidor, admin):
    _, cli = admin
    r = cli.call("GET", "/admin/users?limite=1")
    assert r.status == 200 and len(r.json) == 1 and int(r.headers["X-Total-Count"]) >= 2
    assert cli.call("GET", "/admin/users?limite=500").status == 422
