# Sistema de Modelagem de Ameaças (BMG)

Aplicação para modelagem de ameaças de projetos (análise STRIDE, diagramas e relatório em PDF).
Estrutura:

- `backend/`: API em FastAPI com MongoDB (Motor).
- `frontend/`: interface em React (Create React App + craco), gerenciada com **yarn**.
- `devpanel/` e `painel-dev.py`: painel de desenvolvimento por etapas (ver `docs/dev/README.md`).

## Pré-requisitos

- Python 3.11 ou mais novo (o projeto foi testado com 3.14).
- Node.js 18+ e **yarn 1.22.22** (`npm install -g yarn@1.22.22`, ou `corepack`).
- Docker, para o MongoDB.

## 1. Subir o MongoDB

A API espera o MongoDB em `mongodb://localhost:27017`.

Opção A: criar um container só para a sua máquina, publicado apenas em `127.0.0.1`:

```bash
docker run -d --name modelagem-mongo -p 127.0.0.1:27017:27017 -v modelagem_mongo:/data/db mongo:7
```

Opção B: se já existir o container `threat-modeling-mongo` nesta máquina, use `docker start threat-modeling-mongo`.
Atenção: esse container está publicado em todas as interfaces (`0.0.0.0`) e sem autenticação. Prefira a opção A.

## 2. Configurar as variáveis

Os arquivos reais de configuração **nunca** vão para o git (`.env` está no `.gitignore`). Os modelos estão em `backend/.env.example` e `frontend/.env.example`.

Backend (`backend/.env`):

```bash
cp backend/.env.example backend/.env
python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # cole o resultado em JWT_SECRET_KEY
```

| Variável | Local | Função |
|---|---|---|
| `MONGO_URL` | `mongodb://localhost:27017` | conexão com o MongoDB |
| `DB_NAME` | `threat_modeling_db` | nome do banco |
| `JWT_SECRET_KEY` | valor aleatório longo | assina os tokens de login. **Sem ela o backend não sobe.** |
| `CORS_ORIGINS` | `http://localhost:3000` | origens do frontend que podem chamar a API (separadas por vírgula) |

Frontend (`frontend/.env.development.local`, usado só pelo `yarn start`):

```bash
cp frontend/.env.example frontend/.env.development.local
```

| Variável | Local | Função |
|---|---|---|
| `REACT_APP_BACKEND_URL` | `http://localhost:8001` | endereço da API que o navegador chama |

O `frontend/.env` (sem `.development`) aponta para o ambiente de preview. Ele é usado pelo `yarn build`, então **não** é o que roda localmente.

## 3. Rodar o backend

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn server:app --reload --host 127.0.0.1 --port 8001
```

- API: http://127.0.0.1:8001/api
- Documentação interativa: http://127.0.0.1:8001/docs

## 4. Rodar o frontend

Em outro terminal:

```bash
cd frontend
yarn install
HOST=127.0.0.1 yarn start
```

Acesse **http://localhost:3000**.

`HOST=127.0.0.1` faz o servidor de desenvolvimento escutar só nesta máquina. Sem isso ele fica acessível pela rede local.

## 5. Painel de desenvolvimento (opcional)

```bash
python3 -m venv .venv-dev
.venv-dev/bin/pip install -r requirements-dev.txt
.venv-dev/bin/python painel-dev.py        # interface em http://127.0.0.1:8800
.venv-dev/bin/python scripts/verificar.py rapido
```

## Verificação

- Backend sem token deve responder 401 em `GET /api/projects`.
- Frontend: `yarn build` deve terminar sem erros (gera `frontend/build/`, que não é versionado).
- Painel: `.venv-dev/bin/python -m pytest -q` roda a suíte do painel.

## Produção

Não há arquivo de produção no repositório. A configuração de produção deve ser feita na plataforma de hospedagem, como variáveis de ambiente:

- Backend: `MONGO_URL` e `DB_NAME` do banco de produção; `JWT_SECRET_KEY` com um valor **novo**, nunca o de desenvolvimento; `CORS_ORIGINS` apenas com o domínio do frontend.
- Frontend: `REACT_APP_BACKEND_URL` com o endereço público da API, definido **no momento do `yarn build`** (o valor fica embutido no bundle).

Regras:

- Nunca versionar `.env` nem segredos. Se um `.env` já foi commitado, trate os segredos como comprometidos: troque-os e limpe o histórico.
- Não usar a chave `JWT_SECRET_KEY` de desenvolvimento em produção.

## Problemas comuns

- `RuntimeError: JWT_SECRET_KEY environment variable must be set`: falta a variável no `backend/.env`.
- Erro de CORS no navegador: a origem do frontend não está em `CORS_ORIGINS`.
- Frontend chamando o domínio de preview em vez do local: confira se `frontend/.env.development.local` existe e se você roda `yarn start` (não `yarn build`).
- `address already in use`: outra aplicação usa a porta (3000, 8001 ou 8800). Use `lsof -i :<porta>` ou `ss -ltnp | grep :<porta>` para ver quem é.
