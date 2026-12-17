"""Acesso ao modelo de IA (Claude) usado na detecção do escopo.

O provedor é escolhido no backend/.env (IA_PROVEDOR), para o código não depender de qual nuvem o banco contrata:

    desligado  (padrão) nada sai da máquina; a detecção usa só as regras locais
    bedrock    Claude no Amazon Bedrock      AWS_REGION e credenciais AWS do ambiente
    vertex     Claude no Google Vertex AI    VERTEX_PROJECT_ID, VERTEX_REGION (padrão global) e credenciais do gcloud
    foundry    Claude no Microsoft Foundry   FOUNDRY_RESOURCE e ANTHROPIC_FOUNDRY_API_KEY
    anthropic  API direta da Anthropic       ANTHROPIC_API_KEY
    simulado   respostas lidas de IA_SIMULADO_ARQUIVO (só para os testes automatizados)

Qualquer falha (sem credencial, tempo esgotado, recusa, resposta fora do formato) vira IAIndisponivel:
quem chama segue sem IA, nunca quebra a criação do projeto.

Falha passageira (429, 5xx/529, tempo esgotado, rede) é repetida com espera exponencial e variação aleatória
(E16): IA_TENTATIVAS (padrão 3, contando a primeira), IA_ESPERA_BASE_SEGUNDOS (2) e IA_ESPERA_MAX_SEGUNDOS (30).
As repetições automáticas do SDK ficam desligadas para a conta de tentativas ser só esta.
"""
import asyncio
import json
import logging
import os
import random
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

logger = logging.getLogger("ia")

PROVEDORES = {"desligado", "bedrock", "vertex", "foundry", "anthropic", "simulado"}
MODELO_PADRAO = {
    "bedrock": "anthropic.claude-opus-5-5",
    "vertex": "claude-opus-5-5",
    "foundry": "claude-opus-5-5",
    "anthropic": "claude-opus-5-5",
    "simulado": "simulado",
}


class IAIndisponivel(Exception):
    """A IA não respondeu de forma utilizável. A mensagem vai para os avisos da tela, sem detalhe interno."""


# O que configurar, por provedor, quando a credencial falta ou é recusada (vai para a tela e o log; nunca o valor).
CREDENCIAL = {
    "anthropic": "ANTHROPIC_API_KEY no backend/.env",
    "bedrock": "AWS_REGION e as credenciais AWS do ambiente (perfil, variáveis ou papel da máquina)",
    "vertex": "VERTEX_PROJECT_ID no backend/.env e o login do gcloud (gcloud auth application-default login)",
    "foundry": "FOUNDRY_RESOURCE e ANTHROPIC_FOUNDRY_API_KEY no backend/.env",
}


def _falta_credencial(e: Exception) -> bool:
    """O SDK avisa a falta de credencial com TypeError ("Could not resolve authentication method")."""
    return isinstance(e, TypeError) and "authentication" in str(e).lower()


def provedor() -> str:
    p = os.environ.get("IA_PROVEDOR", "desligado").strip().lower()
    return p if p in PROVEDORES else "desligado"


def modelo() -> str:
    p = provedor()
    return os.environ.get("IA_MODELO", "").strip() or MODELO_PADRAO.get(p, "")


def ligada() -> bool:
    return provedor() != "desligado"


_cliente = None


def _criar_cliente():
    import anthropic

    p = provedor()
    comum = {"timeout": float(os.environ.get("IA_TIMEOUT_SEGUNDOS", "120")), "max_retries": 0}
    if p == "bedrock":
        return anthropic.AsyncAnthropicBedrockMantle(aws_region=os.environ.get("AWS_REGION"), **comum)
    if p == "vertex":
        return anthropic.AsyncAnthropicVertex(project_id=os.environ.get("VERTEX_PROJECT_ID"),
                                              region=os.environ.get("VERTEX_REGION", "global"), **comum)
    if p == "foundry":
        return anthropic.AsyncAnthropicFoundry(resource=os.environ.get("FOUNDRY_RESOURCE"),
                                               api_key=os.environ.get("ANTHROPIC_FOUNDRY_API_KEY"), **comum)
    return anthropic.AsyncAnthropic(**comum)


def _cliente_ia():
    global _cliente
    if _cliente is None:
        _cliente = _criar_cliente()
    return _cliente


def _simulado(tarefa: str) -> Dict[str, Any]:
    """Resposta fixa para os testes: o arquivo é relido a cada chamada, então o teste pode trocá-la entre requisições."""
    caminho = os.environ.get("IA_SIMULADO_ARQUIVO", "")
    if not caminho or not Path(caminho).exists():
        raise IAIndisponivel("IA simulada sem arquivo de respostas")
    respostas = json.loads(Path(caminho).read_text(encoding="utf-8"))
    resposta = respostas.get(tarefa)
    if resposta is None or resposta == "erro":
        raise IAIndisponivel("IA simulada fora do ar")
    return resposta


def _numero(nome: str, padrao: float, minimo: float) -> float:
    try:
        return max(minimo, float(os.environ.get(nome, "").strip() or padrao))
    except ValueError:
        return padrao


def tentativas() -> int:
    return int(_numero("IA_TENTATIVAS", 3, 1))


def _transitorio(e: Exception) -> bool:
    """Vale tentar de novo: limite de uso (429), sobrecarga ou erro do servidor (5xx, 529), tempo esgotado, rede."""
    import anthropic

    if isinstance(e, anthropic.APIConnectionError):  # inclui APITimeoutError
        return True
    if isinstance(e, anthropic.APIStatusError):
        return e.status_code == 429 or e.status_code >= 500
    return False


def espera(tentativa: int, erro: Optional[Exception] = None) -> float:
    """Segundos antes da próxima tentativa: base * 2^(n-1), limitado ao máximo, com metade aleatória (jitter).
    Se o provedor mandou Retry-After, espera pelo menos isso (sem passar do máximo)."""
    base = _numero("IA_ESPERA_BASE_SEGUNDOS", 2, 0)
    teto = _numero("IA_ESPERA_MAX_SEGUNDOS", 30, 0)
    limite = min(teto, base * (2 ** (tentativa - 1)))
    segundos = limite / 2 + random.uniform(0, limite / 2)
    resposta = getattr(erro, "response", None)
    try:
        pedido = float(resposta.headers.get("retry-after")) if resposta is not None else 0.0
    except (TypeError, ValueError):
        pedido = 0.0
    return min(teto, max(segundos, pedido))


async def _criar_com_retry(p: str, tarefa: str, **kwargs):
    total = tentativas()
    for n in range(1, total + 1):
        try:
            return await _cliente_ia().messages.create(**kwargs), n
        except Exception as e:
            if n >= total or not _transitorio(e):
                raise
            segundos = espera(n, e)
            logger.warning("IA (%s) na tarefa %s: falha passageira na tentativa %d de %d (%s); nova tentativa em "
                           "%.1f s", p, tarefa, n, total, _descrever(e), segundos)
            await asyncio.sleep(segundos)


def _descrever(e: Exception) -> str:
    status = getattr(e, "status_code", None)
    return f"{type(e).__name__}, HTTP {status}" if status else type(e).__name__


def _atraso_simulado() -> float:
    """Os testes da análise em segundo plano (E16) pedem uma resposta demorada com "atraso_segundos" no arquivo."""
    caminho = os.environ.get("IA_SIMULADO_ARQUIVO", "")
    try:
        return float(json.loads(Path(caminho).read_text(encoding="utf-8")).get("atraso_segundos") or 0)
    except (OSError, ValueError, TypeError, AttributeError):
        return 0.0


def esforco_analise() -> str:
    """A análise de ameaças (E05) pede mais raciocínio que a detecção do escopo: padrão "high"."""
    return os.environ.get("IA_ESFORCO_ANALISE", "high").strip() or "high"


async def extrair_json(tarefa: str, sistema: str, conteudo: List[Dict[str, Any]], esquema: Dict[str, Any],
                       max_tokens: int = 16000, esforco: Optional[str] = None) -> Tuple[Dict[str, Any], Dict[str, str]]:
    """Uma chamada ao modelo com saída em JSON no formato `esquema`. Devolve (dados, {provedor, modelo})."""
    p = provedor()
    meta = {"provedor": p, "modelo": modelo()}
    if p == "desligado":
        raise IAIndisponivel("IA desligada nesta instalação")
    if p == "simulado":
        logger.info("IA simulada: tarefa %s", tarefa)
        atraso = _atraso_simulado()
        if atraso:
            await asyncio.sleep(atraso)
        return _simulado(tarefa), meta

    import anthropic

    esforco = esforco or os.environ.get("IA_ESFORCO", "medium")
    logger.info("IA (%s, modelo %s, esforço %s): tarefa %s enviada", p, meta["modelo"], esforco, tarefa)
    inicio = time.monotonic()
    try:
        resposta, usadas = await _criar_com_retry(
            p, tarefa,
            model=meta["modelo"],
            max_tokens=max_tokens,
            system=sistema,
            messages=[{"role": "user", "content": conteudo}],
            output_config={
                "effort": esforco,
                "format": {"type": "json_schema", "schema": esquema},
            },
        )
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
        motivo = f"a credencial da IA foi recusada: confira {CREDENCIAL.get(p, 'a credencial do provedor')}"
        logger.warning("IA (%s) na tarefa %s: %s (HTTP %s)", p, tarefa, motivo, e.status_code)
        raise IAIndisponivel(motivo) from e
    except anthropic.APIStatusError as e:
        if _transitorio(e):
            motivo = f"o serviço de IA continuou falhando depois de {tentativas()} tentativa(s)"
        elif "credit balance" in str(e).lower():
            motivo = "a conta da IA está sem créditos: adicione créditos no Console do provedor"
        else:
            motivo = "o serviço de IA recusou ou falhou ao processar o pedido"
        logger.warning("IA (%s) na tarefa %s: %s (HTTP %s)", p, tarefa, motivo, e.status_code)
        raise IAIndisponivel(motivo) from e
    except anthropic.APIConnectionError as e:
        logger.warning("IA (%s) inacessível na tarefa %s depois de %d tentativa(s): %s", p, tarefa, tentativas(),
                       type(e).__name__)
        raise IAIndisponivel("o serviço de IA não respondeu") from e
    except Exception as e:  # credencial ausente, configuração incompleta, extra do SDK não instalado
        if _falta_credencial(e):
            motivo = f"falta a credencial da IA: preencha {CREDENCIAL.get(p, 'a credencial do provedor')}"
        else:
            motivo = "o serviço de IA não está configurado corretamente"
        logger.warning("IA (%s) na tarefa %s: %s (%s)", p, tarefa, motivo, type(e).__name__)
        raise IAIndisponivel(motivo) from e

    logger.info("IA respondeu à tarefa %s em %.1f s (fim: %s)%s", tarefa, time.monotonic() - inicio,
                resposta.stop_reason, f" na tentativa {usadas}" if usadas > 1 else "")
    meta["tentativas"] = str(usadas)
    if resposta.stop_reason == "refusal":
        raise IAIndisponivel("o modelo recusou analisar este conteúdo")
    if resposta.stop_reason == "max_tokens":
        raise IAIndisponivel("a resposta do modelo ficou incompleta")
    texto = next((b.text for b in resposta.content if b.type == "text"), "")
    try:
        dados = json.loads(texto)
    except (ValueError, TypeError) as e:
        raise IAIndisponivel("a resposta do modelo veio fora do formato esperado") from e
    if not isinstance(dados, dict):
        raise IAIndisponivel("a resposta do modelo veio fora do formato esperado")
    return dados, meta
