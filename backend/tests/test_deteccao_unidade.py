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
