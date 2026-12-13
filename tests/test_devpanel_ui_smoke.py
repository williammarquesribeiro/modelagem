"""Smoke das telas: cada página abre no simulador de usuário e mostra o que deve mostrar."""
import pytest
from nicegui import ui

from devpanel.ui import pages
from tests.devpanel_helpers import criar_proposta, em_construcao, make_store


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    monkeypatch.setenv("DEVPANEL_ROOT", str(tmp_path))
    return tmp_path


async def test_visao_geral_abre_e_mostra_aguardando_o_dono(user, raiz):
    s = make_store(raiz)
    criar_proposta(s)
    pages.register()
    await user.open("/")
    await user.should_see("Visão geral")
    await user.should_see("E01")
