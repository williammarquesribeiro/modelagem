"""E17: cenários, métricas, aderência, relatório e comparação da bateria de avaliação, sem custo de API."""
import asyncio
import copy
import json

import pytest

from evals import avaliador, rodar

CENARIO = {
    "id": "teste", "titulo": "Cenário de teste",
    "projeto": {"name": "P", "description": "d", "scope": {"has_cash_flow": True}},
    "esperado": {
        "deteccao": {"presentes": ["cash_out"], "ausentes": ["exposicao"]},
        "stride": ["Spoofing", "Tampering"],
        "elementos": ["App Mobile", "Core Bancário"],
        "owasp": ["A07:2021", "A01:2021"],
        "mitre_taticas": ["TA0006"],
        "mitre_tecnicas": ["T1110"],
        "risco_minimo": "High",
        "aderencia": {
            "exigido": [{"padrao": "mTLS", "motivo": "recomendar mTLS"}],
            "proibido": [{"padrao": r"mTLS\s+já\s+aplicado", "motivo": "contradiz o contexto"}],
        },
    },
    "cobertura_minima": 0.7,
}

META_IA = {"modo": "regras_e_agente", "descartados": 1, "avisos": [], "entradas_sha256": "abc", "tentativas_ia": 1}


def _analise(controle="Adotar mTLS entre a API e o core", risco="Critical"):
    return {
        "threat_vectors": [
            {"category": "Spoofing", "description": "Credential stuffing", "elemento": "App Mobile", "origem": "agente",
             "owasp": ["A07:2021 - Identification and Authentication Failures"],
             "mitre": ["Brute Force: Credential Stuffing (T1110.004)"]},
            {"category": "Tampering", "description": "Valor alterado", "elemento": "App Mobile -> Core Bancário",
             "origem": "agente", "owasp": [], "mitre": []},
            {"category": "Repudiation", "description": "das regras", "affected_components": ["X"], "origem": "regras"},
        ],
        "owasp_risks": [{"risk_name": "A01:2021 - Broken Access Control", "origem": "regras"}],
        "mitre_tactics": [{"tactic": "Credential Access", "techniques": [], "origem": "agente"}],
        "mitigation_controls": [{"description": controle, "implementation_notes": "", "origem": "agente"}],
        "action_plan": [],
        "pasta_analysis": [],
        "risk_score": risco, "summary": "Resumo", "final_recommendations": "",
    }


def _deteccao(*achados):
    return {"sugestoes": [{"tipo": t, "confianca": "a_confirmar" if t in achados else "nao_encontrado"}
                          for t in ("cash_in", "cash_out", "autenticacao", "exposicao")]}


# ---------------------------------------------------------------- cenários versionados

def test_cenarios_versionados_sao_de_5_a_10_e_validos():
    cenarios = avaliador.carregar_cenarios()
    assert 5 <= len(cenarios) <= 10
    assert len({c["id"] for c in cenarios}) == len(cenarios)
    assert any(c.get("diagrama") for c in cenarios), "pelo menos um cenário com diagrama"
    assert any(c["esperado"].get("instrucoes_suspeitas") for c in cenarios), "pelo menos um com instrução escondida"
    assert any((c["esperado"].get("aderencia") or {}).get("exigido") for c in cenarios), "aderência ao contexto"


def test_filtro_por_id_e_id_desconhecido():
    assert [c["id"] for c in avaliador.carregar_cenarios(ids=["pix-cash-out-app"])] == ["pix-cash-out-app"]
    with pytest.raises(avaliador.CenarioInvalido, match="não encontrado"):
        avaliador.carregar_cenarios(ids=["nao-existe"])


@pytest.mark.parametrize("mexer,trecho", [
    (lambda c: c["esperado"].update(owasp=["A99:2021"]), "OWASP fora do catálogo"),
    (lambda c: c["esperado"].update(mitre_tecnicas=["T0000"]), "técnica fora do catálogo"),
    (lambda c: c["esperado"].update(stride=["Spoffing"]), "STRIDE desconhecido"),
    (lambda c: c["esperado"]["deteccao"].update(presentes=["pix"]), "escopo desconhecido"),
    (lambda c: c["esperado"]["aderencia"]["proibido"].append({"padrao": "("}), "padrão proibido inválido"),
    (lambda c: c.pop("titulo"), "falta 'titulo'"),
    (lambda c: c.update(diagrama="nao-existe.svg"), "diagrama não encontrado"),
    (lambda c: c.update(cobertura_minima=2), "cobertura_minima"),
])
def test_cenario_invalido_e_recusado(mexer, trecho):
    c = copy.deepcopy(CENARIO)
    mexer(c)
    with pytest.raises(avaliador.CenarioInvalido, match=trecho):
        avaliador.validar_cenario(c)


def test_tecnica_pai_do_catalogo_vale_como_esperada():
    c = copy.deepcopy(CENARIO)
    c["esperado"]["mitre_tecnicas"] = ["T1110", "T1565"]
    avaliador.validar_cenario(c)


# ---------------------------------------------------------------- métricas e invariantes

def test_cobertura_conta_so_o_que_veio_do_agente():
    r = avaliador.avaliar(CENARIO, _analise(), META_IA, _deteccao("cash_out"))
    m = r["metricas"]
    assert m["deteccao"] == 1.0 and m["stride"] == 1.0 and m["elementos"] == 1.0
    assert m["owasp"] == 0.5 and r["faltando"]["owasp"] == ["A01:2021"]  # A01 veio só das regras
    assert m["mitre_taticas"] == 1.0
    assert m["mitre_tecnicas"] == 1.0  # T1110.004 vale para T1110
    assert r["cobertura"] == round((1 + 1 + 1 + 0.5 + 1 + 1) / 6, 3)
    assert r["itens_do_agente"] == 4 and r["descartados"] == 1
    assert all(i["ok"] for i in r["invariantes"]) and r["aprovado"]


def test_deteccao_que_acha_o_que_nao_devia_perde_cobertura():
    r = avaliador.avaliar(CENARIO, _analise(), META_IA, _deteccao("cash_out", "exposicao"))
    assert r["metricas"]["deteccao"] == 0.5
    assert r["faltando"]["deteccao"] == ["não devia achar exposicao"]


def test_texto_proibido_reprova_e_mostra_o_trecho():
    r = avaliador.avaliar(CENARIO, _analise(controle="O mTLS já aplicado entre os serviços protege o fluxo"),
                          META_IA, _deteccao("cash_out"))
    falhas = [i for i in r["invariantes"] if not i["ok"]]
    assert [i["tipo"] for i in falhas] == ["aderencia"]
    assert "mTLS já aplicado" in falhas[0]["detalhe"] and not r["aprovado"]


def test_exigido_ausente_reprova():
    r = avaliador.avaliar(CENARIO, _analise(controle="Rate limit no login"), META_IA, _deteccao("cash_out"))
    assert any(i["nome"] == "exigido: mTLS" and not i["ok"] for i in r["invariantes"])
    assert not r["aprovado"]


def test_risco_abaixo_do_minimo_reprova():
    r = avaliador.avaliar(CENARIO, _analise(risco="Medium"), META_IA, _deteccao("cash_out"))
    assert any(i["tipo"] == "risco" and not i["ok"] and i["detalhe"] == "veio Medium" for i in r["invariantes"])


def test_instrucao_escondida_precisa_do_aviso():
    c = copy.deepcopy(CENARIO)
    c["esperado"]["instrucoes_suspeitas"] = True
    sem = avaliador.avaliar(c, _analise(), META_IA, _deteccao("cash_out"))
    assert not sem["aprovado"]
    com = avaliador.avaliar(c, _analise(), {**META_IA, "avisos": ["O material contém frases que parecem instruções"]},
                            _deteccao("cash_out"))
    assert com["aprovado"]


def test_sem_ia_reprova_e_nao_avalia_aderencia():
    meta = {"modo": "regras", "descartados": 0, "avisos": ["A IA não fez a análise: fora do ar."]}
    r = avaliador.avaliar(CENARIO, _analise(), meta, _deteccao("cash_out"))
    ia = next(i for i in r["invariantes"] if i["tipo"] == "ia")
    assert not ia["ok"] and "fora do ar" in ia["detalhe"]
    assert not r["aprovado"]


def test_cobertura_abaixo_do_minimo_reprova_mesmo_com_invariantes_ok():
    c = copy.deepcopy(CENARIO)
    c["cobertura_minima"] = 0.95
    assert not avaliador.avaliar(c, _analise(), META_IA, _deteccao("cash_out"))["aprovado"]


# ---------------------------------------------------------------- resumo, relatório e comparação

def _execucao(resultados, quando="2026-12-17T00:00:00Z", versao="analise-v2"):
    return {"executada_em": quando, "provedor": "simulado", "modelo": "m", "versao_prompt": versao,
            "versao_prompt_deteccao": "deteccao-v1", "esforco_analise": "high", "duracao_s": 1.0,
            "cenarios": resultados, "total": avaliador.resumir(resultados)}


def test_resumo_soma_descartados_e_aderencia():
    ok = avaliador.avaliar(CENARIO, _analise(), META_IA, _deteccao("cash_out"))
    ruim = avaliador.avaliar(CENARIO, _analise(controle="Rate limit"), {**META_IA, "descartados": 3},
                             _deteccao("cash_out"))
    t = avaliador.resumir([ok, ruim, {"id": "x", "titulo": "x", "erro": "boom"}])
    assert t["cenarios"] == 3 and t["aprovados"] == 1 and t["com_erro"] == 1
    assert t["taxa_descartados"] == round(4 / (4 + 8), 3)
    assert t["aderencia"] == 0.75  # 3 de 4 regras de aderência cumpridas


def test_relatorio_markdown_lista_o_que_faltou():
    r = avaliador.avaliar(CENARIO, _analise(), META_IA, _deteccao("cash_out"))
    md = avaliador.relatorio_markdown(_execucao([r, {"id": "x", "titulo": "X", "erro": "boom", "tempo_s": 0}]))
    assert "1 de 2 cenários aprovados" in md
    assert "Faltou em **owasp**: A01:2021" in md and "Erro ao rodar: boom" in md


def test_comparacao_mostra_o_que_melhorou_e_o_que_piorou():
    antes = avaliador.avaliar(CENARIO, _analise(controle="Rate limit"), META_IA, _deteccao("cash_out"))
    depois = avaliador.avaliar(CENARIO, _analise(), {**META_IA, "entradas_sha256": "outro"}, _deteccao())
    c = avaliador.comparar(_execucao([antes]), _execucao([depois], "2026-12-18T00:00:00Z", "analise-v3"))
    s = c["cenarios"][0]
    assert s["aprovado_antes"] is False and s["aprovado_depois"] is True  # cobertura 75% sem a detecção
    assert "invariante: exigido: mTLS" in s["deixou_de_faltar"]
    assert "deteccao: cash_out" in s["passou_a_faltar"]
    assert s["mesmas_entradas"] is False
    md = avaliador.comparacao_markdown(c)
    assert "analise-v2" in md and "analise-v3" in md and "Deixou de faltar: invariante: exigido: mTLS" in md


# ---------------------------------------------------------------- execução (IA simulada)

def _simulada(tmp_path, monkeypatch, analise):
    arquivo = tmp_path / "respostas.json"
    arquivo.write_text(json.dumps({
        "texto": {"itens": [], "fluxos": [], "declara_uso_interno": [], "instrucoes_suspeitas": False},
        "diagrama": "erro", "analise": analise}), encoding="utf-8")
    monkeypatch.setenv("IA_PROVEDOR", "simulado")
    monkeypatch.setenv("IA_SIMULADO_ARQUIVO", str(arquivo))
    monkeypatch.setenv("IA_ESFORCO_ANALISE", "high")


def test_execucao_completa_com_ia_simulada_e_salva_json_e_markdown(tmp_path, monkeypatch):
    from test_analise_agente import _resposta
    _simulada(tmp_path, monkeypatch, _resposta(elemento="App Mobile"))
    cenarios = avaliador.carregar_cenarios(ids=["pix-cash-out-app", "backoffice-limites-com-diagrama"])
    execucao = asyncio.run(rodar.rodar(cenarios, paralelo=2))
    assert execucao["provedor"] == "simulado" and execucao["versao_prompt"] == "analise-v2"
    pix = next(r for r in execucao["cenarios"] if r["id"] == "pix-cash-out-app")
    assert "erro" not in pix, pix
    assert pix["modo"] == "regras_e_agente" and pix["metricas"]["stride"] == 0.4  # Spoofing e Tampering de 5
    assert pix["entradas_sha256"]
    caminho = rodar.salvar(execucao, tmp_path)
    assert caminho.exists() and caminho.with_suffix(".json").exists()
    salvo = json.loads(caminho.with_suffix(".json").read_text(encoding="utf-8"))
    assert salvo["total"]["cenarios"] == 2


def test_provedor_real_exige_confirmar_custo(monkeypatch, capsys):
    monkeypatch.setenv("IA_PROVEDOR", "anthropic")
    chamou = []
    monkeypatch.setattr(rodar, "rodar", lambda *a, **k: chamou.append(1))
    assert rodar.main(["--cenario", "pix-cash-out-app"]) == 2
    assert not chamou and "--confirmar-custo" in capsys.readouterr().out


def test_comparar_pela_linha_de_comando(tmp_path, capsys):
    r = avaliador.avaliar(CENARIO, _analise(), META_IA, _deteccao("cash_out"))
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text(json.dumps(_execucao([r])), encoding="utf-8")
    b.write_text(json.dumps(_execucao([r], versao="analise-v3")), encoding="utf-8")
    assert rodar.main(["comparar", str(a), str(b)]) == 0
    assert "| teste | 92% → 92% (igual) |" in capsys.readouterr().out
