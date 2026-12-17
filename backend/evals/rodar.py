"""Roda a bateria de avaliação dos agentes de IA (E17) sob demanda. Fora da suíte de testes, do pre-push e do CI.

Na pasta backend:
    .venv/Scripts/python -m evals.rodar --confirmar-custo                 todos os cenários
    .venv/Scripts/python -m evals.rodar --confirmar-custo --cenario pix-cash-out-app
    .venv/Scripts/python -m evals.rodar comparar evals/resultados/A.json evals/resultados/B.json

Usa o provedor do backend/.env (IA_PROVEDOR, IA_MODELO, IA_ESFORCO_ANALISE), o mesmo caminho do sistema: detecção do
escopo, escopo confirmado como faria o usuário, regras e agente. Nada é gravado no banco. Com um provedor real, cada
cenário faz uma análise e até duas leituras da detecção (texto e diagrama), e isso tem custo: por isso
--confirmar-custo é obrigatório fora de IA_PROVEDOR=desligado ou simulado.
O resultado fica em evals/resultados/<data>-<versão do prompt>.json e .md.
"""
import argparse
import asyncio
import hashlib
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

BACKEND = Path(__file__).resolve().parent.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from evals import avaliador  # noqa: E402

PASTA_RESULTADOS = Path(__file__).parent / "resultados"
TIPOS_DIAGRAMA = {".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                  ".webp": "image/webp", ".pdf": "application/pdf"}


def _modulos():
    """O server.py só é importado aqui: ele lê MONGO_URL e DB_NAME ao carregar, mas a avaliação não usa o banco."""
    os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")
    os.environ.setdefault("DB_NAME", "avaliacao_sem_uso")
    import analise_agente
    import deteccao
    import ia
    import server
    return analise_agente, deteccao, ia, server


def _diagrama(cenario: Dict[str, Any], pasta: Path) -> Optional[Dict[str, Any]]:
    if not cenario.get("diagrama"):
        return None
    arquivo = pasta / cenario["diagrama"]
    dados = arquivo.read_bytes()
    return {"id": f"eval-{cenario['id']}", "nome": arquivo.name, "dados": dados,
            "content_type": TIPOS_DIAGRAMA[arquivo.suffix.lower()], "sha256": hashlib.sha256(dados).hexdigest()}


def _campos(p: Dict[str, Any]) -> Dict[str, str]:
    """Os mesmos campos que a tela manda para a detecção do escopo."""
    escopo = p.get("scope") or {}
    return {
        "descricao": p.get("description", ""), "contexto_escopo": escopo.get("description", ""),
        "fluxo_de_dados": p.get("data_flow_description", ""),
        "componentes": "\n".join(p.get("architecture_components") or []),
        "integracoes": "\n".join(p.get("integrations") or []),
        "tipos_de_dados": "\n".join(p.get("data_types") or []),
    }


def _escopo_confirmado(resultado: Dict[str, Any]) -> Dict[str, Any]:
    """Como um usuário que confirma tudo o que a detecção achou (a tela obriga a decidir cada item)."""
    return {
        "sugestoes": [{**s, "decisao": "confirmado" if s["confianca"] != "nao_encontrado" else "nao_avaliado"}
                      for s in resultado["sugestoes"]],
        "divergencias": [{**d, "decisao": "confirmado"} for d in resultado["divergencias"]],
        "fluxos": resultado.get("fluxos", []), "componentes_diagrama": resultado.get("componentes_diagrama", []),
    }


async def rodar_cenario(cenario: Dict[str, Any], pasta: Path = avaliador.PASTA_CENARIOS) -> Dict[str, Any]:
    analise_agente, deteccao, _, server = _modulos()
    inicio = time.monotonic()
    try:
        diagrama = _diagrama(cenario, pasta)
        det = await deteccao.detectar(_campos(cenario["projeto"]), diagrama)
        projeto = {"id": f"eval-{cenario['id']}", **cenario["projeto"],
                   "escopo_detalhado": _escopo_confirmado(det),
                   "diagram": {"id": diagrama["id"]} if diagrama else None}
        regras = (await server.threat_analyzer.analyze_project(server.Project(**projeto))).model_dump()
        analise, meta, _ = await analise_agente.analisar(projeto, regras, diagrama)
        server.ThreatAnalysisResult(**analise)  # o mesmo formato que o sistema grava
        resultado = avaliador.avaliar(cenario, analise, meta, det)
    except Exception as e:  # um cenário com erro não derruba a bateria
        logging.getLogger("evals").exception("cenário %s falhou", cenario["id"])
        resultado = {"id": cenario["id"], "titulo": cenario["titulo"], "erro": f"{type(e).__name__}: {e}"}
    resultado["tempo_s"] = round(time.monotonic() - inicio, 1)
    return resultado


async def rodar(cenarios: List[Dict[str, Any]], paralelo: int = 1,
                pasta: Path = avaliador.PASTA_CENARIOS) -> Dict[str, Any]:
    analise_agente, deteccao, ia, _ = _modulos()
    inicio = time.monotonic()
    executada_em = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    limite = asyncio.Semaphore(max(1, paralelo))

    async def um(c):
        async with limite:
            print(f"  … {c['id']}", flush=True)
            r = await rodar_cenario(c, pasta)
            situacao = r.get("erro") or ("aprovado" if r["aprovado"] else "reprovado")
            print(f"  ✓ {c['id']}: {situacao} em {r['tempo_s']:.0f} s", flush=True)
            return r

    resultados = await asyncio.gather(*(um(c) for c in cenarios))
    return {
        "executada_em": executada_em, "provedor": ia.provedor(), "modelo": ia.modelo(),
        "versao_prompt": analise_agente.VERSAO_PROMPT, "versao_prompt_deteccao": deteccao.VERSAO_PROMPT,
        "esforco_analise": ia.esforco_analise(), "duracao_s": round(time.monotonic() - inicio, 1),
        "cenarios": list(resultados), "total": avaliador.resumir(list(resultados)),
    }


def salvar(execucao: Dict[str, Any], pasta: Path = PASTA_RESULTADOS) -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    nome = execucao["executada_em"].replace(":", "").replace("-", "").replace("T", "-").rstrip("Z")
    base = pasta / f"{nome}-{execucao['versao_prompt']}"
    base.with_suffix(".json").write_text(json.dumps(execucao, ensure_ascii=False, indent=2), encoding="utf-8")
    base.with_suffix(".md").write_text(avaliador.relatorio_markdown(execucao), encoding="utf-8")
    return base.with_suffix(".md")


def main(argv: Optional[List[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["comparar"]:
        p = argparse.ArgumentParser(prog="evals.rodar comparar", description="Compara duas execuções salvas.")
        p.add_argument("antes", type=Path)
        p.add_argument("depois", type=Path)
        args = p.parse_args(argv[1:])
        antes, depois = (json.loads(a.read_text(encoding="utf-8")) for a in (args.antes, args.depois))
        print(avaliador.comparacao_markdown(avaliador.comparar(antes, depois)))
        return 0

    p = argparse.ArgumentParser(prog="evals.rodar", description="Roda a bateria de avaliação dos agentes de IA.")
    p.add_argument("--cenario", action="append", help="id de um cenário (repita para vários); padrão: todos")
    p.add_argument("--paralelo", type=int, default=1, help="cenários ao mesmo tempo (padrão 1)")
    p.add_argument("--confirmar-custo", action="store_true", help="obrigatório com provedor de IA real")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    _, _, ia, _ = _modulos()
    cenarios = avaliador.carregar_cenarios(ids=args.cenario)
    real = ia.provedor() not in ("desligado", "simulado")
    print(f"{len(cenarios)} cenário(s), provedor {ia.provedor()}, modelo {ia.modelo() or '—'}, "
          f"esforço {ia.esforco_analise()}.")
    if real:
        print(f"Chamadas à IA: {len(cenarios)} análise(s) e até {2 * len(cenarios)} leitura(s) da detecção.")
        if not args.confirmar_custo:
            print("Com provedor real a bateria tem custo. Rode de novo com --confirmar-custo.")
            return 2
    elif ia.provedor() == "desligado":
        print("Aviso: IA desligada; os cenários vão sair 'sem IA' e reprovados.")
    execucao = asyncio.run(rodar(cenarios, args.paralelo))
    caminho = salvar(execucao)
    t = execucao["total"]
    print(f"\n{t['aprovados']} de {t['cenarios']} aprovado(s); cobertura média {t['cobertura_media'] * 100:.0f}%.")
    print(f"Relatório: {caminho}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
