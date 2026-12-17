"""E16: a análise roda em segundo plano (202), não abre duas execuções no mesmo projeto e se recupera de reinício."""
import time
import uuid
from datetime import datetime, timezone

from conftest import Cliente, Servidor
from test_analise_agente import _logado, _projeto, _resposta


def test_pedido_responde_202_na_hora_e_o_rascunho_chega_depois(servidor_ia, ia_simulada):
    _, cli = _logado(servidor_ia)
    pid = _projeto(cli)
    ia_simulada.responder(analise=_resposta(), atraso_segundos=1.5)
    inicio = time.monotonic()
    r = cli.analisar(pid, esperar=False)
    assert r.status == 202, r
    assert time.monotonic() - inicio < 1.5
    assert r.json["status"] == "analyzing"
    assert cli.call("GET", f"/projects/{pid}").json["status"] == "analyzing"
    p = cli.esperar_analise(pid)
    assert p["status"] == "completed" and p["analise_status"] == "rascunho"
    assert p["analise_meta"]["modo"] == "regras_e_agente" and p["analise_meta"]["tentativas_ia"] == 1
    assert p.get("analise_erro") is None
    assert servidor_ia.db.audit_log.count_documents({"evento": "analise_gerada", "alvo": pid}) == 1


def test_segundo_pedido_durante_a_analise_e_recusado(servidor_ia, ia_simulada):
    _, cli = _logado(servidor_ia)
    pid = _projeto(cli)
    ia_simulada.responder(analise=_resposta(), atraso_segundos=1.5)
    assert cli.analisar(pid, esperar=False).status == 202
    r = cli.analisar(pid, esperar=False)
    assert r.status == 409, r
    assert "em andamento" in r.json["detail"]
    cli.esperar_analise(pid)
    # Uma execução só: um registro de entradas e um evento de auditoria.
    assert servidor_ia.db.analises_entradas.count_documents({"project_id": pid}) == 1
    assert servidor_ia.db.audit_log.count_documents({"evento": "analise_gerada", "alvo": pid}) == 1
    # Terminada a análise, pode pedir de novo.
    ia_simulada.responder(analise=_resposta())
    assert cli.analisar(pid).status == 202


def test_pedido_recusado_nao_gasta_o_limite_por_hora(ia_simulada):
    s = Servidor(cadastro_publico=False, ambiente_extra={
        "IA_PROVEDOR": "simulado", "IA_SIMULADO_ARQUIVO": str(ia_simulada.arquivo), "ANALISE_LIMITE_POR_HORA": "2"})
    try:
        _, cli = _logado(s)
        pid = _projeto(cli)
        ia_simulada.responder(analise=_resposta(), atraso_segundos=1)
        assert cli.analisar(pid, esperar=False).status == 202
        for _ in range(3):
            assert cli.analisar(pid, esperar=False).status == 409
        cli.esperar_analise(pid)
        ia_simulada.responder(analise=_resposta())
        assert cli.analisar(pid).status == 202  # os 409 não contaram
        assert cli.analisar(pid).status == 429  # o limite de 2 por hora continua valendo
    finally:
        s.encerrar()


def test_falha_inesperada_vira_failed_com_mensagem_sem_detalhe_interno(servidor_ia, ia_simulada):
    _, cli = _logado(servidor_ia)
    pid = _projeto(cli)
    # Diagrama apontando para um registro sem bytes: a análise quebra lá dentro, depois do 202.
    servidor_ia.db.diagramas.insert_one({"id": "diagrama-quebrado", "nome": "x.png"})
    servidor_ia.db.projects.update_one({"id": pid}, {"$set": {"diagram": {"id": "diagrama-quebrado"}}})
    ia_simulada.responder(analise=_resposta())
    assert cli.analisar(pid).status == 202
    p = cli.call("GET", f"/projects/{pid}").json
    assert p["status"] == "failed"
    assert p["analise_erro"] == "Não foi possível concluir a análise. Tente novamente."
    # Pode tentar de novo depois da falha; o erro anterior some quando a nova análise começa.
    servidor_ia.db.projects.update_one({"id": pid}, {"$unset": {"diagram": ""}})
    assert cli.analisar(pid).status == 202
    p = cli.call("GET", f"/projects/{pid}").json
    assert p["status"] == "completed" and p.get("analise_erro") is None


def test_reinicio_no_meio_da_analise_libera_o_projeto():
    s = Servidor(cadastro_publico=False)
    try:
        u = s.criar_usuario()
        cli = Cliente(s)
        assert cli.login(u["email"]).status == 200
        agora = datetime.now(timezone.utc).isoformat()
        preso = {"id": str(uuid.uuid4()), "owner_id": u["id"], "name": "Preso", "description": "d", "scope": {},
                 "architecture_components": [], "integrations": [], "data_types": [], "status": "analyzing",
                 "created_at": agora, "updated_at": agora}
        s.db.projects.insert_one(dict(preso))
        s.reiniciar()
        cli = Cliente(s)
        assert cli.login(u["email"]).status == 200
        p = cli.call("GET", f"/projects/{preso['id']}").json
        assert p["status"] == "failed"
        assert "servidor reiniciou" in p["analise_erro"]
        assert cli.analisar(preso["id"]).status == 202
        assert cli.call("GET", f"/projects/{preso['id']}").json["status"] == "completed"
    finally:
        s.encerrar()
