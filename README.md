# PerAI

**Escuta e triagem de burnout antes da consulta.**

Apoio à pré-consulta de psicologia para o **burnout ocupacional**. Depois da primeira consulta, a profissional passa a ferramenta ao paciente, por link ou no aparelho da clínica. O paciente conta, com as próprias palavras, como o trabalho tem afetado sua saúde. Agentes de IA leem o relato e **sugerem, com justificativa, qual de três questionários completos e validados aplicar**. A profissional escolhe, o paciente responde na mesma tela, e os agentes preparam um **resumo de pré-consulta** (no formato da Resolução CFP 06/2019) e uma **análise de apoio** com literatura científica.

**Todas as decisões críticas são da profissional.** As IAs sugerem e explicam; nunca escolhem, nunca diagnosticam e nunca escrevem a conclusão.

![Python](https://img.shields.io/badge/Python-3.11--3.13-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C)
![MCP](https://img.shields.io/badge/MCP-servidor%20e%20cliente-6E56CF)
![Ollama](https://img.shields.io/badge/vers%C3%A3o-Ollama%20(local)-000000)
![Claude](https://img.shields.io/badge/vers%C3%A3o-API%20da%20Anthropic-D97757)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)

> **Ferramenta de apoio a profissionais de psicologia. Não é diagnóstico e não substitui a avaliação da profissional.** Os questionários são instrumentos de triagem. A IA pode errar: tudo o que ela escreve passa por checagens automáticas e deve ser lido com olhar crítico.

Projeto da Residência IA (PUC-Campinas/Eldorado), feito em parceria pelo grupo **PerAI**. Todos os dados dos exemplos são fictícios.

| Sugestão de questionários (profissional) | Paciente, no celular |
|---|---|
| ![Ranking de questionários](docs/img/07-ranking.png) | ![Questionário no celular](docs/img/08-paciente-questionario.png) |
| Ordem por regras, aspectos que pesaram e trechos do relato. A escolha é da profissional. | Uma pergunta por tela, alvos grandes, sem resultados para o paciente |

Mais telas em [`docs/capturas.md`](docs/capturas.md).

## Duas versões, nunca juntas

| | **Versão Ollama** | **Versão Anthropic** |
|---|---|---|
| Onde a IA roda | No computador da clínica (modelo local, `qwen2.5:7b` por padrão) | API da Anthropic (Claude), fora do Brasil |
| O relato sai do computador? | **Não** | **Sim**: o termo de consentimento da clínica informa o paciente |
| Pacote | `PerAI-ollama.zip` | `PerAI-anthropic.zip` |
| Dependências | `requirements-ollama.txt` | `requirements-anthropic.txt` |

Cada pacote leva **só o módulo do seu provedor** e grava o provedor em `api/versao.py`: mesmo que alguém mude o `.env`, o outro provedor não existe no pacote. **Não há troca automática entre eles.** Se a IA falhar, o sistema usa os textos padrão do código (regras, modelos de texto e trechos da literatura) e diz isso na tela.

**Este repositório publica a versão Anthropic.** A versão Ollama (local, sem envio do relato para fora) é distribuída em pacote separado, com o mesmo código e apenas o provedor trocado — não há troca automática entre elas.

## Como funciona

```
Profissional ──(link de uso único ou tablet da clínica)──▶ Paciente
                                                            │ 1. Conta com suas palavras (texto ou voz, apagável antes de enviar)
                                                            ▼
                       Guardião (risco) ─▶ Analista (+ RAG e léxico regional) ─▶ até 2 perguntas no total
                                                            │
                                                            ▼
             Ranking por regras dos 3 questionários + justificativa escrita pela IA (em segundo plano)
                                                            │
Profissional escolhe ◀──────── tempo real (WebSocket) ──────┘   Paciente espera nesta tela (etapa 2)
        │
        ▼
Paciente responde ao questionário completo ─▶ mensagem de conclusão (sem escores)
        │
        ▼
Grafo de agentes (LangGraph): relator ─▶ pesquisador (PubMed) ─▶ apoio ⇄ revisor ─▶ tradutor ⇄ revisor de tradução
        │
        ▼
Resumo de pré-consulta (CFP 06/2019) + Análise de apoio + Conclusão escrita só pela profissional
```

### Os três questionários (versões completas, pontuação oficial)

| Instrumento | Itens | O que o diferencia | Quando tende a ser sugerido |
|---|---|---|---|
| **Burnout Assessment Tool, versão de 12 itens** | 12 (1 a 5) | Mede exaustão, distanciamento mental e **prejuízo cognitivo e emocional** | Relato com falhas de memória ou foco, irritação, choro, perda de controle emocional |
| **Copenhagen Burnout Inventory** | 19 (0 a 100) | **Separa a fonte do cansaço**: vida em geral, trabalho e atendimento a pessoas | Relato em que o cansaço vem do atendimento a clientes, pacientes ou alunos, ou da vida como um todo |
| **Oldenburg Burnout Inventory** | 16 (1 a 4) | Exaustão e **desengajamento**, com frases positivas e negativas | Relato de perda de sentido, trabalho no automático, distanciamento da tarefa |

Os nomes nunca são abreviados na interface nem nos documentos. A escala "não se aplica" do Copenhagen Burnout Inventory (para quem não atende pessoas) é perguntada antes desses itens.

### Por que um ranking por regras, e não uma rede neural

A ordem dos questionários vem de **pesos explícitos e auditáveis** sobre o que o analista encontrou no relato (força de cada tema e fonte do cansaço). Cada ponto mostra o aspecto que pesou e o trecho do relato que o sustenta. A rede neural da versão anterior foi descartada por questões de ética e de metodologia: uma decisão que orienta a escolha de um instrumento psicológico precisa ser explicável. A IA só escreve a justificativa em linguagem natural, a partir dos mesmos aspectos.

### Guardião (risco) bem calibrado

- Frases explícitas de risco interrompem o fluxo e mostram ao paciente o **CVV (188)** e o **SAMU (192)**; a profissional recebe um alerta imediato.
- Hipérboles comuns ("morta de cansada", "quero sumir do plantão", "esse chefe me mata") são retiradas antes da busca de risco: contam como **intensidade**, nunca como risco.
- Casos ambíguos vão ao analista quando há IA; sem IA, o Guardião interrompe por precaução.
- Gírias, regionalismos, palavrões e ofensas são aceitos como linguagem do paciente. Respostas sem sentido ou fora do assunto recebem uma nova pergunta, sem julgamento.

### Os agentes

| Agente | Papel |
|---|---|
| Guardião | Risco (regras calibradas + analista nos casos ambíguos) |
| Analista | Temas, fonte do cansaço, trechos literais do relato, necessidade de pergunta extra |
| Relator | Resumo de pré-consulta no formato da Resolução CFP 06/2019 |
| Pesquisador | Busca no PubMed (só termos fixos saem do computador, nunca o relato) |
| Apoio + revisor | Análise de apoio com literatura; o revisor confere números e citações |
| Tradutor + revisor de tradução | Traduz títulos e resumos do PubMed (agente tradutor, sem serviço de tradução externo) |
| Assistente do paciente | Tira dúvidas simples sobre a ferramenta; não interpreta respostas |
| Assistente da profissional | Conhece o caso e a literatura do sistema; sugere e explica, não diagnostica |

O RAG (NumPy, com `sentence-transformers` ou TF-IDF) indexa as expressões dos itens, as normas e a literatura em `conhecimento/`. As ferramentas dos agentes também são expostas por um servidor **MCP**.

### Régua e métricas

- **Burnout Assessment Tool:** régua com as cores oficiais do semáforo do manual (zona verde, laranja e vermelha), sempre com o nome da zona escrito, o marcador do paciente, textura e claridades bem diferentes; aviso de que os cortes são europeus e provisórios.
- **Copenhagen e Oldenburg:** sem régua, porque não têm cortes oficiais (só convenções de pesquisa). Só barras por dimensão, em tons pastel com borda escura.
- **Análise de apoio (IA):** escores e referência, relato × respostas por dimensão, de onde vem o cansaço, como a pessoa respondeu (pontas da escala, sequências, respostas todas iguais), por que este questionário, pontos e perguntas para a consulta, literatura, evolução entre aplicações e como a análise foi feita. Números e métricas são calculados pelo código, não pela IA.
- **Resumo CFP 06/2019:** estrutura inalterada.
- Gírias e regionalismos são reconhecidos para entender o relato, mas não são relatados; palavrões e expressões de raiva aparecem como expressão de sentimento.

## Acessibilidade e design

O projeto foi desenhado para ser usado por qualquer pessoa, inclusive com daltonismo, baixa visão ou leitor de tela.

- **Cores seguras para daltonismo**: paleta azul × laranja baseada em Okabe-Ito; nenhuma informação depende só da cor: todo estado tem **ícone e texto**. Contraste WCAG 2.2 AA ou maior.
- Temas **claro, escuro e alto contraste**; quatro tamanhos de letra (menu "Ajustes").
- Fontes **Atkinson Hyperlegible** (texto) e **Lexend** (títulos), pensadas para legibilidade.
- Alvos de toque de 44 a 56 px, foco visível, links para pular conteúdo, foco levado ao título a cada tela, avisos com `aria-live`, respeito a "reduzir movimento".
- Funções separadas: o paciente **nunca vê escores nem o ranking**; a profissional tem painel com menu lateral.
- No celular, o botão de ajuda vira uma barra no rodapé e nunca cobre o texto.
- Mascote: robô em forma de balão de conversa, sem animais, com estados (neutro, ouvindo, pensando, aguardando). É provisório até o conceito final do grupo.

## Segurança

- Senha da profissional guardada como hash **scrypt**; sessão em cookie `httpOnly`, com só o hash do token no banco; bloqueio após 5 erros em 5 minutos.
- Link do paciente de **uso único**, com validade (padrão 24 horas) e preso ao primeiro aparelho que o abrir. As respostas do questionário ficam salvas a cada item: se a aba fechar, a profissional gera um novo link e o paciente continua de onde parou.
- Sincronização em tempo real por WebSocket: os eventos levam só tipo, estado e código, nunca o relato.
- O relato é tratado como **dado**, nunca como instrução (proteção contra injeção de prompt).
- Só o **código** do paciente é guardado, nunca o nome. Chaves de API ficam no `.env` (fora do Git).

## Como rodar

Requisitos: Python 3.11 a 3.13 e Node.js 18 ou mais novo. Na versão Ollama, o [Ollama](https://ollama.com) instalado.

```bash
cp .env.example .env
./instalar.sh
./iniciar.sh
```

No Windows: `instalar.bat` e depois `iniciar.bat`.

O navegador abre em `http://127.0.0.1:8000/painel` assim que o servidor fica pronto. No primeiro uso, crie a conta da profissional. Para gerar um atendimento: **Novo atendimento** → código do paciente (nunca o nome) → copie o link ou abra no tablet da clínica.

- **Versão Ollama**: o instalador baixa o modelo (`ollama pull`). Ajuste `OLLAMA_MODELO` no `.env` se quiser outro.
- **Versão Anthropic**: coloque a chave em `ANTHROPIC_API_KEY` no `.env`. Nunca cole a chave em conversas nem a envie ao Git.
- **Tablet na mesma rede**: `ENDERECO_PUBLICO=http://IP-DO-COMPUTADOR:8000` no `.env` e inicie com `HOST=0.0.0.0 ./iniciar.sh`.
- **Voz (opcional)**: rode `./instalar_voz.sh` (macOS e Linux) ou `instalar_voz.bat` (Windows). Ele instala o Vosk, baixa o modelo em português (cerca de 30 MB) e liga o `VOSK_MODELO` no `.env`. O reconhecimento é local; o texto aparece enquanto a pessoa fala e pode ser corrigido ou apagado antes de enviar. O navegador só libera o microfone em `localhost`/`127.0.0.1` ou em HTTPS: num tablet acessando pelo IP da rede, o botão de voz não funciona sem HTTPS.

### Contas

A tela de login tem **Criar conta**. Por segurança, o cadastro funciona por padrão só no computador onde o PerAI está instalado (`CADASTRO=local` no `.env`): um tablet ou celular da rede consegue entrar, mas não criar conta. Use `CADASTRO=sim` para liberar em qualquer aparelho ou `CADASTRO=nao` para fechar. Cada profissional vê apenas os próprios atendimentos.

Senha esquecida ou contas pelo terminal:

```bash
.venv/bin/python scripts/contas.py listar
.venv/bin/python scripts/contas.py criar
.venv/bin/python scripts/contas.py nova-senha email@exemplo.com
```

### Desenvolvimento

```bash
.venv/bin/uvicorn api.main:app --reload
cd web && npm run dev
```

A interface em desenvolvimento fica em `http://localhost:5173` (o Vite repassa `/api` e `/ws` para a porta 8000).

## Testes

```bash
.venv/bin/python -m pytest -q tests
```

46 testes cobrem: login e bloqueio, link de uso único, fluxo completo com escolha da profissional, risco explícito, hipérboles, "não se aplica" do Copenhagen Burnout Inventory, pontuação dos três instrumentos, ranking, calibração do Guardião, evento em tempo real, voz (com reconhecedor falso), assistentes sem IA, provedor exclusivo e garantia de que o relato não vai para serviços externos. `scripts/testar_externas.py` confere o PubMed e o agente tradutor reais.

## Privacidade e proteção de dados

- **Versão Ollama**: o relato e as respostas ficam no computador da clínica.
- **Versão Anthropic**: o relato e as respostas vão para a API da Anthropic (transferência internacional, art. 33 da LGPD). A tela do paciente não menciona IA (ela é apoio à profissional, que pode usá-la ou não) e diz só que o sistema guarda um código, não o nome. A informação completa, incluindo o fornecedor e o caráter internacional do tratamento, deve constar no termo de consentimento da clínica, assinado na primeira consulta, antes de a profissional entregar a ferramenta. Confira a política de retenção de dados vigente antes de usar com pessoas reais.
- PubMed e MCP recebem **só termos de busca fixos**, nunca o relato.
- A conclusão é escrita pela profissional, sem IA, e assinada com nome e CRP.

## Limitações

- Os textos do **Copenhagen Burnout Inventory** e do **Oldenburg Burnout Inventory** em `conhecimento/instrumentos.json` são **traduções de trabalho**. Antes de uso real, substitua-os pelas versões brasileiras validadas e confira as permissões de uso.
- Os cortes do Burnout Assessment Tool, versão de 12 itens, são europeus e provisórios; a referência brasileira de percentis é uma amostra de conveniência pequena.
- O léxico regional é um rascunho do grupo e deve ser revisado por psicólogas.
- A regra de risco é uma rede de segurança, não um instrumento clínico.
- Antes de uso clínico: validação com psicólogas, **relatório de impacto à proteção de dados (RIPD)** e verificação dos requisitos do CFP para instrumentos de avaliação psicológica (SATEPSI).

## Informações legais e referências

> Material **informativo**, não é aconselhamento jurídico. Confira a versão vigente das normas nas fontes oficiais.

### Normas e legislação (Brasil)
- **LGPD** (Lei nº 13.709/2018): dados de saúde são dados pessoais sensíveis (art. 5º, II); princípios (art. 6º); tratamento de dados sensíveis (art. 11); revisão de decisões automatizadas (art. 20); transferência internacional (art. 33, relevante para a versão Anthropic). https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm
- **Resolução CFP nº 06/2019**: documentos escritos pela(o) psicóloga(o). Base do resumo e da regra de que a conclusão é da profissional.
- **Resolução CFP nº 31/2022**: avaliação psicológica e SATEPSI.
- **Resolução CFP nº 09/2024**: serviços psicológicos mediados por tecnologias da informação e comunicação.
- **Código de Ética Profissional do Psicólogo** (Resolução CFP nº 010/2005).
- **NR-1**, atualizada pela Portaria MTE nº 1.419/2024 (riscos psicossociais).
- **CID-11 (OMS), QD85**: burnout como fenômeno ocupacional, não como condição médica.

### Em situação de risco
**CVV: 188** (24 horas, gratuito; chat em cvv.org.br). **SAMU: 192** em emergência.

### Instrumentos e literatura
- Schaufeli, W. B., De Witte, H., & Desart, S. (2019). *Burnout Assessment Tool (BAT) – Manual*. KU Leuven. https://burnoutassessmenttool.be
- Hadžibajramović, E., Schaufeli, W., & De Witte, H. (2022). Shortening of the Burnout Assessment Tool (BAT): from 23 to 12 items using content and Rasch analysis. *BMC Public Health, 22*, 560. https://doi.org/10.1186/s12889-022-12946-y
- Sinval, J., Vazquez, A. C. S., Hutz, C. S., Schaufeli, W. B., & Silva, S. (2022). Burnout Assessment Tool (BAT): validity evidence from Brazil and Portugal. *IJERPH, 19*(3), 1344. https://doi.org/10.3390/ijerph19031344
- Schaufeli, W. B., De Witte, H., Hakanen, J. J., Kaltiainen, J., & Kok, R. (2023). How to assess severe burnout? Cutoff points for the Burnout Assessment Tool (BAT) based on three European samples. *Scand J Work Environ Health, 49*(4), 293–302. https://doi.org/10.5271/sjweh.4093
- Kristensen, T. S., Borritz, M., Villadsen, E., & Christensen, K. B. (2005). The Copenhagen Burnout Inventory: a new tool for the assessment of burnout. *Work & Stress, 19*(3), 192–207. https://doi.org/10.1080/02678370500297720
- Demerouti, E., Bakker, A. B., Vardakou, I., & Kantas, A. (2003). The convergent validity of two burnout instruments: a multitrait-multimethod analysis. *European Journal of Psychological Assessment, 19*(1), 12–23. https://doi.org/10.1027//1015-5759.19.1.12
- Demerouti, E., & Bakker, A. B. (2008). The Oldenburg Burnout Inventory: a good alternative to measure burnout and engagement. In J. Halbesleben (Ed.), *Handbook of stress and burnout in health care*. Nova Science.
- Referência brasileira de percentis: conjunto de dados de trabalhadores brasileiros (Mendeley Data), em `dados/`.

### Tecnologias
FastAPI · SQLModel · LangGraph e LangChain · MCP (modelcontextprotocol.io) · PubMed E-utilities (NCBI) · Ollama · API da Anthropic (docs.claude.com) · React + Vite · Vosk · Atkinson Hyperlegible (Braille Institute) · Lexend.

## Estrutura

```
api/              FastAPI (main.py), autenticação (auth.py), tempo real (tempo_real.py), voz (voz.py),
                  instrumentos e pontuação (instrumentos.py), ranking (ranking.py), Guardião (seguranca.py),
                  grafo de agentes (grafo.py), documentos (documento.py), assistentes (assistentes.py), MCP
api/agentes/      analista, relator, apoio, pesquisador, tradutor, revisor_traducao, llm + provedor_ollama | provedor_anthropic
api/rag/          embeddings e índices (itens, normas, ciência)
conhecimento/     instrumentos.json, normas, ciência, expressões dos itens, léxico regional
web/              interface React (paciente e painel da profissional)
scripts/          testar_externas.py, avaliar_rag.py, contas.py
avaliacao/        casos e avaliação de linguagem e risco
tests/            testes (pytest)
```

## Créditos

Projeto da Residência em IA (PUC-Campinas / Instituto Eldorado), desenvolvido em parceria pelo grupo **PerAI** (documentação v1.0, 14/12/2026 — ver [`docs/Documentacao_PerAI.pdf`](docs/Documentacao_PerAI.pdf)).

Equipe PerAI:

* Ana Carolina
* Leandro Miranda · [LinkedIn](https://www.linkedin.com/in/leandro-alves-miranda-5a4101367) · [GitHub](https://github.com/LeandroMirandaDev)
* Murillo Caravita
* Pedro Henrique Sanches · [LinkedIn](https://www.linkedin.com/in/pedro-henrique-sanches-b74517319) · [GitHub](https://github.com/PedroSanchesGodoyAgatti)
* Romenia Ishiyama
* Tarcio Quissanga
