# Backend (FastAPI) para produção. Contexto do build: a raiz do repositório (ver docker-compose.yml).
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY backend/requirements.txt .
RUN pip install -r requirements.txt

COPY backend/ .

# Configuração vem só das variáveis de ambiente do compose; nenhum .env entra na imagem.
# Roda sem root: se o processo for comprometido, não tem poder de administrador no container.
RUN rm -f .env && useradd --create-home --uid 10001 app && chown -R app /app
USER app

EXPOSE 8001

# --proxy-headers: usa o IP do visitante informado pelo Caddy (limite de tentativas por IP).
# forwarded-allow-ips "*" é seguro aqui porque a porta 8001 não é publicada: só o Caddy, na rede interna, chega nela.
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8001", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-server-header"]
