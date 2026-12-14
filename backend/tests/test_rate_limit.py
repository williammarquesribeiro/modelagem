"""Testes unitários do limitador de tentativas (sem servidor)."""
import pytest
from fastapi import HTTPException

from rate_limit import FailureLimiter


def test_bloqueia_ao_atingir_o_maximo_e_reset_libera():
    lim = FailureLimiter(max_failures=3, window_seconds=60)
    for _ in range(3):
        lim.check("k")
        lim.record_failure("k")
    with pytest.raises(HTTPException) as erro:
        lim.check("k")
    assert erro.value.status_code == 429
    assert int(erro.value.headers["Retry-After"]) > 0
    lim.reset("k")
    lim.check("k")


def test_chaves_sao_independentes():
    lim = FailureLimiter(max_failures=1, window_seconds=60)
    lim.record_failure("a")
    with pytest.raises(HTTPException):
        lim.check("a")
    lim.check("b")


def test_falhas_expiram_com_a_janela(monkeypatch):
    agora = [1000.0]
    monkeypatch.setattr("rate_limit.time.monotonic", lambda: agora[0])
    lim = FailureLimiter(max_failures=1, window_seconds=10)
    lim.record_failure("k")
    with pytest.raises(HTTPException):
        lim.check("k")
    agora[0] += 11
    lim.check("k")


def test_limpeza_remove_chaves_antigas_da_memoria(monkeypatch):
    agora = [1000.0]
    monkeypatch.setattr("rate_limit.time.monotonic", lambda: agora[0])
    lim = FailureLimiter(max_failures=5, window_seconds=10)
    lim._last_sweep = agora[0]
    for i in range(1000):
        lim.record_failure(f"email{i}")
    assert len(lim._failures) == 1000
    agora[0] += 61  # passou a janela e o intervalo da limpeza
    lim.record_failure("novo")
    assert len(lim._failures) == 1
