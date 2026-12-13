"""Arquivo principal usado pelo simulador de usuário do NiceGUI nos testes de tela do painel."""
from nicegui import ui

from devpanel.ui import pages

pages.register()

if __name__ in {"__main__", "__mp_main__"}:
    ui.run(show=False, reload=False)
