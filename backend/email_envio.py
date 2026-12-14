"""Envio de e-mail do sistema (E08: link de redefinição de senha).

Modo escolhido no backend/.env (EMAIL_MODO):
    arquivo  (padrão) não envia nada: grava cada mensagem como .eml em EMAIL_PASTA (desenvolvimento e testes)
    smtp     envia pelo servidor SMTP do banco (EMAIL_SMTP_HOST, EMAIL_SMTP_PORTA, EMAIL_SMTP_SEGURANCA,
             EMAIL_SMTP_USUARIO, EMAIL_SMTP_SENHA, EMAIL_REMETENTE)

O conteúdo da mensagem nunca vai para o log: o link de redefinição é um segredo até ser usado.
"""
import asyncio
import logging
import os
import smtplib
import ssl
import uuid
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

logger = logging.getLogger("email")


class EmailFalhou(Exception):
    """A mensagem não pôde ser enviada. O texto vai para a tela, sem detalhe interno."""


def _modo() -> str:
    return os.environ.get("EMAIL_MODO", "arquivo").strip().lower() or "arquivo"


def _pasta() -> Path:
    return Path(os.environ.get("EMAIL_PASTA", str(Path(__file__).parent / "emails_enviados")))


def _mensagem(para: str, assunto: str, texto: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = os.environ.get("EMAIL_REMETENTE", "nao-responda@localhost")
    msg["To"] = para
    msg["Subject"] = assunto
    msg["Date"] = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")
    msg.set_content(texto)
    return msg


def _gravar_em_arquivo(msg: EmailMessage) -> None:
    pasta = _pasta()
    pasta.mkdir(parents=True, exist_ok=True)
    nome = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:8]}.eml"
    (pasta / nome).write_bytes(msg.as_bytes())


def _enviar_smtp(msg: EmailMessage) -> None:
    host = os.environ.get("EMAIL_SMTP_HOST", "").strip()
    if not host:
        raise EmailFalhou("o servidor de e-mail não está configurado")
    porta = int(os.environ.get("EMAIL_SMTP_PORTA", "587"))
    seguranca = os.environ.get("EMAIL_SMTP_SEGURANCA", "starttls").strip().lower()
    usuario = os.environ.get("EMAIL_SMTP_USUARIO", "").strip()
    senha = os.environ.get("EMAIL_SMTP_SENHA", "")
    contexto = ssl.create_default_context()
    if seguranca == "ssl":
        conexao = smtplib.SMTP_SSL(host, porta, timeout=20, context=contexto)
    else:
        conexao = smtplib.SMTP(host, porta, timeout=20)
    with conexao:
        if seguranca == "starttls":
            conexao.starttls(context=contexto)
        if usuario:
            conexao.login(usuario, senha)
        conexao.send_message(msg)


async def enviar(para: str, assunto: str, texto: str) -> None:
    """Envia (ou grava, no modo arquivo) uma mensagem de texto simples. Falha vira EmailFalhou."""
    msg = _mensagem(para, assunto, texto)
    modo = _modo()
    try:
        if modo == "smtp":
            await asyncio.to_thread(_enviar_smtp, msg)
        else:
            await asyncio.to_thread(_gravar_em_arquivo, msg)
    except EmailFalhou:
        raise
    except Exception as e:
        logger.warning("Falha ao enviar e-mail (modo %s): %s", modo, type(e).__name__)
        raise EmailFalhou("não foi possível enviar o e-mail agora") from e
    logger.info("E-mail '%s' %s para %s", assunto, "enviado" if modo == "smtp" else "gravado em arquivo", para)
