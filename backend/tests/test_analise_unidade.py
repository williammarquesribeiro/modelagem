"""E05: catálogo, validação da resposta do agente e junção com o piso das regras, sem servidor."""
import analise_agente as aa
import catalogo


def _regras():
    return {
        "critical_assets": ["CPF"],
        "threat_vectors": [{"category": "Spoofing", "description": "regra spoof", "likelihood": "High", "impact": "Critical",
                            "affected_components": ["API"]},
                           {"category": "Repudiation", "description": "regra repúdio", "likelihood": "Medium", "impact": "High",
                            "affected_components": ["API"]}],
        "owasp_risks": [{"risk_name": "A01:2021 - Broken Access Control", "description": "r", "severity": "Critical"}],
        "mitre_tactics": [{"tactic": "Impact", "techniques": ["Data Manipulation (T1565)"], "description": "r"}],
        "pasta_analysis": [{"stage": s, "findings": "r", "recommendations": "r"} for s in catalogo.PASTA],
        "mitigation_controls": [{"control_type": "Logging", "description": "r", "priority": "High", "implementation_notes": ""}],
        "action_plan": [{"priority": "High", "action": "r", "framework": "STRIDE", "timeline": "Imediato",
                         "responsible": "x", "success_criteria": "y"}],
        "pentest_recommendation": {"recommended": True, "justification": "r", "pentest_type": "gray-box",
                                   "scope": "", "frequency": "anual", "timing": "pré-produção obrigatório"},
        "risk_score": "High", "summary": "resumo regras", "final_recommendations": "rec regras",
    }


def _agente(**extra):
    base = {"ameacas": [], "owasp": [], "mitre": [], "pasta": [], "controles": [], "plano_de_acao": [],
            "ativos_criticos": [], "risco_geral": "Low", "resumo": "", "recomendacoes_finais": "", "pentest": None,
            "instrucoes_suspeitas": False}
    return {**base, **extra}


def test_catalogo_tem_os_ids_usados_pelas_regras():
    # As regras atuais citam estas táticas e técnicas: precisam existir no catálogo.
    for tatica in ("Credential Access", "Impact", "Initial Access", "Collection"):
        assert catalogo.tatica_por_nome(tatica)
    for tecnica in ("T1110", "T1528", "T1565", "T1190", "T1213", "T1657"):
        assert tecnica in catalogo.TECNICAS
    assert len(catalogo.TATICAS) == 14 and len(catalogo.OWASP) == 10


def test_validar_descarta_o_que_nao_confere():
    limpo, descartados = aa.validar(_agente(
        ameacas=[{"stride": "Spoofing", "elemento": "API", "descricao": "d", "probabilidade": "High", "impacto": "High",
                  "owasp": ["A07:2021", "A99:2021"], "mitre_tecnicas": ["T1110", "T0000"]},
                 {"stride": "Inventada", "elemento": "API", "descricao": "d", "probabilidade": "High", "impacto": "High",
                  "owasp": [], "mitre_tecnicas": []},
                 {"stride": "Tampering", "elemento": "", "descricao": "sem elemento", "probabilidade": "High",
                  "impacto": "High", "owasp": [], "mitre_tecnicas": []}],
        risco_geral="Altíssimo"))
    assert len(limpo["ameacas"]) == 1
    assert limpo["ameacas"][0]["owasp"] == ["A07:2021"] and limpo["ameacas"][0]["mitre_tecnicas"] == ["T1110"]
    assert descartados == 4 and limpo["risco_geral"] is None


def test_juntar_mantem_o_piso_e_nao_baixa_o_risco():
    limpo, _ = aa.validar(_agente(ameacas=[{"stride": "Spoofing", "elemento": "App", "descricao": "d",
                                            "probabilidade": "High", "impacto": "High", "owasp": [], "mitre_tecnicas": []}]))
    final = aa.juntar(_regras(), limpo)
    por_categoria = {t["category"]: t["origem"] for t in final["threat_vectors"]}
    assert por_categoria == {"Spoofing": "agente", "Repudiation": "regras"}
    assert [o["origem"] for o in final["owasp_risks"]] == ["regras"]
    assert final["risk_score"] == "High"  # o agente disse Low; as regras mandam no mínimo
    assert final["pentest_recommendation"]["recommended"] is True
    assert all(p["origem"] == "regras" for p in final["pasta_analysis"])  # PASTA do agente incompleta
    assert all(i["id"] for i in final["threat_vectors"] + final["mitigation_controls"] + final["action_plan"])


def test_so_regras_marca_origem_e_id():
    r = aa.so_regras(_regras())
    assert all(t["origem"] == "regras" and t["id"] for t in r["threat_vectors"])
