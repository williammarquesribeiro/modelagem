"""PDF com texto do usuário, nome de arquivo seguro, posse dos projetos e cabeçalhos de segurança."""
import re

from conftest import Cliente


def _logado(servidor):
    u = servidor.criar_usuario()
    cli = Cliente(servidor)
    assert cli.login(u["email"]).status == 200
    return u, cli


def test_pdf_com_marcacao_no_texto_gera_e_nome_de_arquivo_e_seguro(servidor):
    _, cli = _logado(servidor)
    r = cli.call("POST", "/projects", {
        "name": 'Projeto <b>ção</b> & "aspas"\r\nX-Injetado: 1',
        "description": 'x <img src="http://127.0.0.1:9/x"/> A&B <para>',
        "scope": {"has_auth_flow": True},
        "architecture_components": ["API <gateway>"],
    })
    assert r.status == 200, r
    pid = r.json["id"]
    assert cli.call("POST", f"/projects/{pid}/analyze").status == 200
    assert cli.call("POST", f"/projects/{pid}/analise/aprovar").status == 200  # E05: PDF só de análise aprovada
    pdf = cli.call("GET", f"/projects/{pid}/download-pdf")
    assert pdf.status == 200 and pdf.corpo[:4] == b"%PDF"
    assert pdf.headers.get("X-Injetado") is None
    assert re.fullmatch(r'attachment; filename="laudo_ameacas_[A-Za-z0-9_-]+\.pdf"', pdf.headers["Content-Disposition"])
    assert servidor.db.audit_log.count_documents({"evento": "laudo_baixado", "alvo": pid}) == 1


def test_usuario_nao_acessa_projeto_de_outro(servidor):
    _, dono = _logado(servidor)
    _, outro = _logado(servidor)
    pid = dono.call("POST", "/projects", {"name": "Meu", "description": "d", "scope": {}}).json["id"]
    assert outro.call("GET", f"/projects/{pid}").status == 403
    assert outro.call("DELETE", f"/projects/{pid}").status == 403
    assert all(p["id"] != pid for p in outro.call("GET", "/projects").json)


def test_cabecalhos_de_seguranca_na_api(servidor):
    r = Cliente(servidor).call("GET", "/")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'none'" in r.headers["Content-Security-Policy"]
    assert r.headers["Cache-Control"] == "no-store"


def test_erro_interno_nao_vaza_detalhe(servidor):
    _, cli = _logado(servidor)
    # Projeto gravado direto no banco com dado inválido: a análise quebra lá dentro.
    servidor.db.projects.insert_one({
        "id": "quebrado", "owner_id": servidor.db.users.find_one({}, sort=[("_id", -1)])["id"],
        "name": "q", "description": "q", "scope": {}, "architecture_components": [], "integrations": [],
        "data_types": [], "status": "pending", "created_at": "data-invalida", "updated_at": "data-invalida",
    })
    r = cli.call("POST", "/projects/quebrado/analyze")
    assert r.status == 500
    assert "data-invalida" not in r.corpo.decode() and "Traceback" not in r.corpo.decode()
