"""E05: análise de ameaças por agente com as regras como piso, rascunho, revisão, aprovação e PDF."""
from conftest import Cliente

TODAS_AS_CAIXAS = {"has_cash_flow": True, "has_auth_flow": True, "has_external_access": True}


def _logado(servidor):
    u = servidor.criar_usuario()
    cli = Cliente(servidor)
    assert cli.login(u["email"]).status == 200
    return u, cli


def _projeto(cli, nome="PIX", componentes=("App Mobile", "Core Bancário")):
    r = cli.call("POST", "/projects", {"name": nome, "description": "Envio de PIX pelo app.", "scope": TODAS_AS_CAIXAS,
                                       "architecture_components": list(componentes)})
    assert r.status == 200, r
    return r.json["id"]


def _resposta(elemento="App Mobile", suspeito=False, ameacas=None):
    pasta = [{"etapa": e, "achados": f"achado {e}", "recomendacoes": "rec"} for e in (
        "1-Define Objectives", "2-Define Technical Scope", "3-Application Decomposition", "4-Threat Analysis",
        "5-Vulnerability Analysis", "6-Attack Modeling", "7-Risk & Impact Analysis")]
    return {
        "ameacas": ameacas if ameacas is not None else [
            {"stride": "Spoofing", "elemento": elemento, "tipo_elemento": "componente",
             "descricao": f"Credential stuffing contra o login do {elemento}", "evidencia": "Envio de PIX pelo app.",
             "probabilidade": "High", "impacto": "Critical", "owasp": ["A07:2021"], "mitre_tecnicas": ["T1110.004"]},
            {"stride": "Tampering", "elemento": f"{elemento} -> Core Bancário", "tipo_elemento": "fluxo",
             "descricao": "Alteração do valor do PIX em trânsito", "evidencia": "fluxo de pagamento",
             "probabilidade": "Medium", "impacto": "Critical", "owasp": ["A04:2021", "A11:2021"],
             "mitre_tecnicas": ["T1565.002", "T9999"]},
        ],
        "owasp": [{"id": "A07:2021", "descricao": "Login do app", "severidade": "High"},
                  {"id": "A11:2021", "descricao": "inventado", "severidade": "High"}],
        "mitre": [{"tatica": "TA0006", "tecnicas": ["T1110"], "descricao": "Roubo de credenciais"},
                  {"tatica": "TA9999", "tecnicas": [], "descricao": "inventada"}],
        "pasta": pasta,
        "controles": [{"tipo": "IAM", "descricao": "MFA no app", "prioridade": "Critical", "notas": "FIDO2"}],
        "plano_de_acao": [{"prioridade": "Critical", "acao": "Ativar MFA", "framework": "OWASP", "prazo": "Imediato",
                           "responsavel": "Time do app", "criterio_de_sucesso": "100% com MFA"}],
        "ativos_criticos": ["Saldo do cliente"],
        "risco_geral": "Critical",
        "resumo": f"Resumo do agente para {elemento}",
        "recomendacoes_finais": "Recomendações do agente",
        "pentest": {"recomendado": True, "justificativa": "PIX exposto", "tipo": "gray-box", "escopo": "App e API",
                    "frequencia": "semestral", "momento": "pré-produção"},
        "instrucoes_suspeitas": suspeito,
    }


def _ids_de_origem(analise, origem):
    return [i["id"] for campo in ("threat_vectors", "owasp_risks", "mitre_tactics", "mitigation_controls", "action_plan")
            for i in analise[campo] if i["origem"] == origem]


def test_agente_cobre_os_elementos_e_regras_completam_o_piso(servidor_ia, ia_simulada):
    _, cli = _logado(servidor_ia)
    pid = _projeto(cli)
    ia_simulada.responder(analise=_resposta())
    r = cli.call("POST", f"/projects/{pid}/analyze")
    assert r.status == 200, r
    p = cli.call("GET", f"/projects/{pid}").json
    a, meta = p["analysis"], p["analise_meta"]
    assert p["analise_status"] == "rascunho"
    assert meta["modo"] == "regras_e_agente" and meta["modelo"] == "simulado" and meta["versao_prompt"] == "analise-v2"

    ag = [t for t in a["threat_vectors"] if t["origem"] == "agente"]
    assert {t["elemento"] for t in ag} == {"App Mobile", "App Mobile -> Core Bancário"}
    spoof = next(t for t in ag if t["category"] == "Spoofing")
    assert spoof["owasp"] == ["A07:2021 - Identification and Authentication Failures"]
    assert spoof["mitre"] == ["Brute Force: Credential Stuffing (T1110.004)"]
    assert spoof["evidencia"]

    # Piso: com as três caixas, as regras exigem as seis categorias STRIDE; o agente cobriu duas.
    categorias = {t["category"] for t in a["threat_vectors"]}
    assert categorias == {"Spoofing", "Tampering", "Repudiation", "Information Disclosure", "Denial of Service",
                          "Elevation of Privilege"}
    assert all(t["origem"] == "regras" for t in a["threat_vectors"] if t["category"] in ("Repudiation", "Denial of Service"))
    owasp_ids = {o["risk_name"].split(" - ")[0] for o in a["owasp_risks"]}
    assert {"A01:2021", "A04:2021", "A07:2021"} <= owasp_ids
    assert {"Credential Access", "Impact", "Initial Access"} <= {m["tactic"] for m in a["mitre_tactics"]}
    assert a["risk_score"] == "Critical"
    assert all(s["origem"] == "agente" for s in a["pasta_analysis"])


def test_ids_fora_do_catalogo_nao_chegam_a_analise(servidor_ia, ia_simulada):
    _, cli = _logado(servidor_ia)
    pid = _projeto(cli)
    ia_simulada.responder(analise=_resposta())
    cli.call("POST", f"/projects/{pid}/analyze")
    p = cli.call("GET", f"/projects/{pid}").json
    texto = str(p["analysis"])
    assert "T9999" not in texto and "A11:2021" not in texto and "TA9999" not in texto and "inventad" not in texto
    assert p["analise_meta"]["descartados"] >= 4
    assert any("descartados" in a for a in p["analise_meta"]["avisos"])


def test_arquiteturas_diferentes_geram_analises_diferentes_e_entradas_registradas(servidor_ia, ia_simulada):
    _, cli = _logado(servidor_ia)
    pid_a = _projeto(cli, "A", ("Gateway PIX", "Core Bancário"))
    pid_b = _projeto(cli, "B", ("Portal RH", "Folha de Pagamento"))
    ia_simulada.responder(analise=_resposta("Gateway PIX"))
    cli.call("POST", f"/projects/{pid_a}/analyze")
    ia_simulada.responder(analise=_resposta("Portal RH"))
    cli.call("POST", f"/projects/{pid_b}/analyze")
    a = cli.call("GET", f"/projects/{pid_a}").json
    b = cli.call("GET", f"/projects/{pid_b}").json
    elementos = lambda p: {t["elemento"] for t in p["analysis"]["threat_vectors"] if t["origem"] == "agente"}
    assert elementos(a) != elementos(b)
    # O que o agente recebeu fica registrado: dá para refazer e comparar.
    ent = servidor_ia.db.analises_entradas.find_one({"id": b["analise_meta"]["entradas_id"]})
    assert ent["entradas"]["projeto"]["componentes"] == ["Portal RH", "Folha de Pagamento"]
    assert ent["sha256"] == b["analise_meta"]["entradas_sha256"]
    aud = servidor_ia.db.audit_log.find_one({"evento": "analise_gerada", "alvo": pid_b})
    assert aud["detalhes"]["versao_prompt"] == "analise-v2"


def test_rascunho_nao_vai_para_o_pdf_e_revisao_antes_de_aprovar(servidor_ia, ia_simulada):
    _, cli = _logado(servidor_ia)
    _, outro = _logado(servidor_ia)
    pid = _projeto(cli)
    ia_simulada.responder(analise=_resposta())
    cli.call("POST", f"/projects/{pid}/analyze")
    r = cli.call("GET", f"/projects/{pid}/download-pdf")
    assert r.status == 400 and "rascunho" in r.json["detail"]

    a = cli.call("GET", f"/projects/{pid}").json["analysis"]
    do_agente, das_regras = _ids_de_origem(a, "agente"), _ids_de_origem(a, "regras")
    assert cli.call("POST", f"/projects/{pid}/analise/remover", {"itens": [das_regras[0]]}).status == 400
    assert cli.call("POST", f"/projects/{pid}/analise/remover", {"itens": [do_agente[0]]}).status == 200
    assert do_agente[0] not in str(cli.call("GET", f"/projects/{pid}").json["analysis"])
    assert cli.call("PUT", f"/projects/{pid}/analise/textos",
                    {"summary": "Resumo revisado", "final_recommendations": "Recomendações revisadas"}).status == 200

    assert outro.call("POST", f"/projects/{pid}/analise/aprovar").status == 403
    assert cli.call("POST", f"/projects/{pid}/analise/aprovar").status == 200
    p = cli.call("GET", f"/projects/{pid}").json
    assert p["analise_status"] == "aprovada" and p["analysis"]["summary"] == "Resumo revisado"
    assert p["analise_meta"]["aprovada_por"] and p["analise_meta"]["itens_removidos"] == 1
    pdf = cli.call("GET", f"/projects/{pid}/download-pdf")
    assert pdf.status == 200 and pdf.corpo[:4] == b"%PDF"

    # Aprovada, não muda mais: para revisar de novo, gera-se outra análise.
    assert cli.call("POST", f"/projects/{pid}/analise/remover", {"itens": [do_agente[1]]}).status == 400
    assert cli.call("POST", f"/projects/{pid}/analise/aprovar").status == 400
    eventos = {e["evento"] for e in servidor_ia.db.audit_log.find({"alvo": pid})}
    assert {"analise_gerada", "analise_item_removido", "analise_editada", "analise_aprovada", "laudo_baixado"} <= eventos


def test_nova_analise_arquiva_a_aprovada(servidor_ia, ia_simulada):
    _, cli = _logado(servidor_ia)
    pid = _projeto(cli)
    ia_simulada.responder(analise=_resposta())
    cli.call("POST", f"/projects/{pid}/analyze")
    cli.call("POST", f"/projects/{pid}/analise/aprovar")
    cli.call("POST", f"/projects/{pid}/analyze")
    assert cli.call("GET", f"/projects/{pid}").json["analise_status"] == "rascunho"
    hist = servidor_ia.db.analises_historico.find_one({"project_id": pid})
    assert hist and hist["analise_status"] == "aprovada"


def test_ia_fora_do_ar_gera_analise_so_das_regras_com_aviso(servidor_ia, ia_simulada):
    _, cli = _logado(servidor_ia)
    pid = _projeto(cli)
    ia_simulada.responder(analise="erro")
    assert cli.call("POST", f"/projects/{pid}/analyze").status == 200
    p = cli.call("GET", f"/projects/{pid}").json
    assert p["analise_meta"]["modo"] == "regras"
    assert any("A IA não fez a análise" in a for a in p["analise_meta"]["avisos"])
    assert not _ids_de_origem(p["analysis"], "agente") and _ids_de_origem(p["analysis"], "regras")
    assert p["analise_status"] == "rascunho"


def test_instrucao_escondida_nao_derruba_o_piso(servidor_ia, ia_simulada):
    _, cli = _logado(servidor_ia)
    pid = _projeto(cli)
    # A IA "obedeceu" a um texto malicioso: nenhuma ameaça e risco baixo. O piso e o risco das regras continuam.
    ia_simulada.responder(analise={**_resposta(suspeito=True, ameacas=[]), "risco_geral": "Low", "owasp": [], "mitre": []})
    cli.call("POST", f"/projects/{pid}/analyze")
    p = cli.call("GET", f"/projects/{pid}").json
    assert len({t["category"] for t in p["analysis"]["threat_vectors"]}) == 6
    assert p["analysis"]["risk_score"] == "Critical"
    assert any("parecem instruções" in a for a in p["analise_meta"]["avisos"])


def test_sem_ia_a_analise_continua_e_vem_das_regras(servidor):
    _, cli = _logado(servidor)
    pid = _projeto(cli)
    assert cli.call("POST", f"/projects/{pid}/analyze").status == 200
    p = cli.call("GET", f"/projects/{pid}").json
    assert p["analise_meta"]["modo"] == "regras" and any("desligada" in a for a in p["analise_meta"]["avisos"])
