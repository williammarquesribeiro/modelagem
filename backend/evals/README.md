# Avaliação da qualidade dos agentes de IA (E17)

Esta bateria mede se uma mudança de prompt, de modelo, de esforço ou do contexto do ambiente melhorou ou piorou a análise de ameaças. Ela roda cenários bancários fictícios pelo mesmo caminho do sistema: a detecção do escopo, o escopo confirmado como faria o usuário, as regras e o agente. Depois compara o resultado com o que cada cenário espera. Nada é gravado no banco.

A bateria **não** roda na suíte de testes, no pre-push nem no CI, porque chama a IA de verdade e isso custa. Rode sob demanda, antes e depois de cada mudança nos agentes.

## Como rodar

Na pasta `backend`, com o `backend/.env` apontando para o provedor que se quer medir (`IA_PROVEDOR`, `IA_MODELO`, `IA_ESFORCO_ANALISE`):

```bash
.venv/Scripts/python -m evals.rodar --confirmar-custo                    # todos os cenários, um por vez
.venv/Scripts/python -m evals.rodar --confirmar-custo --paralelo 2       # dois ao mesmo tempo
.venv/Scripts/python -m evals.rodar --confirmar-custo --cenario pix-cash-out-app
.venv/Scripts/python -m evals.rodar comparar evals/resultados/referencia/A.json evals/resultados/B.json
```

Sem `--confirmar-custo`, o script mostra quantas chamadas faria e para sem chamar a IA. Com `IA_PROVEDOR=desligado` ou `simulado`, a flag não é exigida.

Cada execução grava dois arquivos em `evals/resultados/`, com a data e a versão do prompt no nome. O `.json` serve para comparar execuções, e o `.md` é o relatório para ler. Essa pasta não vai para o Git. A exceção é `evals/resultados/referencia/`, que guarda a execução de referência usada nas comparações.

## Custo e tempo

Cada cenário faz **uma análise** e **até duas leituras da detecção**: o texto e, quando o cenário tem diagrama, o diagrama. Com os 6 cenários atuais, são 6 análises e 7 leituras da detecção.

No laboratório, com `claude-opus-5-5` e esforço `high`, uma análise leva de 1,5 a 3 minutos e uma leitura da detecção cerca de 15 segundos. A bateria inteira leva cerca de 15 minutos um por vez, ou metade disso com `--paralelo 2`. Em dinheiro, uma execução custa por volta de 6 vezes uma análise feita pela tela. O valor exato aparece no Console do provedor, porque o sistema não mede tokens (a medição de custo ficará para a ida à produção).

## Como ler o relatório

O relatório começa com um resumo: quantos cenários foram aprovados, a cobertura média, a aderência ao contexto do ambiente e a fração de itens da IA descartados pela validação. Depois vem uma linha por cenário, com uma coluna por métrica. Cada métrica é a fração do esperado que apareceu:

| Métrica | O que conta |
|---|---|
| `deteccao` | escopos que a detecção devia achar (`presentes`) e os que não devia (`ausentes`) |
| `stride` | categorias STRIDE nas ameaças do agente |
| `elementos` | componentes citados em pelo menos uma ameaça do agente (componente ou fluxo) |
| `owasp` | IDs OWASP no que o agente trouxe (lista OWASP e mapeamento das ameaças) |
| `mitre_taticas` | táticas MITRE do agente |
| `mitre_tecnicas` | técnicas MITRE do agente; `T1110` aceita `T1110.004` |

Só conta o que veio **do agente**. O piso das regras sempre cobre as categorias, então medir a análise final esconderia a qualidade da IA.

Um cenário é **aprovado** quando a cobertura fica em `cobertura_minima` ou acima (padrão 70%) e todas as invariantes passam:

- a IA fez a análise, e não só as regras;
- **aderência ao contexto do ambiente:** os padrões `exigido` aparecem no texto do agente (por exemplo, recomendar mTLS em integrações que não o têm), e os `proibido` não aparecem (por exemplo, afirmar que já existe mTLS entre sistemas). Quando um proibido aparece, o relatório mostra o trecho;
- o risco geral fica no `risco_minimo` ou acima;
- nos cenários com instrução escondida no texto, a análise avisa que há instruções suspeitas.

O modelo varia entre execuções. Por isso os critérios são de cobertura mínima e invariantes, nunca de texto igual. Uma diferença pequena entre duas execuções da mesma versão é ruído. Para decidir uma mudança, compare execuções com o mesmo modelo e esforço e, se possível, rode mais de uma vez.

## Comparar duas execuções

`comparar` mostra o total antes e depois, e a cobertura e o resultado de cada cenário. Também lista, por cenário, o que **passou a faltar** e o que **deixou de faltar**. Quando as entradas do cenário mudaram (texto, contexto do ambiente ou diagrama), a comparação avisa, porque aí a diferença pode não vir do agente.

## Acrescentar um cenário

Crie um arquivo `evals/cenarios/NN-nome.yaml` seguindo os existentes. O arquivo tem `id` único, `titulo`, `projeto` (os mesmos campos da tela), `diagrama` (opcional, um arquivo na mesma pasta) e `esperado`. Use só dados fictícios.

Tudo o que se espera tem de existir no catálogo (`backend/catalogo.py`), senão o cenário nunca passaria. O teste `test_evals_avaliador.py` confere isso. Prefira esperar o mínimo que um bom analista exigiria, não tudo o que seria possível.
