"""E04: regras locais, conferência de trecho literal e cruzamento das fontes, sem servidor."""
import deteccao


def test_regras_acham_palavra_com_ou_sem_acento_e_mostram_a_frase():
    por_tipo, _ = deteccao.regras_no_texto({"descricao": "Faz a TRANSFERÊNCIA entre contas. Outra frase."})
    ev = por_tipo["cash_out"][0]
    assert ev["trecho"] == "Faz a TRANSFERÊNCIA entre contas"
    assert ev["local"] == "Descrição" and ev["fonte"] == "regra"


def test_sem_acesso_externo_nao_conta_como_exposicao():
    por_tipo, interno = deteccao.regras_no_texto({"descricao": "Serviço sem acesso externo."})
    assert interno and not por_tipo["exposicao"]


def test_trecho_precisa_existir_no_texto():
    texto = "O cliente  envia PIX\npara terceiros."
    assert deteccao.trecho_existe("envia PIX para terceiros", texto)
    assert deteccao.trecho_existe('"…envia pix para terceiros"', texto)
    assert not deteccao.trecho_existe("envia TED para terceiros", texto)
    assert not deteccao.trecho_existe("o", texto)


def test_resposta_da_ia_com_campo_errado_e_descartada():
    campos = {"descricao": "Envia PIX.", "fluxo_de_dados": ""}
    r = deteccao.validar_resposta_texto({"itens": [
        {"tipo": "cash_out", "descricao": "", "campo": "fluxo_de_dados", "trecho": "Envia PIX"},
        {"tipo": "cash_out", "descricao": "", "campo": "descricao", "trecho": "Envia PIX"},
        {"tipo": "inventado", "descricao": "", "campo": "descricao", "trecho": "Envia PIX"},
    ]}, campos)
    assert len(r["por_tipo"]["cash_out"]) == 1 and r["descartados"] == 2


def test_cruzamento_define_confianca_e_nunca_diz_nao():
    regras = {t: [] for t in deteccao.TIPOS}
    regras["cash_out"] = [deteccao._evidencia("texto", "regra", "Descrição", "envia PIX")]
    diag = deteccao.validar_resposta_diagrama({"itens": [
        {"tipo": "cash_out", "descricao": "", "elemento": "seta App -> PIX", "pagina": 1},
        {"tipo": "exposicao", "descricao": "", "elemento": "Internet -> Gateway", "pagina": 2},
    ]})
    r = deteccao.cruzar(regras, [], None, diag)
    conf = {s["tipo"]: s["confianca"] for s in r["sugestoes"]}
    assert conf == {"cash_in": "nao_encontrado", "cash_out": "alta", "autenticacao": "nao_encontrado",
                    "exposicao": "a_confirmar"}
    exp = next(s for s in r["sugestoes"] if s["tipo"] == "exposicao")
    assert exp["evidencias"][0]["local"] == "Diagrama, página 2"
    assert r["divergencias"] == []


# ---------------------------------------------------------------- E18: negação na regra de exposição

import pytest


@pytest.mark.parametrize("frase", [
    "Sistema de uso interno, sem acesso pela internet.",
    "Sem acesso via internet.",
    "Sem acesso à internet.",
    "Sem exposição à internet.",
    "Sem exposição externa.",
    "Sem conexão com a internet.",
    "Não é exposto à internet.",
    "O serviço não fica exposto externamente.",
    "Não está exposta para parceiros.",
    "Não acessível pela internet.",
    "Não é acessível externamente.",
    "Não tem acesso externo.",
    "Não possui acesso pela internet.",
    "Inacessível pela internet.",
])
def test_negacao_de_exposicao_nao_conta_como_exposicao(frase):
    por_tipo, interno = deteccao.regras_no_texto({"descricao": frase})
    assert not por_tipo["exposicao"], por_tipo["exposicao"]
    assert interno  # o trecho continua valendo como indicação de uso interno


@pytest.mark.parametrize("frase,palavra", [
    ("O cliente tem acesso pela internet.", "internet"),
    ("O portal fica exposto à internet.", "internet"),
    ("App para clientes.", "App"),
    ("API para parceiros.", "parceiros"),
    ("Webhook recebe avisos do parceiro de cobrança.", "Webhook"),
])
def test_afirmacao_de_exposicao_continua_detectada(frase, palavra):
    por_tipo, _ = deteccao.regras_no_texto({"descricao": frase})
    assert any(palavra in e["descricao"] for e in por_tipo["exposicao"]), por_tipo["exposicao"]


def test_negacao_so_anula_a_propria_expressao():
    texto = "O backoffice é de uso interno, sem acesso pela internet, mas a API é exposta à internet para parceiros."
    por_tipo, interno = deteccao.regras_no_texto({"descricao": texto})
    descricoes = [e["descricao"] for e in por_tipo["exposicao"]]
    assert descricoes.count('menção a "internet"') == 1  # só o da afirmação
    assert 'menção a "parceiros"' in descricoes and interno


def test_texto_interno_com_negacao_nao_gera_divergencia():
    regras, interno = deteccao.regras_no_texto({"descricao": "Sistema de uso interno, sem acesso pela internet."})
    r = deteccao.cruzar(regras, interno, None, None)
    exp = next(s for s in r["sugestoes"] if s["tipo"] == "exposicao")
    assert exp["confianca"] == "nao_encontrado" and r["divergencias"] == []


def test_cenario_interno_da_bateria_so_com_regras():
    """O cenário conciliacao-interna-sem-mtls da E17 não pode ter exposição detectada pelas regras."""
    from evals import avaliador, rodar
    c = avaliador.carregar_cenarios(ids=["conciliacao-interna-sem-mtls"])[0]
    regras, interno = deteccao.regras_no_texto(rodar._campos(c["projeto"]))
    assert not regras["exposicao"] and interno
