"""E16: nova tentativa com espera exponencial e jitter em falha passageira da IA; erro permanente não repete."""
import asyncio
import logging
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

import ia

URL = "https://api.anthropic.com/v1/messages"


def _http(classe, status, cabecalhos=None):
    resposta = httpx2.Response(status, headers=cabecalhos or {}, request=httpx2.Request("POST", URL))
    return classe("falha", response=resposta, body=None)


def _ok():
    return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text='{"ok": true}')])


class _Cliente:
    """Levanta os erros da lista em ordem; depois responde certo."""

    def __init__(self, erros):
        self.erros = list(erros)
        self.chamadas = 0

        async def create(**_):
            self.chamadas += 1
            if self.erros:
                raise self.erros.pop(0)
            return _ok()

        self.messages = SimpleNamespace(create=create)


@pytest.fixture
def esperas(monkeypatch):
    """Troca o sleep do ia.py por um que só anota quanto esperaria."""
    anotadas = []

    async def dormir(segundos):
        anotadas.append(segundos)

    monkeypatch.setattr(ia.asyncio, "sleep", dormir)
    monkeypatch.setenv("IA_PROVEDOR", "anthropic")
    for nome in ("IA_TENTATIVAS", "IA_ESPERA_BASE_SEGUNDOS", "IA_ESPERA_MAX_SEGUNDOS"):
        monkeypatch.delenv(nome, raising=False)
    return anotadas


def _chamar(monkeypatch, cliente):
    monkeypatch.setattr(ia, "_cliente_ia", lambda: cliente)
    return asyncio.run(ia.extrair_json("analise", "sistema", [{"type": "text", "text": "oi"}], {"type": "object"}))


def _timeout():
    return anthropic.APITimeoutError(request=httpx2.Request("POST", URL))


def _rede():
    return anthropic.APIConnectionError(request=httpx2.Request("POST", URL))


@pytest.mark.parametrize("erro", [
    lambda: _http(anthropic.RateLimitError, 429),
    lambda: _http(anthropic.InternalServerError, 500),
    lambda: _http(anthropic.APIStatusError, 529),
    _timeout,
    _rede,
], ids=["429", "500", "529", "timeout", "rede"])
def test_falha_passageira_e_repetida_e_a_resposta_seguinte_vale(monkeypatch, esperas, caplog, erro):
    cliente = _Cliente([erro()])
    with caplog.at_level(logging.INFO, logger="ia"):
        dados, meta = _chamar(monkeypatch, cliente)
    assert dados == {"ok": True}
    assert cliente.chamadas == 2 and len(esperas) == 1
    assert meta["tentativas"] == "2"
    assert "falha passageira na tentativa 1 de 3" in caplog.text
    assert "na tentativa 2" in caplog.text


@pytest.mark.parametrize("erro", [
    lambda: _http(anthropic.AuthenticationError, 401),
    lambda: _http(anthropic.PermissionDeniedError, 403),
    lambda: _http(anthropic.BadRequestError, 400),
    lambda: TypeError("Could not resolve authentication method"),
], ids=["401", "403", "400", "sem-credencial"])
def test_erro_permanente_nao_e_repetido(monkeypatch, esperas, erro):
    cliente = _Cliente([erro()])
    with pytest.raises(ia.IAIndisponivel):
        _chamar(monkeypatch, cliente)
    assert cliente.chamadas == 1 and esperas == []


def test_esgotadas_as_tentativas_avisa_e_respeita_o_limite_configurado(monkeypatch, esperas):
    monkeypatch.setenv("IA_TENTATIVAS", "4")
    cliente = _Cliente([_http(anthropic.RateLimitError, 429) for _ in range(10)])
    with pytest.raises(ia.IAIndisponivel) as exc:
        _chamar(monkeypatch, cliente)
    assert cliente.chamadas == 4 and len(esperas) == 3
    assert str(exc.value) == "o serviço de IA continuou falhando depois de 4 tentativa(s)"


def test_rede_fora_esgotada_mantem_a_mensagem_de_sem_resposta(monkeypatch, esperas):
    cliente = _Cliente([_rede() for _ in range(5)])
    with pytest.raises(ia.IAIndisponivel) as exc:
        _chamar(monkeypatch, cliente)
    assert cliente.chamadas == 3
    assert str(exc.value) == "o serviço de IA não respondeu"


def test_uma_tentativa_so_desliga_a_repeticao(monkeypatch, esperas):
    monkeypatch.setenv("IA_TENTATIVAS", "1")
    cliente = _Cliente([_http(anthropic.RateLimitError, 429)])
    with pytest.raises(ia.IAIndisponivel):
        _chamar(monkeypatch, cliente)
    assert cliente.chamadas == 1 and esperas == []


def test_espera_cresce_exponencialmente_com_jitter_e_teto(monkeypatch):
    monkeypatch.setenv("IA_ESPERA_BASE_SEGUNDOS", "2")
    monkeypatch.setenv("IA_ESPERA_MAX_SEGUNDOS", "10")
    for n, limite in ((1, 2), (2, 4), (3, 8), (4, 10), (8, 10)):
        for _ in range(50):
            assert limite / 2 <= ia.espera(n) <= limite


def test_espera_respeita_retry_after_sem_passar_do_teto(monkeypatch):
    monkeypatch.setenv("IA_ESPERA_BASE_SEGUNDOS", "1")
    monkeypatch.setenv("IA_ESPERA_MAX_SEGUNDOS", "30")
    assert ia.espera(1, _http(anthropic.RateLimitError, 429, {"retry-after": "12"})) == 12
    assert ia.espera(1, _http(anthropic.RateLimitError, 429, {"retry-after": "999"})) == 30
    assert ia.espera(1, _http(anthropic.RateLimitError, 429, {"retry-after": "Wed, 21 Oct 2026 07:28:00 GMT"})) <= 1


def test_cliente_do_sdk_nao_repete_por_conta_propria(monkeypatch):
    monkeypatch.setenv("IA_PROVEDOR", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-teste")
    assert ia._criar_cliente().max_retries == 0
