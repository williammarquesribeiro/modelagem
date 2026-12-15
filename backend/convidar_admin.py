"""Cria um convite de administrador direto no banco e mostra o link (E13).

Serve para o primeiro admin de uma instalação: pela tela, só um admin convida, e o cadastro público fica desligado.
Roda direto no banco, então só quem tem acesso ao servidor e ao backend/.env consegue usar. O link aparece aqui
(e não por email) porque quem roda o script já tem acesso total ao servidor. Entregue-o à pessoa por um canal seguro.
Ela cria a própria senha pelo link e configura o 2FA no primeiro acesso.

Uso (na pasta backend):
    .venv/Scripts/python convidar_admin.py email@exemplo.com "Nome da Pessoa"      (Windows)
    .venv/bin/python convidar_admin.py email@exemplo.com "Nome da Pessoa"          (Linux/macOS)
"""
import asyncio
import sys

import convites


async def convidar(email: str, nome: str) -> int:
    email = email.strip().lower()
    if "@" not in email or not nome.strip():
        print(__doc__)
        return 2
    if await convites.db.users.find_one({"email": email}, {"_id": 1}):
        print(f"Já existe um usuário com o email {email}. Para torná-lo admin, use promover_admin.py.")
        return 1
    convite, link = await convites.criar(email, nome.strip(), "admin", "convidar_admin.py")
    horas = int(convites.validade().total_seconds() // 3600)
    print(f"Convite de administrador criado para {email}. Vale por {horas} horas e funciona uma única vez:\n\n{link}\n")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(2)
    sys.exit(asyncio.run(convidar(sys.argv[1], sys.argv[2])))
