"""E06: tokens e custo de cada chamada à IA, relatório do admin e teto de gasto mensal."""
import pytest

from conftest import Cliente, IASimulada, Servidor

PRECOS = {"IA_PRECO_ENTRADA_USD_MTOK": "4", "IA_PRECO_SAIDA_USD_MTOK": "20", "IA_COTACAO_BRL": "5"}
# Uso simulado padrão: 1000 tokens de entrada e 500 de saída -> 1000*4/1e6 + 500*20/1e6 = 0,014 dólar por chamada.
CUSTO_CHAMADA = 0.014
TEXTO = "Aplicativo onde o cliente faz login com senha e envia PIX para terceiros."
VAZIO = {"itens": [], "fluxos": [], "declara_uso_interno": [], "instrucoes_suspeitas": False}


def _servidor_com_ia(extra):
    ia = IASimulada()
    s = Servidor(cadastro_publico=False, ambiente_extra={
        "IA_PROVEDOR": "simulado", "IA_SIMULADO_ARQUIVO": str(ia.arquivo), **extra})
    return s, ia


@pytest.fixture(scope="module")
def custo():
    s, ia = _servidor_com_ia(PRECOS)
    yield s, ia
    s.encerrar()


@pytest.fixture(scope="module")
def teto():
    # Teto de 0,016: a 1ª chamada (0,014) passa dos 80%; a 2ª atinge o teto; a 3ª já roda sem IA.
    s, ia = _servidor_com_ia({**PRECOS, "IA_TETO_MENSAL_USD": "0.016"})
    yield s, ia
    s.encerrar()


def _logado(servidor, role="user"):
    u = servidor.criar_usuario(role=role)
    cli = Cliente(servidor)
    assert cli.login(u["email"]).status == 200
    return u, cli


def test_cada_chamada_grava_tokens_preco_e_custo(custo):
    servidor, ia = custo
    u, cli = _logado(servidor)
    ia.responder(texto=VAZIO)
    r = cli.call("POST", "/deteccao-escopo", {"description": TEXTO})
    assert r.status == 200, r
    assert r.json["uso"]["custo_usd"] == pytest.approx(CUSTO_CHAMADA)
    assert r.json["uso"]["entrada"] == 1000 and r.json["uso"]["saida"] == 500

    reg = servidor.db.uso_ia.find_one({"operacao_id": r.json["id"]})
    assert reg["tarefa"] == "texto" and reg["modelo"] == "simulado" and reg["sucesso"] is True
    assert reg["usuario"] == u["email"]
    assert reg["custo_usd"] == pytest.approx(CUSTO_CHAMADA)
    # O preço usado fica gravado: mudar o .env depois não reescreve o passado.
    assert reg["precos_usd_mtok"] == {"entrada": 4.0, "saida": 20.0, "cache_leitura": 0.4, "cache_escrita": 5.0}
    aud = servidor.db.audit_log.find_one({"evento": "escopo_detectado", "alvo": r.json["id"]})
    assert aud["detalhes"]["custo_usd"] == pytest.approx(CUSTO_CHAMADA)
    assert aud["detalhes"]["tokens_saida"] == 500


def test_texto_e_diagrama_somam_duas_chamadas_e_ligam_ao_projeto(custo):
    from test_deteccao_escopo import _png

    servidor, ia = custo
    _, cli = _logado(servidor)
    ia.responder(texto=VAZIO, diagrama={"componentes": [], "fluxos": [], "itens": [], "instrucoes_suspeitas": False})
    did = cli.enviar_arquivo("/diagrams", "a.png", _png()).json["id"]
    det = cli.call("POST", "/deteccao-escopo", {"description": TEXTO, "diagram_id": did}).json
    assert det["uso"]["chamadas"] == 2
    assert det["uso"]["custo_usd"] == pytest.approx(2 * CUSTO_CHAMADA)

    decisoes = [{"ref": s["tipo"], "decisao": "confirmado"} for s in det["sugestoes"] if s["confianca"] != "nao_encontrado"]
    p = cli.call("POST", "/projects", {"name": "Projeto medido", "description": TEXTO, "scope": {},
                                        "deteccao_id": det["id"], "decisoes": decisoes, "diagram_id": did}).json
    assert servidor.db.uso_ia.count_documents({"operacao_id": det["id"], "projeto_id": p["id"]}) == 2


def test_recusa_do_modelo_tambem_entra_no_custo(custo):
    servidor, ia = custo
    _, cli = _logado(servidor)
    ia.responder(texto="recusa")
    r = cli.call("POST", "/deteccao-escopo", {"description": TEXTO}).json
    assert r["ia"]["usada"] is False
    reg = servidor.db.uso_ia.find_one({"operacao_id": r["id"]})
    assert reg["sucesso"] is False and "recusou" in reg["erro"]
    assert reg["custo_usd"] == pytest.approx(CUSTO_CHAMADA)


def test_relatorio_do_admin_por_analise_modelo_projeto_e_usuario(custo):
    servidor, ia = custo
    _, admin = _logado(servidor, role="admin")
    _, comum = _logado(servidor)
    assert comum.call("GET", "/admin/custo-ia").status == 403

    ia.responder(texto=VAZIO)
    comum.call("POST", "/deteccao-escopo", {"description": TEXTO})
    rel = admin.call("GET", "/admin/custo-ia").json
    assert rel["precos_usd_mtok"]["entrada"] == 4.0 and rel["cotacao_brl"] == 5.0 and rel["teto_usd"] is None
    assert rel["gasto_usd"] == pytest.approx(rel["totais"]["custo_usd"]) and rel["gasto_usd"] > 0
    linha = next(o for o in rel["por_operacao"] if o["operacao"] == "deteccao_escopo")
    assert linha["quantidade"] >= 1 and linha["minimo"] <= linha["media"] <= linha["maximo"]
    assert linha["media_entrada"] >= 1000
    assert any(m["modelo"] == "simulado" for m in rel["por_modelo"])
    assert any(p["nome"] == "Projeto medido" for p in rel["por_projeto"])
    assert any(u["chamadas"] >= 1 for u in rel["por_usuario"])
    assert admin.call("GET", "/admin/custo-ia?mes=2020-01").json["totais"]["chamadas"] == 0
    assert admin.call("GET", "/admin/custo-ia?mes=janeiro").status == 422


def test_teto_avisa_aos_80_por_cento_e_desliga_a_ia_ao_atingir(teto):
    servidor, ia = teto
    _, cli = _logado(servidor)
    _, admin = _logado(servidor, role="admin")
    ia.responder(texto=VAZIO)

    primeira = cli.call("POST", "/deteccao-escopo", {"description": TEXTO}).json
    assert primeira["ia"]["usada"] is True
    rel = admin.call("GET", "/admin/custo-ia").json
    assert rel["aviso_80"] is True and rel["ia_bloqueada_por_teto"] is False
    assert servidor.db.audit_log.count_documents({"evento": "ia_teto_80"}) == 1

    cli.call("POST", "/deteccao-escopo", {"description": TEXTO})  # 0,028 >= 0,016: teto atingido
    assert servidor.db.audit_log.count_documents({"evento": "ia_teto_atingido"}) == 1

    bloqueada = cli.call("POST", "/deteccao-escopo", {"description": TEXTO}).json
    assert bloqueada["ia"]["usada"] is False
    assert any("teto de gasto" in a for a in bloqueada["avisos"])
    assert any(s["evidencias"] for s in bloqueada["sugestoes"])  # as regras continuam valendo
    assert bloqueada["uso"]["chamadas"] == 0
    assert admin.call("GET", "/admin/custo-ia").json["ia_bloqueada_por_teto"] is True
    # O aviso de cada nível sai uma vez só no mês.
    assert servidor.db.audit_log.count_documents({"evento": "ia_teto_80"}) == 1

    decisoes = [{"ref": s["tipo"], "decisao": "descartado"} for s in bloqueada["sugestoes"] if s["confianca"] != "nao_encontrado"]
    r = cli.call("POST", "/projects", {"name": "Sem IA", "description": TEXTO, "scope": {"has_cash_flow": True},
                                        "deteccao_id": bloqueada["id"], "decisoes": decisoes})
    assert r.status == 200


def test_sem_preco_configurado_registra_tokens_sem_custo(servidor_ia, ia_simulada):
    _, cli = _logado(servidor_ia)
    ia_simulada.responder(texto=VAZIO)
    r = cli.call("POST", "/deteccao-escopo", {"description": TEXTO}).json
    assert r["uso"]["custo_usd"] is None and r["uso"]["saida"] == 500
    reg = servidor_ia.db.uso_ia.find_one({"operacao_id": r["id"]})
    assert reg["precos_usd_mtok"] is None and reg["custo_usd"] is None
