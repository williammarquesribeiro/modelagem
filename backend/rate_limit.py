"""Limite de tentativas falhas (login, código 2FA, senha) para frear força bruta.

Fica em memória do processo: vale para uma instância só do backend e zera quando ele reinicia.
Com mais de uma instância, troque por um armazenamento compartilhado (Redis, por exemplo).
"""
import math
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status


class FailureLimiter:
    """Conta falhas por chave numa janela de tempo e bloqueia a chave ao atingir o máximo."""

    def __init__(self, max_failures: int, window_seconds: int):
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self._failures = defaultdict(deque)
        self._lock = threading.Lock()
        self._last_sweep = time.monotonic()

    def _prune(self, key: str, now: float) -> deque:
        failures = self._failures[key]
        while failures and now - failures[0] >= self.window_seconds:
            failures.popleft()
        if not failures:
            self._failures.pop(key, None)
        return failures

    def check(self, *keys: str) -> None:
        """Recusa com 429 se qualquer uma das chaves já atingiu o limite."""
        now = time.monotonic()
        with self._lock:
            for key in keys:
                failures = self._prune(key, now)
                if len(failures) >= self.max_failures:
                    retry_after = math.ceil(self.window_seconds - (now - failures[0]))
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail=f"Muitas tentativas. Tente novamente em {math.ceil(retry_after / 60)} minuto(s).",
                        headers={"Retry-After": str(retry_after)},
                    )

    def _sweep(self, now: float) -> None:
        """Remove chaves sem falha recente. Sem isso, cada email ou IP tentado uma vez ficaria na memória para sempre,
        e um atacante variando emails faria a memória do backend crescer sem limite."""
        if now - self._last_sweep < 60:
            return
        self._last_sweep = now
        for key in list(self._failures):
            self._prune(key, now)

    def record_failure(self, *keys: str) -> None:
        now = time.monotonic()
        with self._lock:
            self._sweep(now)
            for key in keys:
                self._prune(key, now)
                self._failures[key].append(now)

    def reset(self, *keys: str) -> None:
        with self._lock:
            for key in keys:
                self._failures.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._failures.clear()


def client_ip(request: Request) -> str:
    """IP de quem chamou. Atrás de um proxy, rode o uvicorn com --proxy-headers para este valor ser o IP real."""
    return request.client.host if request.client else "desconhecido"


# Senha no login: 5 falhas por conta ou 20 por IP em 15 minutos.
login_por_conta = FailureLimiter(max_failures=5, window_seconds=15 * 60)
login_por_ip = FailureLimiter(max_failures=20, window_seconds=15 * 60)

# Código de 6 dígitos do 2FA (login, ativação) e senha pedida para desativar o 2FA: 5 falhas por conta em 15 minutos.
codigo_2fa_por_conta = FailureLimiter(max_failures=5, window_seconds=15 * 60)
senha_sensivel_por_conta = FailureLimiter(max_failures=5, window_seconds=15 * 60)

# Cadastro público: 10 contas por IP por hora.
cadastro_por_ip = FailureLimiter(max_failures=10, window_seconds=60 * 60)

# Limites de uso (contam toda chamada, não só falhas): configurar o 2FA gera um segredo novo a cada chamada,
# e cada diagrama ocupa até 10 MB no banco.
setup_2fa_por_conta = FailureLimiter(max_failures=10, window_seconds=60 * 60)

# Link de redefinição de senha (E08): 10 links inválidos por IP em 15 minutos.
redefinicao_por_ip = FailureLimiter(max_failures=10, window_seconds=15 * 60)

# Ver e aceitar convite (E13): página pública, o limite é por IP, como na redefinição de senha.
convite_por_ip = FailureLimiter(max_failures=10, window_seconds=15 * 60)

diagramas_por_usuario = FailureLimiter(max_failures=30, window_seconds=60 * 60)
