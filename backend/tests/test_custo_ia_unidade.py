"""E06: preços do .env e cálculo de custo, sem servidor."""
import pytest

import custo_ia


def test_custo_soma_entrada_saida_e_cache():
    tabela = {"entrada": 4.0, "saida": 20.0, "cache_leitura": 0.4, "cache_escrita": 5.0}
    uso = {"entrada": 2000, "saida": 1000, "cache_leitura": 10_000, "cache_escrita": 1000}
    # 2000*4 + 1000*20 + 10000*0,4 + 1000*5 = 8000 + 20000 + 4000 + 5000 = 37000 / 1e6
    assert custo_ia.custo_usd(uso, tabela) == pytest.approx(0.037)
    assert custo_ia.custo_usd(uso, None) is None


def test_precos_vem_do_env_e_mudam_para_as_proximas_chamadas(monkeypatch):
    monkeypatch.delenv("IA_PRECO_CACHE_LEITURA_USD_MTOK", raising=False)
    monkeypatch.delenv("IA_PRECO_CACHE_ESCRITA_USD_MTOK", raising=False)
    monkeypatch.delenv("IA_PRECO_ENTRADA_USD_MTOK", raising=False)
    monkeypatch.setenv("IA_PRECO_SAIDA_USD_MTOK", "20")
    assert custo_ia.precos() is None  # sem o preço de entrada não há custo

    monkeypatch.setenv("IA_PRECO_ENTRADA_USD_MTOK", "4")
    assert custo_ia.precos() == {"entrada": 4.0, "saida": 20.0, "cache_leitura": 0.4, "cache_escrita": 5.0}
    monkeypatch.setenv("IA_PRECO_ENTRADA_USD_MTOK", "2,5")  # vírgula decimal também vale
    assert custo_ia.precos()["entrada"] == 2.5
    monkeypatch.setenv("IA_PRECO_ENTRADA_USD_MTOK", "abc")
    assert custo_ia.precos() is None


def test_teto_zero_ou_vazio_e_sem_teto(monkeypatch):
    monkeypatch.setenv("IA_TETO_MENSAL_USD", "0")
    assert custo_ia.teto_usd() is None
    monkeypatch.setenv("IA_TETO_MENSAL_USD", "")
    assert custo_ia.teto_usd() is None
    monkeypatch.setenv("IA_TETO_MENSAL_USD", "150")
    assert custo_ia.teto_usd() == 150.0
