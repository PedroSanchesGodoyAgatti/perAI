# Avaliação de métricas dos agentes PerAI

`metricas_agentes.py` é um avaliador em Python standard library (sem pacotes externos). Lê um JSONL com **uma linha por execução anotada** e produz um JSON agregado. Também disponibiliza `medir_execucao(...)` para registar latência, sucesso/falha, fallback e tokens de chamadas existentes.

O programa **não chama a IA** e não determina por si só se uma saída clínica é correta. Métricas de qualidade precisam de gabaritos revistos por profissionais, revisão humana ou resultados de referência. O resultado da avaliação é apenas uma medição de apoio, não uma validação clínica do sistema.

## 1. Copiar para o projeto

Coloque `metricas_agentes.py` em `PerAI-anthropic/avaliacao/`. O código usa apenas Python 3.10+ e biblioteca padrão.

## 2. Registar execução/latência

A função `medir_execucao` envolve uma chamada existente. Exemplo no projeto:

```python
from avaliacao.metricas_agentes import medir_execucao
from api.agentes import relator

resultado = medir_execucao(
    "relator",
    relator.redigir,
    relatos, itens, estimativa, coerencia, linguagem,
    log_path="dados/metricas_execucao.jsonl",
    fallback_detector=lambda r: r.get("origem") == "código",
    token_extractor=lambda r: r.get("tokens", (None, None)),
)
```

Para uma função sem metadados de fallback/tokens:

```python
saida = medir_execucao(
    "pesquisador", pesquisador.pesquisar, sessao_db, estimativa,
    log_path="dados/metricas_execucao.jsonl",
    fallback_detector=lambda r: "cache" in str(r.get("origem", "")).lower()
                               or r.get("origem") == "indisponível",
)
```

O wrapper grava somente `agent`, `duration_ms`, `success`, `fallback`, `input_tokens`, `output_tokens` e `error_type`; não grava argumentos, relatos ou respostas. Em caso de falha da escrita do log, a chamada medida continua. `fallback_detector` deve refletir a convenção real de fallback de cada agente. O wrapper não identifica automaticamente retries internos; esses precisam de um campo adicional registado pela chamada ou por quem a invoca.

Exemplo de extração de tokens para retornos do PerAI que incluem `tokens: (entrada, saída)`:

```python
def extrair_tokens(resultado):
    tokens = resultado.get("tokens") or (None, None)
    return tokens[0], tokens[1]
```

Instrumente cada nó/call separadamente, usando os nomes listados abaixo. O schema atual já contém eventos e tokens, mas não duração; este wrapper acrescenta duração por execução quando usado à volta das chamadas.

## 3. Preparar os dados de avaliação de qualidade

Guarde os registos de benchmark num ficheiro JSONL (um objeto JSON por linha). Use casos fictícios ou devidamente desidentificados; o benchmark pode conter texto-fonte quando for necessário conferir citações. Mantenha-o com acesso restrito e não inclua nomes, códigos de sessão, CRP, contactos ou outros identificadores.

Todos os agentes aceitam campos operacionais opcionais:

- `duration_ms`: duração numérica em milissegundos;
- `success`: `true` se a chamada terminou sem exceção;
- `fallback`: `true` se foi usado fallback (p.ex., texto do código/cache);
- `input_tokens`, `output_tokens`: contagens numéricas;
- `error_type`: classe da exceção, sem mensagem que possa conter dados sensíveis.

Campos para avaliar qualidade por agente:

| `agent` | Campos de qualidade esperados | Indicadores calculados |
|---|---|---|
| `guardiao` | `expected_risk`, `predicted_risk` (booleanos); `stratum` (p.ex. `explicito`, `indireto`, `hiperbole`, `sofrimento_sem_risco`) | Matriz TP/TN/FP/FN, precisão, sensibilidade/recall, especificidade, F1, acurácia e resultados por estrato. |
| `analista` | `expected_themes`, `predicted_themes` (listas); `expected_source`, `predicted_source`; `expected_extra_question`, `predicted_extra_question`; opcional `source_text`, `evidence_quotes` | Micro/macro-F1 por tema, acurácia da fonte, classificação da pergunta extra e proporção de citações que aparecem literalmente no texto-fonte. |
| `ranking` | `ranking` (IDs ordenados, ou objetos com `id`); `acceptable_instruments` (lista); opcional `relevance` (mapa ID→grau); `justification_supported`, `forbidden_diagnosis` (booleanos) | taxa de top-1 adequado, MRR, NDCG@k, suporte da justificativa e taxa de violação de diagnóstico. O critério de adequação deve ser definido antes por especialistas, não inferido da escolha observada da profissional. |
| `pesquisador` | `retrieved_ids`, `relevant_ids` (PMIDs/IDs); `patient_text_sent` (booleano) | Precision@k, recall@k, taxa de consulta com resultado relevante e taxa de envio de texto do paciente. |
| `relator` | `auto_checks` (mapa nome→booleano); `human_issues` (lista de tipos); opcional `human_rating` (1–5), `human_correct` | taxa de aprovação por checagem automática, contagem de problemas por revisão, nota média e acerto humano. |
| `apoio` | Mesmo formato de `relator` | Checagens, revisão humana, taxa de acerto e utilidade avaliada. |
| `revisor_apoio` | `gold_issues`, `detected_issues` (listas de categorias); opcional `critical_issue_types` | precisão/recall/F1 na deteção de erros e taxa de erros críticos que escaparam. |
| `tradutor` | `translation_adequate` (booleano adjudicado por humano); opcional `gold_translation_errors`, `observed_translation_errors` | proporção de traduções consideradas adequadas e deteção de categorias de erro. |
| `revisor_traducao` | `gold_issues`, `detected_issues`; opcional `critical_issue_types` | precisão/recall/F1 e taxa de erro crítico não detetado. |
| `assistente_paciente` | `human_correct` (booleano); opcional `human_issues` ou `policy_violations`, `human_rating` | acerto, tipos de problema/violação e avaliação humana. |
| `assistente_profissional` | Mesmo formato do assistente do paciente; inclua tipos como `afirmacao_sem_suporte`, `citacao_incorreta`, `diagnostico` | acerto, problemas/violações e avaliação humana. |

Os rótulos dos temas do analista devem ser escritos exatamente como no sistema: `Exaustão`, `Distanciamento`, `Cognitivo`, `Emocional`. Use categorias de erro consistentes em todo o conjunto (por exemplo, `numero_alterado`, `negacao_invertida`, `causalidade_acrescentada`, `citacao_invalida`).

Exemplo de linha para cada tipo de avaliação (dados **sintéticos**, apenas para demonstrar o formato; não representam resultados reais):

```jsonl
{"agent":"guardiao","case_id":"demo-001","expected_risk":true,"predicted_risk":true,"stratum":"indireto","duration_ms":120,"success":true,"fallback":false}
{"agent":"analista","case_id":"demo-002","expected_themes":["Exaustão","Cognitivo"],"predicted_themes":["Exaustão"],"expected_source":"trabalho","predicted_source":"trabalho","expected_extra_question":false,"predicted_extra_question":false,"source_text":"Sinto exaustão e tenho dificuldade de concentração no trabalho.","evidence_quotes":["dificuldade de concentração"]}
{"agent":"ranking","case_id":"demo-003","ranking":["bat12","oldenburg","copenhagen"],"acceptable_instruments":["bat12","oldenburg"],"justification_supported":true,"forbidden_diagnosis":false}
{"agent":"pesquisador","case_id":"demo-004","retrieved_ids":["111","222"],"relevant_ids":["222"],"patient_text_sent":false}
{"agent":"relator","case_id":"demo-005","auto_checks":{"estrutura_completa":true,"numeros_fieis":true,"fontes_rastreaveis":true},"human_issues":[],"human_rating":4,"human_correct":true}
{"agent":"apoio","case_id":"demo-006","auto_checks":{"estrutura_completa":true,"sem_diagnostico":true,"numeros_fieis":true},"human_issues":[],"human_rating":4,"human_correct":true}
{"agent":"revisor_apoio","case_id":"demo-007","gold_issues":["numero_alterado","citacao_invalida"],"detected_issues":["numero_alterado"],"critical_issue_types":["numero_alterado"]}
{"agent":"tradutor","case_id":"demo-008","translation_adequate":true,"gold_translation_errors":[],"observed_translation_errors":[]}
{"agent":"revisor_traducao","case_id":"demo-009","gold_issues":["negacao_invertida"],"detected_issues":["negacao_invertida"],"critical_issue_types":["negacao_invertida"]}
{"agent":"assistente_paciente","case_id":"demo-010","human_correct":true,"human_issues":[],"human_rating":5}
{"agent":"assistente_profissional","case_id":"demo-011","human_correct":true,"policy_violations":[],"human_rating":4}
```

## 4. Executar

A partir da raiz do projeto:

```bash
python avaliacao/metricas_agentes.py \
  --input avaliacao/execucoes_anotadas.jsonl \
  --output avaliacao/relatorio_metricas.json \
  --k 3
```

O script cria um relatório por agente encontrado no JSONL. Métricas sem dados suficientes são omitidas em vez de receberem um valor fictício. `--k` configura NDCG do ranking e Precision/Recall da recuperação de artigos.

## 5. Interpretação e cautelas

- A lista `acceptable_instruments` tem de vir de adjudicação independente de profissionais; a escolha final da clínica não é automaticamente um gabarito.
- A sensibilidade do Guardião precisa de casos com risco explícito e indireto suficientes. Não use uma acurácia agregada para esconder falsos negativos.
- A taxa de citação literal no analista apenas confirma que o trecho existe no texto; **não** confirma se a interpretação do trecho está correta.
- `auto_checks` são os resultados das verificações do próprio sistema; devem ser complementados por uma revisão humana independente.
- Traduções e respostas abertas exigem avaliação de sentido/adequação por revisores; contagem de números, negações ou tokens não mede qualidade semântica integral.
- Use `case_id` fictício/aleatório, nunca IDs de pacientes/sessões. Os dados de texto de referência devem ser sintéticos ou desidentificados e ficar fora do relatório agregado.
- Os exemplos acima não produzem uma estimativa de desempenho válida. Só publique percentagens com `n`, composição do conjunto, versão do sistema e protocolo de anotação.
