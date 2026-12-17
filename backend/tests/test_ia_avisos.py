"""E09: aviso claro quando falta a credencial da IA, ela é recusada ou a conta está sem créditos (sem rede)."""
import asyncio

import anthropic
import httpx2
import pytest

import ia

CHAVE_FALSA = "sk-ant-valor-que-nao-pode-vazar"


class _Mensagens:
    def __init__(self, erro):
        self.erro = erro

    async def create(self, **_):
        raise self.erro


class _ClienteFalso:
    def __init__(self, erro):
        self.messages = _Mensagens(erro)


def _erro_http(classe, status, mensagem):
    resposta = httpx2.Response(status, request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))
    return classe(mensagem, response=resposta, body=None)


def _chamar(monkeypatch, provedor, erro):
    monkeypatch.setenv("IA_PROVEDOR", provedor)
    monkeypatch.setattr(ia, "_cliente_ia", lambda: _ClienteFalso(erro))
    with pytest.raises(ia.IAIndisponivel) as exc:
        asyncio.run(ia.extrair_json("texto", "sistema", [{"type": "text", "text": "oi"}], {"type": "object"}))
    return str(exc.value)


def test_sem_credencial_diz_qual_variavel_preencher(monkeypatch, caplog):
    erro = TypeError('"Could not resolve authentication method. Expected one of api_key, auth_token, or credentials"')
    msg = _chamar(monkeypatch, "anthropic", erro)
    assert msg == "falta a credencial da IA: preencha ANTHROPIC_API_KEY no backend/.env"
    assert "TypeError" not in msg
    assert "falta a credencial" in caplog.text


@pytest.mark.parametrize("provedor,trecho", [
    ("bedrock", "AWS_REGION"), ("vertex", "VERTEX_PROJECT_ID"), ("foundry", "ANTHROPIC_FOUNDRY_API_KEY"),
])
def test_aviso_de_credencial_por_provedor(monkeypatch, provedor, trecho):
    msg = _chamar(monkeypatch, provedor, TypeError("Could not resolve authentication method"))
    assert trecho in msg


def test_credencial_recusada_nao_mostra_o_valor(monkeypatch, caplog):
    monkeypatch.setenv("ANTHROPIC_API_KEY", CHAVE_FALSA)
    erro = _erro_http(anthropic.AuthenticationError, 401, "invalid x-api-key")
    msg = _chamar(monkeypatch, "anthropic", erro)
    assert msg == "a credencial da IA foi recusada: confira ANTHROPIC_API_KEY no backend/.env"
    assert CHAVE_FALSA not in msg and CHAVE_FALSA not in caplog.text


def test_conta_sem_creditos(monkeypatch):
    erro = _erro_http(anthropic.BadRequestError, 400, "Your credit balance is too low to access the Anthropic API.")
    assert "sem créditos" in _chamar(monkeypatch, "anthropic", erro)


def test_outros_erros_continuam_genericos(monkeypatch):
    assert _chamar(monkeypatch, "anthropic", ValueError("qualquer coisa")) == "o serviço de IA não está configurado corretamente"
    erro = _erro_http(anthropic.UnprocessableEntityError, 422, "pedido inválido")
    assert _chamar(monkeypatch, "anthropic", erro) == "o serviço de IA recusou ou falhou ao processar o pedido"
    # E16: 5xx é falha passageira; esgotadas as tentativas, a mensagem diz isso.
    monkeypatch.setenv("IA_ESPERA_BASE_SEGUNDOS", "0")
    erro = _erro_http(anthropic.InternalServerError, 500, "overloaded")
    assert _chamar(monkeypatch, "anthropic", erro) == "o serviço de IA continuou falhando depois de 3 tentativa(s)"
