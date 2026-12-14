# Frontend (React) compilado e servido pelo Caddy. Contexto do build: a raiz do repositório.

FROM node:20-alpine AS build
WORKDIR /app

COPY frontend/package.json frontend/yarn.lock ./
RUN corepack enable && yarn install --frozen-lockfile --network-timeout 600000

COPY frontend/ .

# API no mesmo domínio (/api), sem CORS. INLINE_RUNTIME_CHUNK=false tira o script inline do index.html,
# que a CSP (script-src 'self') bloquearia. GENERATE_SOURCEMAP=false não publica o código-fonte original.
ENV REACT_APP_BACKEND_URL="" \
    INLINE_RUNTIME_CHUNK=false \
    GENERATE_SOURCEMAP=false \
    REACT_APP_ENABLE_VISUAL_EDITS=false \
    ENABLE_HEALTH_CHECK=false

# Nenhum .env local (preview, desenvolvimento) entra no build de produção.
RUN rm -f .env .env.* && yarn build

FROM caddy:2-alpine
COPY deploy/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/build /srv
