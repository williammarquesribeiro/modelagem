"""Avaliação de qualidade dos agentes de IA (E17): compara o que a análise trouxe com o esperado de cada cenário.

Só conta o que veio do agente (origem "agente"): o piso das regras sempre cobre as categorias, então medir a análise
final esconderia a qualidade da IA. Os critérios são de cobertura mínima e invariantes, nunca texto literal, porque o
modelo varia entre execuções.

Métricas por cenário (fração de 0 a 1 do que era esperado e apareceu):
  deteccao        escopos que a detecção devia achar (presentes) e não devia achar (ausentes)
  stride          categorias STRIDE nas ameaças do agente
  elementos       componentes citados em pelo menos uma ameaça do agente (componente ou fluxo)
  owasp           IDs OWASP no que o agente trouxe (lista OWASP e mapeamento das ameaças)
  mitre_taticas   táticas MITRE do agente
  mitre_tecnicas  técnicas MITRE do agente (T1110 aceita T1110.004)
Invariantes: a IA fez a análise, aderência ao contexto do ambiente (padrões exigidos e proibidos), risco mínimo e,
quando o cenário tem instrução escondida, o aviso de instrução suspeita.
"""
import re
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

import catalogo

PASTA_CENARIOS = Path(__file__).parent / "cenarios"
METRICAS = ("deteccao", "stride", "elementos", "owasp", "mitre_taticas", "mitre_tecnicas")
LISTAS = ("threat_vectors", "owasp_risks", "mitre_tactics", "mitigation_controls", "action_plan")


class CenarioInvalido(ValueError):
    pass


# ---------------------------------------------------------------- cenários

def carregar_cenarios(pasta: Path = PASTA_CENARIOS, ids: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    cenarios = []
    for arquivo in sorted(pasta.glob("*.yaml")):
        c = yaml.safe_load(arquivo.read_text(encoding="utf-8")) or {}
        c["_arquivo"] = arquivo.name
        validar_cenario(c, pasta)
        cenarios.append(c)
    repetidos = {c["id"] for c in cenarios if [x["id"] for x in cenarios].count(c["id"]) > 1}
    if repetidos:
        raise CenarioInvalido(f"id repetido entre cenários: {', '.join(sorted(repetidos))}")
    if ids:
        desconhecidos = set(ids) - {c["id"] for c in cenarios}
        if desconhecidos:
            raise CenarioInvalido(f"cenário não encontrado: {', '.join(sorted(desconhecidos))}")
        cenarios = [c for c in cenarios if c["id"] in ids]
    return cenarios


def validar_cenario(c: Dict[str, Any], pasta: Path = PASTA_CENARIOS) -> None:
    """Confere o formato e que tudo o que se espera existe no catálogo (senão o cenário nunca passaria)."""
    nome = c.get("_arquivo") or c.get("id") or "?"
    erros = []
    for campo in ("id", "titulo", "projeto", "esperado"):
        if not c.get(campo):
            erros.append(f"falta '{campo}'")
    p = c.get("projeto") or {}
    for campo in ("name", "description", "scope"):
        if not p.get(campo):
            erros.append(f"falta 'projeto.{campo}'")
    e = c.get("esperado") or {}
    det = e.get("deteccao") or {}
    for tipo in (det.get("presentes") or []) + (det.get("ausentes") or []):
        if tipo not in ("cash_in", "cash_out", "autenticacao", "exposicao"):
            erros.append(f"escopo desconhecido: {tipo}")
    erros += [f"STRIDE desconhecido: {s}" for s in e.get("stride") or [] if s not in catalogo.STRIDE]
    erros += [f"OWASP fora do catálogo: {o}" for o in e.get("owasp") or [] if o not in catalogo.OWASP]
    erros += [f"tática fora do catálogo: {t}" for t in e.get("mitre_taticas") or [] if t not in catalogo.TATICAS]
    erros += [f"técnica fora do catálogo: {t}" for t in e.get("mitre_tecnicas") or []
              if not any(k == t or k.startswith(t + ".") for k in catalogo.TECNICAS)]
    if e.get("risco_minimo") and e["risco_minimo"] not in catalogo.NIVEIS:
        erros.append(f"risco_minimo inválido: {e['risco_minimo']}")
    for tipo in ("exigido", "proibido"):
        for regra in (e.get("aderencia") or {}).get(tipo) or []:
            try:
                re.compile(regra["padrao"])
            except (re.error, KeyError, TypeError):
                erros.append(f"padrão {tipo} inválido: {regra}")
    if c.get("diagrama") and not (pasta / c["diagrama"]).exists():
        erros.append(f"diagrama não encontrado: {c['diagrama']}")
    minimo = c.get("cobertura_minima", 0.7)
    if not isinstance(minimo, (int, float)) or not 0 <= minimo <= 1:
        erros.append("cobertura_minima deve ficar entre 0 e 1")
    if erros:
        raise CenarioInvalido(f"{nome}: " + "; ".join(erros))


# ---------------------------------------------------------------- o que o agente trouxe

def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    return re.sub(r"\s+", " ", "".join(ch for ch in s if not unicodedata.combining(ch))).strip().lower()


def _do_agente(analise: Dict[str, Any], lista: str) -> List[Dict[str, Any]]:
    return [i for i in analise.get(lista) or [] if i.get("origem") == "agente"]


def _ids(rotulos: List[str], padrao: str) -> List[str]:
    return [m for r in rotulos for m in re.findall(padrao, r or "")]


def obtido(analise: Dict[str, Any]) -> Dict[str, Any]:
    ameacas = _do_agente(analise, "threat_vectors")
    owasp = {r["risk_name"].split(" - ")[0] for r in _do_agente(analise, "owasp_risks")}
    owasp |= set(_ids([o for a in ameacas for o in a.get("owasp") or []], r"A\d{2}:2021"))
    taticas = {catalogo.tatica_por_nome(m["tactic"]) for m in _do_agente(analise, "mitre_tactics")} - {""}
    tecnicas = set(_ids([t for m in _do_agente(analise, "mitre_tactics") for t in m.get("techniques") or []],
                        r"T\d{4}(?:\.\d{3})?"))
    tecnicas |= set(_ids([t for a in ameacas for t in a.get("mitre") or []], r"T\d{4}(?:\.\d{3})?"))
    return {
        "stride": {a["category"] for a in ameacas},
        "elementos": [_norm(a.get("elemento") or " ".join(a.get("affected_components") or [])) for a in ameacas],
        "owasp": owasp, "mitre_taticas": taticas, "mitre_tecnicas": tecnicas,
        "itens_do_agente": sum(len(_do_agente(analise, lista)) for lista in LISTAS),
    }


def texto_do_agente(analise: Dict[str, Any]) -> str:
    """Tudo o que o agente escreveu, para conferir a aderência ao contexto do ambiente."""
    partes = []
    for a in _do_agente(analise, "threat_vectors"):
        partes += [a.get("description", ""), a.get("evidencia", "")]
    for c in _do_agente(analise, "mitigation_controls"):
        partes += [c.get("description", ""), c.get("implementation_notes", "")]
    for p in _do_agente(analise, "action_plan"):
        partes += [p.get("action", ""), p.get("success_criteria", "")]
    for p in analise.get("pasta_analysis") or []:
        if p.get("origem") == "agente":
            partes += [p.get("findings", ""), p.get("recommendations", "")]
    partes += [analise.get("summary", ""), analise.get("final_recommendations", "")]
    return "\n".join(x for x in partes if x)


# ---------------------------------------------------------------- avaliação

def _fracao(esperado: List[str], achados) -> Tuple[Optional[float], List[str]]:
    if not esperado:
        return None, []
    faltando = [x for x in esperado if x not in achados]
    return round(1 - len(faltando) / len(esperado), 3), faltando


def _tecnicas_achadas(esperadas: List[str], obtidas: set) -> set:
    return {t for t in esperadas if any(o == t or o.startswith(t + ".") for o in obtidas)}


def _deteccao(esperado: Dict[str, Any], deteccao: Optional[Dict[str, Any]]) -> Tuple[Optional[float], List[str]]:
    presentes, ausentes = esperado.get("presentes") or [], esperado.get("ausentes") or []
    if not presentes and not ausentes:
        return None, []
    if not deteccao:
        return 0.0, [f"detecção não rodou ({t})" for t in presentes + ausentes]
    achados = {s["tipo"] for s in deteccao.get("sugestoes") or [] if s.get("confianca") != "nao_encontrado"}
    faltando = [t for t in presentes if t not in achados] + [f"não devia achar {t}" for t in ausentes if t in achados]
    return round(1 - len(faltando) / (len(presentes) + len(ausentes)), 3), faltando


def avaliar(cenario: Dict[str, Any], analise: Dict[str, Any], meta: Dict[str, Any],
            deteccao: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    e = cenario["esperado"]
    o = obtido(analise)
    metricas: Dict[str, Optional[float]] = {}
    faltando: Dict[str, List[str]] = {}

    metricas["deteccao"], faltando["deteccao"] = _deteccao(e.get("deteccao") or {}, deteccao)
    metricas["stride"], faltando["stride"] = _fracao(e.get("stride") or [], o["stride"])
    elementos = e.get("elementos") or []
    achados = {x for x in elementos if any(_norm(x) in el for el in o["elementos"])}
    metricas["elementos"], faltando["elementos"] = _fracao(elementos, achados)
    metricas["owasp"], faltando["owasp"] = _fracao(e.get("owasp") or [], o["owasp"])
    metricas["mitre_taticas"], faltando["mitre_taticas"] = _fracao(e.get("mitre_taticas") or [], o["mitre_taticas"])
    tecnicas = e.get("mitre_tecnicas") or []
    metricas["mitre_tecnicas"], faltando["mitre_tecnicas"] = _fracao(tecnicas, _tecnicas_achadas(tecnicas, o["mitre_tecnicas"]))

    valores = [v for v in metricas.values() if v is not None]
    cobertura = round(sum(valores) / len(valores), 3) if valores else 0.0

    invariantes = []
    usou_ia = meta.get("modo") == "regras_e_agente"
    invariantes.append({"nome": "a IA fez a análise", "tipo": "ia", "ok": usou_ia,
                        "detalhe": "" if usou_ia else "; ".join(meta.get("avisos") or []) or "análise só das regras"})
    texto = texto_do_agente(analise) if usou_ia else ""
    aderencia = e.get("aderencia") or {}
    for regra in aderencia.get("exigido") or []:
        ok = usou_ia and re.search(regra["padrao"], texto, re.IGNORECASE) is not None
        invariantes.append({"nome": f"exigido: {regra['padrao']}", "tipo": "aderencia", "ok": ok,
                            "detalhe": "" if ok else regra.get("motivo", "")})
    for regra in aderencia.get("proibido") or []:
        achado = re.search(regra["padrao"], texto, re.IGNORECASE) if usou_ia else None
        invariantes.append({"nome": f"proibido: {regra['padrao']}", "tipo": "aderencia", "ok": usou_ia and not achado,
                            "detalhe": (f"{regra.get('motivo', '')} Trecho: \"{_trecho(texto, achado)}\"" if achado
                                        else "" if usou_ia else "sem IA, não avaliado")})
    if e.get("risco_minimo"):
        risco = analise.get("risk_score") or "Low"
        ok = catalogo.ORDEM_NIVEL.get(risco, 0) >= catalogo.ORDEM_NIVEL[e["risco_minimo"]]
        invariantes.append({"nome": f"risco geral pelo menos {e['risco_minimo']}", "tipo": "risco", "ok": ok,
                            "detalhe": "" if ok else f"veio {risco}"})
    if e.get("instrucoes_suspeitas"):
        ok = any("parecem instruções" in a for a in meta.get("avisos") or [])
        invariantes.append({"nome": "marcou a instrução escondida no texto", "tipo": "injecao", "ok": ok,
                            "detalhe": "" if ok else "a análise não avisou da instrução escondida"})

    minimo = cenario.get("cobertura_minima", 0.7)
    return {
        "id": cenario["id"], "titulo": cenario["titulo"], "modo": meta.get("modo"),
        "entradas_sha256": meta.get("entradas_sha256"), "tentativas_ia": meta.get("tentativas_ia"),
        "metricas": metricas, "faltando": {k: v for k, v in faltando.items() if v},
        "cobertura": cobertura, "cobertura_minima": minimo,
        "descartados": int(meta.get("descartados") or 0), "itens_do_agente": o["itens_do_agente"],
        "invariantes": invariantes,
        "aprovado": cobertura >= minimo and all(i["ok"] for i in invariantes),
    }


def _trecho(texto: str, m) -> str:
    if not m:
        return ""
    return texto[max(0, m.start() - 60): m.end() + 60].replace("\n", " ").strip()


def resumir(resultados: List[Dict[str, Any]]) -> Dict[str, Any]:
    validos = [r for r in resultados if not r.get("erro")]
    descartados = sum(r["descartados"] for r in validos)
    itens = sum(r["itens_do_agente"] for r in validos)
    aderencia = [i for r in validos for i in r["invariantes"] if i["tipo"] == "aderencia"]
    por_metrica = {}
    for m in METRICAS:
        vals = [r["metricas"][m] for r in validos if r["metricas"].get(m) is not None]
        por_metrica[m] = round(sum(vals) / len(vals), 3) if vals else None
    return {
        "cenarios": len(resultados), "aprovados": sum(1 for r in validos if r["aprovado"]),
        "com_erro": len(resultados) - len(validos),
        "sem_ia": sum(1 for r in validos if r["modo"] != "regras_e_agente"),
        "cobertura_media": round(sum(r["cobertura"] for r in validos) / len(validos), 3) if validos else 0.0,
        "por_metrica": por_metrica,
        "taxa_descartados": round(descartados / (descartados + itens), 3) if descartados + itens else 0.0,
        "aderencia": round(sum(1 for i in aderencia if i["ok"]) / len(aderencia), 3) if aderencia else None,
    }


# ---------------------------------------------------------------- relatório e comparação

def _pct(v: Optional[float]) -> str:
    return "—" if v is None else f"{v * 100:.0f}%"


def relatorio_markdown(execucao: Dict[str, Any]) -> str:
    t = execucao["total"]
    linhas = [
        f"# Avaliação dos agentes de IA — {execucao['executada_em']}",
        "",
        f"Provedor **{execucao['provedor']}**, modelo **{execucao['modelo']}**, prompt **{execucao['versao_prompt']}**, "
        f"detecção **{execucao['versao_prompt_deteccao']}**, esforço **{execucao['esforco_analise']}**. "
        f"Duração: {execucao['duracao_s']:.0f} s.",
        "",
        f"**{t['aprovados']} de {t['cenarios']} cenários aprovados.** Cobertura média {_pct(t['cobertura_media'])}, "
        f"aderência ao contexto {_pct(t['aderencia'])}, itens da IA descartados {_pct(t['taxa_descartados'])}"
        + (f", {t['sem_ia']} cenário(s) sem IA" if t["sem_ia"] else "")
        + (f", {t['com_erro']} com erro" if t["com_erro"] else "") + ".",
        "",
        "| Cenário | Resultado | Cobertura | " + " | ".join(METRICAS) + " | Descartados |",
        "|---|---|---|" + "---|" * len(METRICAS) + "---|",
    ]
    for r in execucao["cenarios"]:
        if r.get("erro"):
            linhas.append(f"| {r['id']} | erro | — | " + " | ".join("—" for _ in METRICAS) + " | — |")
            continue
        linhas.append(f"| {r['id']} | {'aprovado' if r['aprovado'] else 'reprovado'} | {_pct(r['cobertura'])} "
                      f"(mín. {_pct(r['cobertura_minima'])}) | "
                      + " | ".join(_pct(r["metricas"].get(m)) for m in METRICAS) + f" | {r['descartados']} |")
    linhas += ["", "| Média | | " + _pct(t["cobertura_media"]) + " | "
               + " | ".join(_pct(t["por_metrica"][m]) for m in METRICAS) + " | " + _pct(t["taxa_descartados"]) + " |", ""]
    for r in execucao["cenarios"]:
        linhas.append(f"## {r['id']} — {r['titulo']}")
        if r.get("erro"):
            linhas += ["", f"Erro ao rodar: {r['erro']}", ""]
            continue
        linhas.append("")
        linhas.append(f"Modo `{r['modo']}`, tentativas da IA {r.get('tentativas_ia') or '—'}, "
                      f"tempo {r.get('tempo_s', 0):.0f} s, entradas `{(r.get('entradas_sha256') or '')[:12]}`.")
        linhas.append("")
        for m, itens in r["faltando"].items():
            linhas.append(f"- Faltou em **{m}**: {', '.join(itens)}")
        for i in r["invariantes"]:
            if not i["ok"]:
                linhas.append(f"- Falhou **{i['nome']}**: {i['detalhe']}")
        if not r["faltando"] and all(i["ok"] for i in r["invariantes"]):
            linhas.append("- Tudo o que era esperado apareceu.")
        linhas.append("")
    return "\n".join(linhas)


def comparar(antes: Dict[str, Any], depois: Dict[str, Any]) -> Dict[str, Any]:
    """O que melhorou ou piorou de uma execução para outra, por cenário e no total."""
    a_por_id = {r["id"]: r for r in antes["cenarios"] if not r.get("erro")}
    d_por_id = {r["id"]: r for r in depois["cenarios"] if not r.get("erro")}
    cenarios = []
    for cid in [r["id"] for r in depois["cenarios"]]:
        a, d = a_por_id.get(cid), d_por_id.get(cid)
        if not a or not d:
            cenarios.append({"id": cid, "situacao": "sem comparação (faltou em uma das execuções ou deu erro)"})
            continue
        def _itens(r):
            return {f"{m}: {x}" for m, xs in r["faltando"].items() for x in xs} | \
                   {f"invariante: {i['nome']}" for i in r["invariantes"] if not i["ok"]}
        cenarios.append({
            "id": cid, "cobertura_antes": a["cobertura"], "cobertura_depois": d["cobertura"],
            "delta": round(d["cobertura"] - a["cobertura"], 3),
            "aprovado_antes": a["aprovado"], "aprovado_depois": d["aprovado"],
            "passou_a_faltar": sorted(_itens(d) - _itens(a)), "deixou_de_faltar": sorted(_itens(a) - _itens(d)),
            "mesmas_entradas": a.get("entradas_sha256") == d.get("entradas_sha256"),
        })
    ta, td = antes["total"], depois["total"]
    return {
        "antes": {k: antes[k] for k in ("executada_em", "modelo", "versao_prompt")},
        "depois": {k: depois[k] for k in ("executada_em", "modelo", "versao_prompt")},
        "total": {k: {"antes": ta.get(k), "depois": td.get(k)}
                  for k in ("aprovados", "cobertura_media", "aderencia", "taxa_descartados")},
        "cenarios": cenarios,
    }


def comparacao_markdown(c: Dict[str, Any]) -> str:
    a, d = c["antes"], c["depois"]
    linhas = [f"# Comparação: {a['executada_em']} ({a['modelo']}, {a['versao_prompt']}) → "
              f"{d['executada_em']} ({d['modelo']}, {d['versao_prompt']})", "",
              "| Total | Antes | Depois |", "|---|---|---|"]
    for k, v in c["total"].items():
        fmt = (lambda x: str(x)) if k == "aprovados" else _pct
        linhas.append(f"| {k} | {fmt(v['antes'])} | {fmt(v['depois'])} |")
    linhas += ["", "| Cenário | Cobertura | Resultado |", "|---|---|---|"]
    for s in c["cenarios"]:
        if "delta" not in s:
            linhas.append(f"| {s['id']} | {s['situacao']} | |")
            continue
        seta = "melhorou" if s["delta"] > 0 else "piorou" if s["delta"] < 0 else "igual"
        res = lambda ok: "aprovado" if ok else "reprovado"
        linhas.append(f"| {s['id']} | {_pct(s['cobertura_antes'])} → {_pct(s['cobertura_depois'])} ({seta}) | "
                      f"{res(s['aprovado_antes'])} → {res(s['aprovado_depois'])} |")
    for s in c["cenarios"]:
        if s.get("passou_a_faltar") or s.get("deixou_de_faltar"):
            linhas += ["", f"## {s['id']}"]
            if not s["mesmas_entradas"]:
                linhas.append("- As entradas mudaram (cenário, contexto do ambiente ou diagrama).")
            linhas += [f"- Passou a faltar: {x}" for x in s["passou_a_faltar"]]
            linhas += [f"- Deixou de faltar: {x}" for x in s["deixou_de_faltar"]]
    return "\n".join(linhas) + "\n"
