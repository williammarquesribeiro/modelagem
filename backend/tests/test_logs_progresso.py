"""E11: logs de progresso da detecção e da análise, sem conteúdo do projeto nem segredos."""
import asyncio
import logging
from pathlib import Path
from types import SimpleNamespace

import ia
from test_analise_agente import TODAS_AS_CAIXAS, _logado, _resposta

# Texto que só existe no projeto de teste: não pode aparecer em nenhum log.
MARCA = "Xyzzy-segredo-do-projeto-4471"
CHAVE_FALSA = "sk-ant-valor-que-nao-pode-vazar"


def _log(servidor) -> str:
    servidor.log.flush()
    return Path(servidor.log.name).read_text(encoding="utf-8", errors="replace")


def _projeto(cli):
    r = cli.call("POST", "/projects", {"name": f"Projeto {MARCA}", "description": f"Envio de PIX pelo app. {MARCA}",
                                       "scope": TODAS_AS_CAIXAS, "architecture_components": ["App Mobile", "Core Bancário"]})
    assert r.status == 200, r
    return r.json["id"]


def test_analise_com_ia_mostra_cada_passo_sem_conteudo_do_projeto(servidor_ia, ia_simulada):
    u, cli = _logado(servidor_ia)
    pid = _projeto(cli)
    ia_simulada.responder(analise=_resposta())
    assert cli.call("POST", f"/projects/{pid}/analyze").status == 200
    log = _log(servidor_ia)
    for trecho in (f"análise {pid}: pedida por {u['email']}", f"análise {pid}: regras aplicadas",
                   f"análise {pid}: chamando a IA", "IA simulada: tarefa analise",
                   f"análise {pid}: IA trouxe", f"análise {pid}: rascunho salvo em", "(modo regras_e_agente)"):
        assert trecho in log, trecho
    # Os passos vêm antes da linha da requisição terminar.
    assert log.index(f"análise {pid}: rascunho salvo em") < log.index(f"/api/projects/{pid}/analyze")
    assert MARCA not in log


def test_analise_com_ia_fora_do_ar_registra_a_queda_para_as_regras(servidor_ia, ia_simulada):
    _, cli = _logado(servidor_ia)
    pid = _projeto(cli)
    ia_simulada.responder(analise="erro")
    assert cli.call("POST", f"/projects/{pid}/analyze").status == 200
    log = _log(servidor_ia)
    assert f"análise {pid}: IA indisponível (IA simulada fora do ar), análise só das regras" in log
    assert f"análise {pid}: rascunho salvo em" in log and "(modo regras)" in log
    assert MARCA not in log


def test_analise_sem_ia_indica_o_modo(servidor):
    _, cli = _logado(servidor)
    pid = _projeto(cli)
    assert cli.call("POST", f"/projects/{pid}/analyze").status == 200
    log = _log(servidor)
    assert f"análise {pid}: IA desligada, análise só das regras" in log
    assert MARCA not in log


def test_deteccao_mostra_inicio_leitura_e_fim_sem_o_texto(servidor_ia, ia_simulada):
    _, cli = _logado(servidor_ia)
    ia_simulada.responder(texto={"itens": [], "fluxos": [], "declara_uso_interno": [], "instrucoes_suspeitas": False})
    r = cli.call("POST", "/deteccao-escopo", {"description": f"Aplicativo que envia PIX. {MARCA}"})
    assert r.status == 200, r
    log = _log(servidor_ia)
    for trecho in ("detecção iniciada: 1 campo(s) de texto preenchido(s), sem diagrama; IA simulado",
                   "detecção: IA leu o texto em", "detecção concluída em", "(texto: regras_e_ia, diagrama: sem_diagrama)"):
        assert trecho in log, trecho
    assert MARCA not in log


def test_deteccao_com_ia_fora_do_ar_registra_o_motivo(servidor_ia, ia_simulada):
    _, cli = _logado(servidor_ia)
    ia_simulada.responder(texto="erro")
    assert cli.call("POST", "/deteccao-escopo", {"description": "Aplicativo que envia PIX."}).status == 200
    assert "detecção: IA não leu o texto (IA simulada fora do ar)" in _log(servidor_ia)


class _ClienteQueResponde:
    def __init__(self):
        async def create(**_):
            return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text='{"ok": true}')])
        self.messages = SimpleNamespace(create=create)


def test_chamada_real_registra_modelo_esforco_e_tempo_sem_conteudo_nem_chave(monkeypatch, caplog):
    monkeypatch.setenv("IA_PROVEDOR", "anthropic")
    monkeypatch.setenv("IA_MODELO", "modelo-de-teste")
    monkeypatch.setenv("ANTHROPIC_API_KEY", CHAVE_FALSA)
    monkeypatch.setattr(ia, "_cliente_ia", lambda: _ClienteQueResponde())
    with caplog.at_level(logging.INFO, logger="ia"):
        dados, _ = asyncio.run(ia.extrair_json("analise", f"sistema {MARCA}", [{"type": "text", "text": MARCA}],
                                               {"type": "object"}, esforco="high"))
    assert dados == {"ok": True}
    assert "IA (anthropic, modelo modelo-de-teste, esforço high): tarefa analise enviada" in caplog.text
    assert "IA respondeu à tarefa analise em" in caplog.text and "(fim: end_turn)" in caplog.text
    assert MARCA not in caplog.text and CHAVE_FALSA not in caplog.text
