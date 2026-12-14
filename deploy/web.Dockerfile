# Frontend (React) compilado e servido pelo Caddy. Contexto do build: a raiz do repositório.

FROM node:22-alpine AS build
WORKDIR /app

COPY frontend/package.json frontend/yarn.lock ./
RUN corepack enable && yarn install --frozen-lockfile --network-timeout 600000

COPY frontend/ .

# API no mesmo domínio (/api), sem CORS. O Vite não gera script inline (a CSP script-src 'self' aceita)
# nem source maps (vite.config.mjs), então o código-fonte original não é publicado.
ENV REACT_APP_BACKEND_URL=""

# Nenhum .env local (preview, desenvolvimento) entra no build de produção.
RUN rm -f .env .env.* && yarn build

FROM caddy:2-alpine
COPY deploy/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/build /srv
