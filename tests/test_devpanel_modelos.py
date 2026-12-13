"""Tabela de transições e estados: a regra de quem pode mudar o quê está escrita aqui."""
from devpanel.models import ESTADOS, PORTOES, ROTULOS, TRANSICOES, USUARIO, ASSISTENTE


def test_todo_estado_tem_rotulo_e_todos_os_rotulos_sao_estados():
    assert set(ROTULOS) == set(ESTADOS)


def test_toda_transicao_usa_estados_conhecidos():
    for de, para in TRANSICOES:
        assert de in ESTADOS and para in ESTADOS


def test_portoes_so_o_dono_pode_fazer():
    for chave in PORTOES:
        assert TRANSICOES[chave] == {USUARIO}


def test_assistente_nunca_aprova_nem_reprova_pela_tabela():
    for chave, quem in TRANSICOES.items():
        if chave[1] in ("aprovada",) or chave in (("aguardando_aprovacao", "reprovada"), ("proposta", "escopo_aprovado")):
            assert ASSISTENTE not in quem


def test_todo_estado_exceto_cancelada_pode_ser_cancelado_pelo_dono():
    for estado in ESTADOS:
        if estado != "cancelada":
            assert TRANSICOES[(estado, "cancelada")] == {USUARIO}


def test_bloqueada_nao_se_alcanca_por_transicao_livre_sem_comando_proprio():
    # bloquear e retomar têm comandos próprios; a tabela só registra de onde saem e para onde voltam
    assert ("em_construcao", "bloqueada") in TRANSICOES
    assert ("bloqueada", "em_construcao") in TRANSICOES
