# Sistema de Modelagem de Ameaças (BMG)

Aplicação para modelagem de ameaças de projetos (análise STRIDE, diagramas e relatório em PDF).
Estrutura:

- `backend/`: API em FastAPI com MongoDB (Motor).
- `frontend/`: interface em React com **Vite**, gerenciada com **yarn**.
- `devpanel/` e `painel-dev.py`: painel de desenvolvimento por etapas (ver `docs/dev/README.md`).

## Pré-requisitos

- Python 3.11 ou mais novo (o projeto foi testado com 3.14).
- Node.js 20.19+ (ou 22.12+) e **yarn 1.22.22** (`npm install -g yarn@1.22.22`, ou `corepack`).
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
| `ENVIRONMENT` | `development` | em `production` desliga `/docs`, `/redoc` e `/openapi.json` e liga o HSTS |
| `COOKIE_SECURE` | `false` | `false` só no desenvolvimento em http; em produção, `true` (cookie de sessão só por HTTPS) |
| `SESSAO_INATIVIDADE_MINUTOS` | `30` | minutos sem uso até a sessão expirar; ver [Fim de sessão](#fim-de-sessão) |
| `DOIS_FATORES_OBRIGATORIO` | `true` | conta sem 2FA (qualquer perfil) só consegue ativá-lo; `false` só para testes locais (produção fixa `true`). Nome antigo aceito: `ADMIN_2FA_OBRIGATORIO` |
| `CONVITE_VALIDADE_HORAS` | `48` | validade do link de convite; ver [Acesso por convite](#acesso-por-convite) |
| `IA_PROVEDOR` | `desligado` | IA da detecção do escopo; ver [Detecção do escopo por IA](#detecção-do-escopo-por-ia) |

Frontend (`frontend/.env.development.local`, usado só pelo `yarn start`):

```bash
cp frontend/.env.example frontend/.env.development.local
```

| Variável | Local | Função |
|---|---|---|
| `REACT_APP_BACKEND_URL` | `http://localhost:8001` | endereço da API que o navegador chama |

Ordem de leitura (o último vence): `.env`, `.env.local`, `.env.[modo]`, `.env.[modo].local` e, por fim, a variável do ambiente. Só variáveis com prefixo `REACT_APP_` chegam ao navegador: nunca coloque segredo nelas.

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
yarn start
```

Acesse **http://localhost:3000** (use `localhost`, não `127.0.0.1`).

A sessão fica num cookie HttpOnly gravado pela API em `localhost:8001`. O navegador só o envia quando a página também está em `localhost`; aberta por `127.0.0.1`, o login não se mantém.

O servidor de desenvolvimento (Vite) escuta só nesta máquina (`127.0.0.1:3000`, definido em `frontend/vite.config.mjs`).

## Primeiro administrador

Pela tela, só um administrador convida pessoas, e o cadastro público fica desligado. Para o primeiro admin, crie um convite direto no banco: o script mostra o link, que você entrega à pessoa por um canal seguro.

```bash
cd backend
.venv/bin/python convidar_admin.py email@exemplo.com "Nome da Pessoa"   # Windows: .venv\Scripts\python convidar_admin.py ...
```

Para tornar admin alguém que já tem conta, use `promover_admin.py email@exemplo.com`.

No primeiro login, o administrador é levado ao perfil para ativar o 2FA (Google Authenticator ou similar): sem ele, o resto do sistema fica bloqueado.

Depois de sair e entrar de novo, o botão **Usuários** aparece no topo do Dashboard e leva ao painel de administração (`/admin`): convidar, editar, desativar, enviar link de redefinição de senha e excluir usuários.

## Acesso por convite

Desde a E13, ninguém recebe senha do admin. No painel de administração, **Convidar usuário** pede email, nome e perfil (usuário ou administrador) e manda o convite por email:

- O convidado abre o link, vê o email e o perfil e cria a própria senha. O perfil é o do convite; só um admin muda depois.
- O link vale uma única vez e vence em `CONVITE_VALIDADE_HORAS` (48 por padrão). No banco fica só o hash do token.
- No primeiro acesso o convidado configura o 2FA; até lá, só o perfil funciona.
- O painel lista os convites (pendente, aceito, cancelado, vencido). **Reenviar** gera um link novo e renova o prazo; o anterior deixa de valer. **Cancelar** invalida o link.
- Convidar de novo o mesmo email cancela o convite pendente anterior. Email já cadastrado não pode ser convidado.
- Se o email não sai, o convite não fica pendente e a tela avisa.
- **O link só vai por email.** A única exceção é o laboratório (`EMAIL_MODO=arquivo`), em que o painel mostra o link para copiar. Em qualquer outro modo ele nunca aparece na tela nem na resposta da API: quem visse o link poderia aceitar o convite no lugar da pessoa e cadastrar o próprio 2FA.
- Criar, reenviar, cancelar, aceitar e tentar usar convite vencido ficam na trilha de auditoria.

## Redefinição de senha e confirmação de senha do admin

- **Link por e-mail:** o admin não define a senha de ninguém. O botão da chave, na lista de usuários, envia ao e-mail do usuário um link para ele mesmo criar a senha nova (página `/redefinir-senha`).
  - O link vale por 30 minutos e funciona uma única vez.
  - Pedir um link novo invalida o anterior.
  - Usar o link encerra as sessões abertas do usuário.
  - O token vai no fragmento da URL (`#token=`) e, no banco, só o hash dele fica guardado.
- **Envio do e-mail** (`backend/.env`):
  - `EMAIL_MODO=arquivo` (padrão no desenvolvimento) não envia nada. Cada mensagem fica em `backend/emails_enviados/`, que está fora do git; abra o `.eml` para copiar o link.
  - `EMAIL_MODO=smtp` envia pelo servidor configurado em `EMAIL_SMTP_HOST`, `EMAIL_SMTP_PORTA`, `EMAIL_SMTP_SEGURANCA` (`starttls`, `ssl` ou `nenhuma`), `EMAIL_SMTP_USUARIO`, `EMAIL_SMTP_SENHA` e `EMAIL_REMETENTE`.
  - `APP_URL_PUBLICA` é o endereço usado para montar o link.
  - Em produção, o compose usa SMTP. Falta o servidor de e-mail do banco (bloqueio externo X02 no painel de desenvolvimento).
- **Confirmação de senha do admin:** convidar ou reenviar convite, excluir, mudar papel, desativar ou reativar conta e enviar o link pedem que o admin confirme a própria senha.
  - A confirmação vale por 5 minutos, só na sessão em que foi feita.
  - Sem ela, a API responde 428 com o cabeçalho `X-Reautenticacao: necessaria`, e a tela abre o pedido de senha e repete a ação.
  - Trocar só o nome de um usuário não pede a senha.

## Controles de acesso e auditoria

- **Cadastro público:** quando ligado (`CADASTRO_PUBLICO=true`), aceita só nome, email e senha. Mandar papel (`role`) ou qualquer outro campo é recusado com 422. O papel só é escolhido pelo admin, no convite (`POST /api/admin/convites`).
- **2FA:** desativar exige a senha **e** um código válido do autenticador. Configurar o 2FA tem limite de 10 vezes por conta por hora.
- **Acessos negados:** toda resposta 403 da API vai para a trilha de auditoria como `acesso_negado`, com quem tentou e a rota. Respostas 401 em rotas protegidas viram `acesso_nao_autenticado`, no máximo um registro por IP a cada 15 minutos. A tela de auditoria tem o filtro **Só acessos negados**.
- **Listagens paginadas:** `GET /api/projects` e `GET /api/admin/users` aceitam `limite` (padrão 50, máximo 100) e `pagina`. O total vem no cabeçalho `X-Total-Count`. As contagens do dashboard vêm de `GET /api/projects/resumo`.
- **Limites de uso:** envio de diagramas, até 30 por usuário por hora. Detecção do escopo e análise têm limites próprios (ver as seções abaixo).

## Fim de sessão

- **Cookie de sessão:** o cookie não tem prazo gravado (`Max-Age`/`Expires`), então o navegador o apaga quando é fechado. O limite absoluto de 8 horas continua no próprio token, conferido pelo servidor.
- **Inatividade:** depois de `SESSAO_INATIVIDADE_MINUTOS` (padrão 30) sem nenhuma chamada à API, a sessão expira no servidor.
  - O token é revogado e a próxima chamada recebe 401. A trilha de auditoria registra `sessao_expirada_inatividade`.
  - A última atividade de cada sessão fica na coleção `sessoes_atividade` e é atualizada no máximo uma vez por minuto.
  - Toda resposta autenticada traz o cabeçalho `X-Sessao-Restante` (segundos até expirar).
  - Dois minutos antes, a tela pergunta se a pessoa quer continuar conectada. Sem resposta, volta para o login com o aviso de sessão expirada.
  - Uma chamada em andamento, como a análise com IA, conta como uso: a sessão não expira no meio dela.
- **Todas as abas:** sair, ou a sessão expirar, numa aba leva as outras abas abertas para o login. O uso numa aba também adia o aviso nas outras.
- **2FA obrigatório para todos:** com `DOIS_FATORES_OBRIGATORIO=true` (padrão), qualquer conta sem 2FA ativo só acessa `/api/auth/me`, `/api/auth/setup-2fa` e `/api/auth/enable-2fa`. As demais rotas respondem 403 com o cabeçalho `X-2FA: obrigatorio`, e a tela leva ao perfil. Assim, a senha salva no navegador não basta para entrar. Era só para admin na E10; vale para todos desde a E13, inclusive para contas que já existiam.
- **Senha salva no navegador:** o sistema não consegue impedir que o navegador salve a senha. Em computadores compartilhados, não salve.

## Detecção do escopo por IA

Na criação do projeto, o botão **Detectar escopo automaticamente** lê o texto (descrição, contexto, fluxo de dados, componentes, integrações e tipos de dados) e o diagrama anexado. Depois sugere cash-in, cash-out, fluxo de autenticação e exposição externa. Cada sugestão mostra a evidência e a origem: o trecho do texto ou o elemento do diagrama. O projeto só é criado depois que o usuário confirma ou descarta cada item. Item confirmado marca a caixa correspondente do escopo.

- **Regras locais (piso):** palavras-chave leem o texto sempre, mesmo com a IA desligada. A IA só acrescenta: nada que ela responda tira uma sugestão das regras.
- **Trecho literal:** um item que a IA tira do texto só vale se citar um trecho que existe no campo indicado. Item com trecho inventado é descartado, e a tela avisa.
- **Confiança:** texto e diagrama concordam → alta. Só uma fonte mostra → a confirmar. Nenhuma mostra → nada encontrado (nunca "não").
- **Divergência:** texto que diz "uso interno" junto com sinais de exposição aparece em destaque e também exige decisão.
- **Diagrama:** PNG, JPG, WEBP, SVG ou PDF de até 10 MB. Fica no banco (coleção `diagramas`) ligado ao projeto, e só o dono e o admin o baixam. Enviado e não usado, some em 24 horas.

Configuração no `backend/.env` (nada sai da máquina enquanto `IA_PROVEDOR` for `desligado`, o padrão):

| Variável | Valores | Função |
|---|---|---|
| `IA_PROVEDOR` | `desligado`, `bedrock`, `vertex`, `foundry`, `anthropic` | onde o Claude roda. Use a nuvem que o banco já contrata (decisão D01 da E04) |
| `IA_MODELO` | padrão `claude-opus-5-5` (no Bedrock, `anthropic.claude-opus-5-5`) | modelo usado |
| `IA_ESFORCO` | `low`, `medium` (padrão), `high` | profundidade da análise; mais alto custa mais e demora mais |
| `IA_TIMEOUT_SEGUNDOS` | padrão `120` | tempo máximo por chamada |
| `IA_TENTATIVAS` | padrão `3` | tentativas por chamada, contando a primeira, quando a falha é passageira (429, 5xx/529, tempo esgotado, rede); `1` desliga a repetição |
| `IA_ESPERA_BASE_SEGUNDOS`, `IA_ESPERA_MAX_SEGUNDOS` | padrão `2` e `30` | espera antes de repetir: dobra a cada tentativa até o teto, com metade aleatória; respeita o `Retry-After` do provedor |
| `DETECCAO_LIMITE_POR_HORA` | padrão `30` | detecções por usuário por hora (cada uma faz até 2 chamadas ao modelo) |
| `AWS_REGION` | ex.: `us-east-1` | Bedrock. Credenciais AWS do ambiente; instale `pip install "anthropic[bedrock]"` |
| `VERTEX_PROJECT_ID`, `VERTEX_REGION` | projeto GCP; região padrão `global` | Vertex. Credenciais do `gcloud auth application-default login`; instale `pip install "anthropic[vertex]"` |
| `FOUNDRY_RESOURCE`, `ANTHROPIC_FOUNDRY_API_KEY` | recurso e chave do Azure | Microsoft Foundry |
| `ANTHROPIC_API_KEY` | chave da Anthropic | API direta (só se o compliance liberar esse fornecedor) |

Se a IA estiver desligada, fora do ar ou recusar o conteúdo, a detecção segue só com as regras e a tela avisa. Quando falta a credencial, a credencial é recusada ou a conta está sem créditos, o aviso diz o que configurar (por exemplo, `ANTHROPIC_API_KEY` no `backend/.env`). A criação do projeto nunca depende da IA. Cada detecção fica na trilha de auditoria (`escopo_detectado`), com o provedor, o modelo e a versão do prompt (`deteccao-v1`).

## Análise de ameaças com IA (agente)

O botão **Iniciar Análise** (depois, **Gerar nova análise**) roda o motor de regras e, com a IA ligada, o agente.

- **O que o agente faz:** aplica STRIDE a cada componente e a cada fluxo. Usa o projeto, o escopo confirmado na criação e o diagrama. Cada ameaça indica o elemento atingido, a evidência e o mapeamento para OWASP Top 10 2021 e MITRE ATT&CK. O agente também preenche as 7 etapas do PASTA, os controles, o plano de ação e a recomendação de pentest.
- **Catálogo fechado:** a resposta só aceita IDs de OWASP e MITRE do catálogo local (`backend/catalogo.py`), e o backend confere de novo. O que não confere é descartado, e a tela avisa. Para aceitar outra técnica do MITRE, acrescente o ID e o nome oficial no catálogo.
- **Regras como piso:** se o agente não cobrir uma categoria STRIDE, um risco OWASP, uma tática MITRE, um tipo de controle ou um framework do plano que as regras exigem, o item das regras entra na análise. O risco geral nunca fica abaixo do calculado pelas regras. Cada item mostra a origem: **Agente** ou **Regras**.
- **Rascunho e aprovação:** a análise nasce como rascunho. O analista remove o que o agente sugeriu e não procede (itens das regras não saem), ajusta o resumo e as recomendações e aprova. O PDF só é gerado depois da aprovação e informa quem gerou, quem aprovou e a origem de cada item. Para revisar de novo uma análise aprovada, gera-se outra; a anterior vai para o histórico (coleção `analises_historico`).
- **Rastreabilidade:** o que o agente recebeu fica na coleção `analises_entradas`, com uma assinatura SHA-256 das entradas. A trilha de auditoria registra `analise_gerada` (modo, modelo, versão do prompt `analise-v1`), `analise_item_removido`, `analise_editada` e `analise_aprovada`.
- **Sem IA:** com a IA desligada, fora do ar ou recusando o conteúdo, a análise vem só das regras e a tela avisa. Ela também passa pela aprovação.
- **Em segundo plano (E16):** o pedido de análise responde `202` na hora e a análise segue no backend; a tela acompanha pelo status do projeto (`analyzing`, depois `completed` ou `failed`) e avisa quando termina, mesmo que o usuário tenha saído e voltado. Um segundo pedido no mesmo projeto durante a análise recebe `409` e não conta no limite por hora. Se a análise falhar, o projeto fica `failed` com o motivo em `analise_erro`. Se o backend reiniciar no meio de uma análise, na subida o projeto passa de `analyzing` para `failed` ("o servidor reiniciou") e pode ser analisado de novo. Isso supõe uma instância do backend por banco.

| Variável | Padrão | Função |
|---|---|---|
| `IA_ESFORCO_ANALISE` | `high` | profundidade da análise (`low`, `medium`, `high`); a detecção do escopo usa `IA_ESFORCO` |
| `ANALISE_LIMITE_POR_HORA` | `20` | análises por usuário por hora |

### Avaliação da qualidade da IA (E17)

Antes e depois de mudar prompt, modelo, esforço ou o contexto do ambiente, rode a bateria de cenários fictícios em `backend/evals/` (`.venv/Scripts/python -m evals.rodar --confirmar-custo`, na pasta `backend`). Ela mede a cobertura de escopo, STRIDE, OWASP e MITRE do agente e a aderência ao contexto do ambiente, e compara execuções. A bateria chama a IA de verdade, por isso fica fora dos testes e do CI. Como rodar, quanto custa e como ler o relatório: [backend/evals/README.md](backend/evals/README.md).

## 5. Painel de desenvolvimento (opcional)

```bash
python3 -m venv .venv-dev
.venv-dev/bin/pip install -r requirements-dev.txt
.venv-dev/bin/python painel-dev.py        # interface em http://127.0.0.1:8800
.venv-dev/bin/python scripts/verificar.py rapido
```

## Verificação

- Backend sem sessão deve responder 401 em `GET /api/projects`.
- Backend: `cd backend && .venv/bin/python -m pytest` roda os testes de segurança de ponta a ponta (precisa do MongoDB local; usa um banco de teste descartável). Instale antes com `.venv/bin/pip install -r requirements-dev.txt`.
- Frontend: `yarn build` deve terminar sem erros (gera `frontend/build/`, que não é versionado).
- Painel: `.venv-dev/bin/python -m pytest -q` roda a suíte do painel.

## Produção

A pasta `deploy/` sobe o sistema completo com Docker: **Caddy** (HTTPS automático com Let's Encrypt, frontend compilado e proxy de `/api`), **backend** sem root e **MongoDB com autenticação**. Só o Caddy publica portas (80 e 443); backend e banco ficam numa rede interna.

```bash
cd deploy
cp .env.example .env        # preencha domínio, email, JWT_SECRET_KEY e as senhas do Mongo
docker compose up -d --build
docker compose exec backend python convidar_admin.py email@exemplo.com "Nome"   # convite do primeiro admin
```

Antes de subir:

- O DNS do domínio deve apontar para o servidor, com as portas 80 e 443 abertas.
- Gere a `JWT_SECRET_KEY` e as senhas **novas** com `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`.

O que a configuração já faz:

- Frontend e API no mesmo domínio (`/api`): sem CORS, e o cookie de sessão fica `Secure` e `SameSite=Strict`.
- Cabeçalhos de segurança: HSTS, CSP, `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy` e `Permissions-Policy`.
- A CSP só permite scripts do próprio site. Os scripts de terceiros do `frontend/public/index.html` (Emergent, gravador `rrweb`, PostHog) ficam bloqueados em produção.
- `/docs` desligado (`ENVIRONMENT=production`); erros internos só no log, com mensagem genérica para o cliente.
- O MongoDB cria na primeira subida um usuário da aplicação que só lê e escreve no banco dela.
- O limite de tentativas usa o IP real do visitante (o Caddy repassa, e o visitante não consegue forjar).

Regras:

- Nunca versionar `.env` nem segredos (`deploy/.env` já está no `.gitignore`). Se um `.env` já foi commitado, trate os segredos como comprometidos: troque-os e limpe o histórico.
- Não usar a chave `JWT_SECRET_KEY` de desenvolvimento em produção.
- O limite de tentativas fica na memória do backend: vale para **uma** instância. Para várias, troque por Redis.
- Nunca expor o painel de desenvolvimento (porta 8800): ele não tem login.

## Problemas comuns

- `RuntimeError: JWT_SECRET_KEY environment variable must be set`: falta a variável no `backend/.env`.
- Erro de CORS no navegador: a origem do frontend não está em `CORS_ORIGINS`.
- Frontend chamando o domínio de preview em vez do local: confira se `frontend/.env.development.local` existe e se você roda `yarn start` (não `yarn build`).
- `address already in use`: outra aplicação usa a porta (3000, 8001 ou 8800). Use `lsof -i :<porta>` ou `ss -ltnp | grep :<porta>` para ver quem é.
