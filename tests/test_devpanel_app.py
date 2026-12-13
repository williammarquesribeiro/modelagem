"""Servidor da interface: só em 127.0.0.1, na porta pedida."""
from devpanel import config
from devpanel.ui import app as app_mod


def test_servidor_sobe_so_no_loopback_e_na_porta_pedida(monkeypatch):
    chamadas = {}

    def falso_run(**kwargs):
        chamadas.update(kwargs)
    monkeypatch.setattr(app_mod.ui, "run", falso_run)
    monkeypatch.setattr(app_mod.pages, "register", lambda: chamadas.setdefault("paginas", True))
    app_mod.serve(porta=9123, abrir_navegador=False)
    assert chamadas["host"] == "127.0.0.1"
    assert chamadas["port"] == 9123
    assert chamadas["show"] is False
    assert chamadas["paginas"] is True


def test_porta_padrao_do_painel():
    assert config.PORTA_PAINEL == 8800
    assert config.HOST == "127.0.0.1"


def test_registro_de_paginas_chama_o_modulo_de_telas(monkeypatch):
    marcas = []
    monkeypatch.setattr(app_mod.pages, "register", lambda: marcas.append(1))
    app_mod.register_pages()
    assert marcas == [1]
