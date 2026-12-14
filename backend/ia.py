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
"""
import json
import logging
import os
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
    """A IA não respondeu de forma utilizável. A mensagem vai para os avisos da tela, sem detalhe interno.

    `uso` vem preenchido quando o modelo chegou a responder (recusa, resposta cortada ou fora do formato):
    esses tokens foram cobrados e precisam entrar na medição de custo."""

    def __init__(self, mensagem: str, uso: Optional[Dict[str, Any]] = None):
        super().__init__(mensagem)
        self.uso = uso


def esforco() -> str:
    return os.environ.get("IA_ESFORCO", "medium").strip() or "medium"


def _uso(resposta, inicio: float) -> Dict[str, Any]:
    """Tokens da resposta. input_tokens não inclui os tokens lidos ou gravados em cache: são cobrados à parte."""
    u = getattr(resposta, "usage", None)
    return {
        "entrada": int(getattr(u, "input_tokens", 0) or 0),
        "saida": int(getattr(u, "output_tokens", 0) or 0),
        "cache_leitura": int(getattr(u, "cache_read_input_tokens", 0) or 0),
        "cache_escrita": int(getattr(u, "cache_creation_input_tokens", 0) or 0),
        "duracao_ms": int((time.monotonic() - inicio) * 1000),
    }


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
    timeout = float(os.environ.get("IA_TIMEOUT_SEGUNDOS", "120"))
    if p == "bedrock":
        return anthropic.AsyncAnthropicBedrockMantle(aws_region=os.environ.get("AWS_REGION"), timeout=timeout)
    if p == "vertex":
        return anthropic.AsyncAnthropicVertex(project_id=os.environ.get("VERTEX_PROJECT_ID"),
                                              region=os.environ.get("VERTEX_REGION", "global"), timeout=timeout)
    if p == "foundry":
        return anthropic.AsyncAnthropicFoundry(resource=os.environ.get("FOUNDRY_RESOURCE"),
                                               api_key=os.environ.get("ANTHROPIC_FOUNDRY_API_KEY"), timeout=timeout)
    return anthropic.AsyncAnthropic(timeout=timeout)


def _cliente_ia():
    global _cliente
    if _cliente is None:
        _cliente = _criar_cliente()
    return _cliente


USO_SIMULADO_PADRAO = {"entrada": 1000, "saida": 500, "cache_leitura": 0, "cache_escrita": 0}


def _simulado(tarefa: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Resposta fixa para os testes: o arquivo é relido a cada chamada, então o teste pode trocá-la entre requisições.
    O uso de tokens vem da chave "uso" do arquivo (o mesmo para todas as tarefas) ou de USO_SIMULADO_PADRAO."""
    caminho = os.environ.get("IA_SIMULADO_ARQUIVO", "")
    if not caminho or not Path(caminho).exists():
        raise IAIndisponivel("IA simulada sem arquivo de respostas")
    respostas = json.loads(Path(caminho).read_text(encoding="utf-8"))
    uso = {**USO_SIMULADO_PADRAO, **(respostas.get("uso") or {}), "duracao_ms": 1}
    resposta = respostas.get(tarefa)
    if resposta is None or resposta == "erro":
        raise IAIndisponivel("IA simulada fora do ar")
    if resposta == "recusa":
        raise IAIndisponivel("o modelo recusou analisar este conteúdo", uso=uso)
    return resposta, uso


async def extrair_json(tarefa: str, sistema: str, conteudo: List[Dict[str, Any]], esquema: Dict[str, Any],
                       max_tokens: int = 16000) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Uma chamada ao modelo com saída em JSON no formato `esquema`.
    Devolve (dados, meta) com meta = {provedor, modelo, esforco, uso: {entrada, saida, cache_leitura, cache_escrita, duracao_ms}}."""
    p = provedor()
    meta: Dict[str, Any] = {"provedor": p, "modelo": modelo(), "esforco": esforco()}
    if p == "desligado":
        raise IAIndisponivel("IA desligada nesta instalação")
    if p == "simulado":
        dados, meta["uso"] = _simulado(tarefa)
        return dados, meta

    import anthropic

    inicio = time.monotonic()
    try:
        resposta = await _cliente_ia().messages.create(
            model=meta["modelo"],
            max_tokens=max_tokens,
            system=sistema,
            messages=[{"role": "user", "content": conteudo}],
            output_config={
                "effort": meta["esforco"],
                "format": {"type": "json_schema", "schema": esquema},
            },
        )
    except anthropic.APIStatusError as e:
        logger.warning("IA (%s) respondeu %s na tarefa %s", p, e.status_code, tarefa)
        raise IAIndisponivel("o serviço de IA recusou ou falhou ao processar o pedido") from e
    except anthropic.APIConnectionError as e:
        logger.warning("IA (%s) inacessível na tarefa %s: %s", p, tarefa, type(e).__name__)
        raise IAIndisponivel("o serviço de IA não respondeu") from e
    except Exception as e:  # credencial ausente, configuração incompleta, extra do SDK não instalado
        logger.warning("IA (%s) não configurada para a tarefa %s: %s", p, tarefa, type(e).__name__)
        raise IAIndisponivel("o serviço de IA não está configurado corretamente") from e

    uso = _uso(resposta, inicio)
    if resposta.stop_reason == "refusal":
        raise IAIndisponivel("o modelo recusou analisar este conteúdo", uso=uso)
    if resposta.stop_reason == "max_tokens":
        raise IAIndisponivel("a resposta do modelo ficou incompleta", uso=uso)
    texto = next((b.text for b in resposta.content if b.type == "text"), "")
    try:
        dados = json.loads(texto)
    except (ValueError, TypeError) as e:
        raise IAIndisponivel("a resposta do modelo veio fora do formato esperado", uso=uso) from e
    if not isinstance(dados, dict):
        raise IAIndisponivel("a resposta do modelo veio fora do formato esperado", uso=uso)
    meta["uso"] = uso
    return dados, meta
