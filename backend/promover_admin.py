"""Promove um usuário já cadastrado a administrador.

Serve para criar o primeiro admin: pela tela, só um admin consegue dar a função de admin a alguém.
Roda direto no banco, então só quem tem acesso ao servidor e ao backend/.env consegue usar.

Uso (na pasta backend):
    .venv/Scripts/python promover_admin.py email@exemplo.com      (Windows)
    .venv/bin/python promover_admin.py email@exemplo.com          (Linux/macOS)
"""
import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv(Path(__file__).parent / ".env")


async def promover(email: str) -> int:
    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    try:
        db = client[os.environ["DB_NAME"]]
        result = await db.users.update_one({"email": email}, {"$set": {"role": "admin", "is_active": True}})
        if result.matched_count == 0:
            print(f"Nenhum usuário com o email {email}. Cadastre-o pela tela antes.")
            return 1
        print(f"{email} agora é administrador. Saia e entre de novo para o painel aparecer.")
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(asyncio.run(promover(sys.argv[1].strip())))
