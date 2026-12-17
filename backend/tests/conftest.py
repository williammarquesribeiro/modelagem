"""Testes de ponta a ponta do backend: sobe o uvicorn de verdade num banco de teste descartável.

Precisa do MongoDB local (mongodb://localhost:27017, ou TEST_MONGO_URL). O banco de teste tem nome
aleatório e é apagado no fim; o banco de desenvolvimento não é tocado.

Rodar (na pasta backend):  .venv/Scripts/python -m pytest      (Linux/macOS: .venv/bin/python -m pytest)
"""
import http.cookiejar
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

import bcrypt
import pyotp
import pytest
from pymongo import MongoClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
MONGO_URL = os.environ.get("TEST_MONGO_URL", "mongodb://localhost:27017")
SENHA_PADRAO = "SenhaTeste123"


def _porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Servidor:
    def __init__(self, cadastro_publico: bool, ambiente_extra: dict = None):
        self.db_name = f"threat_modeling_test_{uuid.uuid4().hex[:8]}"
        self.email_pasta = Path(tempfile.mkdtemp(prefix="emails-teste-"))
        # Segredo do autenticador de cada conta com 2FA: Cliente.login usa para completar o segundo passo.
        self.segredos_totp = {}
        self.porta = _porta_livre()
        self.base = f"http://127.0.0.1:{self.porta}"
        self.env = {
            **os.environ,
            "MONGO_URL": MONGO_URL,
            "DB_NAME": self.db_name,
            "JWT_SECRET_KEY": secrets.token_urlsafe(48),
            "CORS_ORIGINS": "http://localhost:3000",
            "COOKIE_SECURE": "false",
            "ENVIRONMENT": "development",
            "CADASTRO_PUBLICO": "true" if cadastro_publico else "false",
            # Os testes nunca chamam um modelo de verdade, mesmo que o backend/.env tenha um provedor configurado.
            "IA_PROVEDOR": "desligado",
            # Vazias aqui para o backend/.env do laboratório (modelo, esforço) não vazar para os testes.
            "IA_MODELO": "", "IA_ESFORCO": "", "IA_ESFORCO_ANALISE": "",
            # E-mails gravados em arquivo numa pasta só deste servidor: os testes leem o link de lá.
            "EMAIL_MODO": "arquivo", "EMAIL_PASTA": str(self.email_pasta),
            "APP_URL_PUBLICA": "http://localhost:3000",
            **(ambiente_extra or {}),
        }
        # O load_dotenv do backend não sobrescreve variáveis já definidas: estas valem, não as do backend/.env.
        # Log num arquivo (não num pipe): um pipe que ninguém lê enche e trava o servidor.
        self.log = tempfile.NamedTemporaryFile(prefix="backend-teste-", suffix=".log", delete=False)
        self._subir()
        self.mongo = MongoClient(MONGO_URL)
        self.db = self.mongo[self.db_name]
        self._esperar()

    def _subir(self):
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "server:app", "--host", "127.0.0.1", "--port", str(self.porta)],
            cwd=BACKEND_DIR, env=self.env, stdout=self.log, stderr=subprocess.STDOUT,
        )

    def reiniciar(self):
        """Derruba o processo (sem esperar análises em andamento) e sobe de novo no mesmo banco e porta."""
        self.proc.kill()
        self.proc.wait(timeout=10)
        self._subir()
        self._esperar()

    def _esperar(self):
        for _ in range(100):
            if self.proc.poll() is not None:
                raise RuntimeError("backend de teste não subiu:\n" + Path(self.log.name).read_text(errors="replace"))
            try:
                urllib.request.urlopen(self.base + "/api/", timeout=1)
                return
            except Exception:
                time.sleep(0.2)
        raise RuntimeError("backend de teste não respondeu a tempo")

    def criar_usuario(self, role="user", senha=SENHA_PADRAO, email=None, ativo=True, rounds=4, com_2fa=None) -> dict:
        """rounds=4 deixa os testes rápidos; o teste de tempo de resposta usa o custo real (12).
        Nasce com 2FA ativo (obrigatório para todos desde a E13; para admin desde a E10), salvo com_2fa=False."""
        email = email or f"t.{uuid.uuid4().hex[:10]}@example.com"
        com_2fa = True if com_2fa is None else com_2fa
        segredo = pyotp.random_base32() if com_2fa else None
        doc = {
            "id": str(uuid.uuid4()),
            "email": email,
            "name": "Usuário de Teste",
            "role": role,
            "password_hash": bcrypt.hashpw(senha.encode(), bcrypt.gensalt(rounds)).decode(),
            "is_active": ativo,
            "totp_secret": segredo,
            "totp_enabled": bool(segredo),
            "token_version": 0,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self.db.users.insert_one(dict(doc))
        if segredo:
            self.segredos_totp[email] = segredo
        return doc

    def emails_para(self, destinatario: str) -> list:
        """Mensagens gravadas para o destinatário, da mais antiga para a mais nova."""
        import email
        from email import policy
        msgs = []
        for arq in sorted(self.email_pasta.glob("*.eml")):
            msg = email.message_from_bytes(arq.read_bytes(), policy=policy.default)
            if msg["To"] == destinatario:
                msgs.append(msg)
        return msgs

    def ultimo_token_de_redefinicao(self, destinatario: str) -> str:
        corpo = self.emails_para(destinatario)[-1].get_content()
        return corpo.split("#token=", 1)[1].split()[0]

    def encerrar(self):
        self.proc.terminate()
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.mongo.drop_database(self.db_name)
        self.mongo.close()
        self.log.close()
        Path(self.log.name).unlink(missing_ok=True)
        import shutil
        shutil.rmtree(self.email_pasta, ignore_errors=True)


class Cliente:
    """Faz o papel do navegador: guarda o cookie de sessão e manda X-Requested-With como o frontend."""

    def __init__(self, servidor: Servidor, xrw: bool = True, jar=None):
        self.servidor = servidor
        self.api = servidor.base + "/api"
        self.jar = jar if jar is not None else http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.xrw = xrw

    def call(self, method, path, body=None, bearer=None, raw_path=False):
        url = path if raw_path else self.api + path
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        if data is not None:
            req.add_header("Content-Type", "application/json")
        if self.xrw:
            req.add_header("X-Requested-With", "XMLHttpRequest")
        if bearer:
            req.add_header("Authorization", f"Bearer {bearer}")
        try:
            with self.opener.open(req) as r:
                return Resposta(r.status, r.read(), r.headers)
        except urllib.error.HTTPError as e:
            return Resposta(e.code, e.read(), e.headers)

    def enviar_arquivo(self, path, nome, dados: bytes):
        """POST multipart com um campo 'file', como o dropzone do frontend."""
        fronteira = "----teste" + uuid.uuid4().hex
        corpo = (f"--{fronteira}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{nome}\"\r\n"
                 f"Content-Type: application/octet-stream\r\n\r\n").encode() + dados + f"\r\n--{fronteira}--\r\n".encode()
        req = urllib.request.Request(self.api + path, data=corpo, method="POST")
        req.add_header("Content-Type", f"multipart/form-data; boundary={fronteira}")
        if self.xrw:
            req.add_header("X-Requested-With", "XMLHttpRequest")
        try:
            with self.opener.open(req) as r:
                return Resposta(r.status, r.read(), r.headers)
        except urllib.error.HTTPError as e:
            return Resposta(e.code, e.read(), e.headers)

    def reautenticar(self, senha=SENHA_PADRAO):
        """Confirma a senha do admin: libera ações sensíveis por 5 minutos nesta sessão (E08)."""
        return self.call("POST", "/auth/reautenticar", {"password": senha})

    def login(self, email, senha=SENHA_PADRAO):
        """Entra como o frontend: se a conta tem 2FA conhecido do servidor de teste, completa com o código."""
        r = self.call("POST", "/auth/login", {"email": email, "password": senha})
        segredo = self.servidor.segredos_totp.get(email)
        if r.status == 200 and r.json.get("requires_2fa") and segredo:
            r = self.call("POST", "/auth/verify-2fa", {"email": email, "token": pyotp.TOTP(segredo).now(),
                                                         "temp_token": r.json["temp_token"]})
        return r

    def analisar(self, pid, esperar=True, limite_segundos=60):
        """Pede a análise (202, roda em segundo plano desde a E16) e espera o projeto sair de analyzing."""
        r = self.call("POST", f"/projects/{pid}/analyze")
        if esperar and r.status == 202:
            self.esperar_analise(pid, limite_segundos)
        return r

    def esperar_analise(self, pid, limite_segundos=60):
        fim = time.monotonic() + limite_segundos
        while time.monotonic() < fim:
            p = self.call("GET", f"/projects/{pid}").json
            if p["status"] != "analyzing":
                return p
            time.sleep(0.1)
        raise AssertionError(f"análise de {pid} não terminou em {limite_segundos} s")

    def cookie(self):
        return next((c for c in self.jar if c.name == "bmg_session"), None)


class Resposta:
    def __init__(self, status, corpo: bytes, headers):
        self.status = status
        self.corpo = corpo
        self.headers = headers

    @property
    def json(self):
        return json.loads(self.corpo)

    def __repr__(self):
        return f"<{self.status} {self.corpo[:200]!r}>"


@pytest.fixture(scope="session")
def servidor():
    s = Servidor(cadastro_publico=False)
    yield s
    s.encerrar()


@pytest.fixture(scope="session")
def servidor_cadastro_aberto():
    s = Servidor(cadastro_publico=True)
    yield s
    s.encerrar()


@pytest.fixture(scope="module")
def servidor_isolado():
    """Servidor só deste módulo: os testes de força bruta enchem o limite de tentativas por IP."""
    s = Servidor(cadastro_publico=False)
    yield s
    s.encerrar()


class IASimulada:
    """Respostas da IA simulada do backend: o servidor relê o arquivo a cada chamada."""

    def __init__(self):
        self.arquivo = Path(tempfile.mkdtemp(prefix="ia-simulada-")) / "respostas.json"
        self.responder(texto="erro", diagrama="erro")

    def responder(self, texto=None, diagrama=None, analise=None, atraso_segundos=0):
        """texto/diagrama/analise: dict com a resposta no formato do esquema, ou "erro" para simular a IA fora do ar.
        atraso_segundos: a IA demora a responder (análise em segundo plano, E16)."""
        self.arquivo.write_text(json.dumps({"texto": texto, "diagrama": diagrama, "analise": analise,
                                            "atraso_segundos": atraso_segundos}), encoding="utf-8")


@pytest.fixture(scope="module")
def ia_simulada():
    return IASimulada()


@pytest.fixture(scope="module")
def servidor_ia(ia_simulada):
    """Servidor com a IA simulada: as respostas vêm do arquivo de ia_simulada, sem rede."""
    s = Servidor(cadastro_publico=False, ambiente_extra={
        "IA_PROVEDOR": "simulado", "IA_SIMULADO_ARQUIVO": str(ia_simulada.arquivo),
    })
    yield s
    s.encerrar()


@pytest.fixture
def novo_cliente(servidor):
    return lambda **kw: Cliente(servidor, **kw)


@pytest.fixture
def usuario(servidor):
    return servidor.criar_usuario()


@pytest.fixture
def admin(servidor):
    doc = servidor.criar_usuario(role="admin")
    cli = Cliente(servidor)
    assert cli.login(doc["email"]).status == 200
    return doc, cli
