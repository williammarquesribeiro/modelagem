"""Sobe a interface do painel de desenvolvimento. Roda SÓ neste computador (127.0.0.1)."""
from nicegui import ui

from devpanel import config
from devpanel.ui import pages


def register_pages() -> None:
    pages.register()


def serve(porta: int = config.PORTA_PAINEL, abrir_navegador: bool = False) -> None:
    register_pages()
    ui.run(host=config.HOST, port=porta, title=f"Painel de desenvolvimento · {config.NOME_DO_PROJETO}",
           favicon="🧭", reload=False, show=abrir_navegador, dark=None, language="pt-BR",
           show_welcome_message=False, binding_refresh_interval=0.5)
