"""Login não revela quais emails existem; cadastro público desligado por padrão; emails em minúsculas."""
import statistics
import time

import pyotp

from conftest import Cliente, SENHA_PADRAO


def _resposta(r):
    return r.status, r.json


def test_email_inexistente_senha_errada_e_conta_desativada_dao_a_mesma_resposta(servidor):
    existente = servidor.criar_usuario()
    desativado = servidor.criar_usuario(ativo=False)
    sem_conta = _resposta(Cliente(servidor).login("ninguem.aqui@example.com", "QualquerSenha1"))
    senha_errada = _resposta(Cliente(servidor).login(existente["email"], "SenhaErrada99"))
    conta_desativada = _resposta(Cliente(servidor).login(desativado["email"], SENHA_PADRAO))
    assert sem_conta == senha_errada == conta_desativada == (401, {"detail": "Email ou senha incorretos"})


def test_tempo_de_resposta_parecido_com_e_sem_conta(servidor):
    # Custo real do bcrypt (12), igual ao do hash fictício usado quando o email não existe.
    u = servidor.criar_usuario(rounds=12)

    def tempo(email, senha):
        t = time.perf_counter()
        Cliente(servidor).login(email, senha)
        return time.perf_counter() - t

    sem_conta = statistics.median(tempo(f"nx{i}@example.com", "QualquerSenha1") for i in range(3))
    senha_errada = statistics.median(tempo(u["email"], "SenhaErrada99") for _ in range(3))
    assert sem_conta > 0.5 * senha_errada, (sem_conta, senha_errada)


def test_falhas_do_2fa_tem_resposta_generica(servidor):
    u = servidor.criar_usuario(com_2fa=False)
    cli = Cliente(servidor)
    cli.login(u["email"])
    secret = cli.call("POST", "/auth/setup-2fa").json["secret"]
    assert cli.call("POST", "/auth/enable-2fa", {"token": pyotp.TOTP(secret).now()}).status == 200
    temp = Cliente(servidor).login(u["email"]).json["temp_token"]
    codigo_errado = Cliente(servidor).call("POST", "/auth/verify-2fa", {"email": u["email"], "token": "000000", "temp_token": temp})
    token_invalido = Cliente(servidor).call("POST", "/auth/verify-2fa", {"email": u["email"], "token": "000000", "temp_token": "lixo"})
    assert _resposta(codigo_errado) == _resposta(token_invalido) == (401, {"detail": "Código inválido ou expirado"})
    ok = Cliente(servidor)
    r = ok.call("POST", "/auth/verify-2fa", {"email": u["email"], "token": pyotp.TOTP(secret).now(), "temp_token": temp})
    assert r.status == 200 and ok.cookie() is not None


def test_cadastro_publico_desligado_por_padrao(servidor):
    assert Cliente(servidor).call("GET", "/auth/config").json["cadastro_publico"] is False
    r = Cliente(servidor).call("POST", "/auth/register", {"email": "novo@example.com", "password": SENHA_PADRAO, "name": "Novo"})
    assert r.status == 403
    assert servidor.db.users.count_documents({"email": "novo@example.com"}) == 0


def test_cadastro_publico_ligado_cria_conta_comum_com_email_minusculo(servidor_cadastro_aberto):
    s = servidor_cadastro_aberto
    assert Cliente(s).call("GET", "/auth/config").json["cadastro_publico"] is True
    # E07: o papel não faz parte do contrato do cadastro público; mandar o campo é recusado.
    com_papel = Cliente(s).call("POST", "/auth/register",
                                {"email": "Fulano.Teste@Example.COM", "password": SENHA_PADRAO, "name": "Fulano", "role": "admin"})
    assert com_papel.status == 422
    assert s.db.users.count_documents({"email": "fulano.teste@example.com"}) == 0
    r = Cliente(s).call("POST", "/auth/register",
                        {"email": "Fulano.Teste@Example.COM", "password": SENHA_PADRAO, "name": "Fulano"})
    assert r.status == 200, r
    doc = s.db.users.find_one({"email": "fulano.teste@example.com"})
    assert doc is not None and doc["role"] == "user"  # cadastro público nunca cria admin
    # Mesmo email com outra caixa é a mesma conta.
    dup = Cliente(s).call("POST", "/auth/register",
                          {"email": "FULANO.TESTE@example.com", "password": SENHA_PADRAO, "name": "Outro"})
    assert dup.status == 400
    assert Cliente(s).login("FULANO.teste@EXAMPLE.com").status == 200


def test_setup_2fa_recusado_com_2fa_ativo(servidor):
    u = servidor.criar_usuario(com_2fa=False)
    cli = Cliente(servidor)
    cli.login(u["email"])
    secret = cli.call("POST", "/auth/setup-2fa").json["secret"]
    cli.call("POST", "/auth/enable-2fa", {"token": pyotp.TOTP(secret).now()})
    assert cli.call("POST", "/auth/setup-2fa").status == 409
    # E07: desativar exige senha E código. Qualquer um errado: 400 (não derruba a sessão); na URL: não aceito.
    totp = pyotp.TOTP(secret)
    assert cli.call("POST", "/auth/disable-2fa", {"password": SENHA_PADRAO}).status == 422  # sem código
    assert cli.call("POST", "/auth/disable-2fa", {"password": "errada123", "token": totp.now()}).status == 400
    assert cli.call("POST", "/auth/disable-2fa", {"password": SENHA_PADRAO, "token": "000000"
                                                  if totp.now() != "000000" else "111111"}).status == 400
    assert cli.call("POST", f"/auth/disable-2fa?password={SENHA_PADRAO}").status == 422
    assert cli.call("POST", "/auth/disable-2fa", {"password": SENHA_PADRAO, "token": totp.now()}).status == 200
    assert servidor.db.users.find_one({"email": u["email"]})["totp_enabled"] is False
