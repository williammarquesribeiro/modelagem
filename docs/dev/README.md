# Processo de desenvolvimento por etapas

Este guia é lido pelo painel em `/processo`. Ele descreve como o trabalho é dividido, aprovado e entregue.
As regras abaixo são as que o código do painel (`devpanel/`) aplica; quando algo aqui e o código divergirem, o código vence e este guia deve ser corrigido.

## Etapas

Cada etapa é um arquivo em `docs/dev/etapas/` (ex.: `E01-nome.yaml`). Ela tem objetivo, escopo (o que entra e o que não entra), critérios de aceite, riscos, tarefas, decisões, testes, documentação e histórico.

Estados, na ordem normal:

| Estado | Significado | Quem move |
|---|---|---|
| backlog | ideia ainda sem escopo | assistente |
| proposta | escopo escrito, espera aprovação | assistente |
| escopo_aprovado | dono aprovou o escopo; pode começar | **dono** (aprovação) |
| em_construcao | desenvolvimento e verificação de tarefas | assistente |
| em_teste | tarefas feitas; falta teste e documentação | assistente |
| aguardando_aprovacao | pronta; espera o dono aprovar a entrega | assistente |
| aprovada | dono aprovou a entrega | **dono** (aprovação) |

Saídas: `reprovada` (dono reprovou a entrega, com motivo), `bloqueada` (pausa com motivo e bloqueios), `cancelada` (dono, com motivo).

## Quem pode o quê

- **Dono** aprova ou reprova escopo e entrega, registra a verificação de cada tarefa, reabre tarefa, cancela etapa e marca bloqueio externo como resolvido. Só pela tela.
- **Assistente** cria e edita etapas, marca tarefas feitas, registra testes, documentação, decisões, commits e bloqueios. Não tem comando de aprovação nem de reprovação.
- Nenhuma etapa avança para `aprovada` sem a aprovação do dono na tela.

## Regras de dependência

- Dependência entre etapas é bloqueio real: uma etapa só começa quando as que ela depende estão `aprovada`.
- Bloqueio externo (`X01`, `X02`…) é algo fora do repositório (conta, acesso, decisão de terceiros). Só o dono o marca como resolvido.
- Bloqueio de uma etapa em construção usa `painel-dev bloquear`; ela volta com `painel-dev retomar` quando todos os itens estiverem resolvidos.

## Testes e verificação

- Cada funcionalidade tem teste unitário próprio, em `tests/test_<area>.py`, criado junto com a funcionalidade.
- `painel-dev testes definir <ETAPA> <arquivos…>` define quais arquivos a etapa usa; `painel-dev testes rodar <ETAPA>` roda e registra o resultado com o commit.
- Invariantes (o que não pode quebrar) são registrados com `painel-dev invariante <ETAPA> "<texto>" --teste <arquivo::teste>`. O painel recusa o registro se o teste não existir.
- `scripts/verificar.py rapido` roda a checagem rápida. `scripts/verificar.py completo` roda a suíte inteira com cobertura (piso por módulo do `devpanel`) e grava o resultado com o commit. A entrega exige a verificação completa do commit atual sem alterações pendentes nas pastas observadas.

## Arquivos que não se editam à mão

- `docs/dev/etapas/*.yaml` e `docs/dev/historico.jsonl` são escritos pelo painel, que faz a escrita atômica e registra cada mudança no histórico. Editar à mão quebra a trilha.
- Arquivos `.env` nunca são versionados (estão no `.gitignore`).

## Como rodar

```
python3 -m venv .venv-dev
.venv-dev/bin/pip install -r requirements-dev.txt
.venv-dev/bin/python painel-dev.py          # abre a interface em http://127.0.0.1:8800
.venv-dev/bin/python painel-dev.py list     # linha de comando
```

A interface escuta só em `127.0.0.1`.
