"""Configurações lidas do .env (com valores padrão seguros para rodar localmente)."""
import os
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")


def _sim(nome: str, padrao: str) -> bool:
    return os.getenv(nome, padrao).strip().lower() in ("sim", "s", "1", "true", "yes")


BANCO = os.getenv("BANCO", str(RAIZ / "dados" / "bat.db"))
PASTA_CONHECIMENTO = RAIZ / "conhecimento"

# ---------------------------------------------------------------- modelo de linguagem (UM provedor por versão)
# O PerAI tem duas versões que nunca se misturam:
#   LLM_PROVEDOR=ollama     → modelo local (Ollama). Nada do relato sai do computador.
#   LLM_PROVEDOR=anthropic  → API da Anthropic (Claude). O relato vai para a Anthropic: o consentimento avisa.
#   LLM_PROVEDOR=simulado   → sem modelo de linguagem: textos padrão do código (testes e plano B).
# Se o provedor escolhido falhar, o sistema usa o texto padrão do código. Ele NUNCA troca para o outro provedor.
LLM_PROVEDOR = (os.getenv("LLM_PROVEDOR") or os.getenv("LLM_MODO") or "simulado").strip().lower()
if LLM_PROVEDOR not in ("ollama", "anthropic", "simulado"):
    LLM_PROVEDOR = "simulado"
from api.versao import PROVEDOR_FIXO  # noqa: E402
if PROVEDOR_FIXO and LLM_PROVEDOR not in (PROVEDOR_FIXO, "simulado"):
    LLM_PROVEDOR = PROVEDOR_FIXO                                  # pacote de uma versão só: o outro provedor nem existe nele
LLM_MODO = LLM_PROVEDOR                                           # nome antigo, mantido para scripts e testes

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "") if LLM_PROVEDOR == "anthropic" else ""
ANTHROPIC_MODELO = os.getenv("ANTHROPIC_MODELO", "claude-haiku-5-5")              # analista, relator, tradutor, guia
ANTHROPIC_MODELO_APOIO = os.getenv("ANTHROPIC_MODELO_APOIO", "claude-sonnet-5-5")  # apoio, revisores, assistente da profissional
ANTHROPIC_TIMEOUT = float(os.getenv("ANTHROPIC_TIMEOUT", "120"))

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODELO = os.getenv("OLLAMA_MODELO", "qwen2.5:7b")
OLLAMA_MODELO_APOIO = os.getenv("OLLAMA_MODELO_APOIO", "qwen2.5:7b")   # 14b só com placa de vídeo: no notebook fica lento
OLLAMA_CONTEXTO = int(os.getenv("OLLAMA_CONTEXTO", "8192"))
OLLAMA_TIMEOUT = float(os.getenv("OLLAMA_TIMEOUT", "300"))
OLLAMA_MANTER = os.getenv("OLLAMA_MANTER", "30m")

# Modelo de embeddings local (baixado na primeira execução pelo sentence-transformers)
EMBEDDINGS_MODELO = os.getenv("EMBEDDINGS_MODELO", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")

MAX_PERGUNTAS_EXTRAS = 2

# ---------------------------------------------------------------- acesso
# Link do paciente: vale por LINK_HORAS e só no primeiro aparelho que o abrir. Login da profissional: LOGIN_HORAS.
LINK_HORAS = float(os.getenv("LINK_HORAS", "24"))
LOGIN_HORAS = float(os.getenv("LOGIN_HORAS", "12"))
# Em produção (HTTPS), use COOKIE_SEGURO=sim. Em http://localhost, deixe "nao" ou o navegador descarta o cookie.
COOKIE_SEGURO = _sim("COOKIE_SEGURO", "nao")
# Endereço público usado para montar o link do paciente (ex.: http://192.168.0.10:8000 para o tablet da clínica)
ENDERECO_PUBLICO = os.getenv("ENDERECO_PUBLICO", "http://localhost:8000").rstrip("/")
# Tempo que o paciente espera a escolha do questionário antes de a tela oferecer "continuar depois"
ESPERA_MINUTOS = float(os.getenv("ESPERA_MINUTOS", "10"))

# ---------------------------------------------------------------- voz (opcional, reconhecimento local com Vosk)
# Pasta do modelo Vosk em português (ex.: vosk-model-small-pt-0.3). Sem ela, o botão de microfone não aparece.
VOSK_MODELO = os.getenv("VOSK_MODELO", "")

# ---------------------------------------------------------------- pesquisa no PubMed
# Só saem do computador termos de busca fixos e textos de artigos públicos: nada do relato nem do paciente.
PESQUISA_ATIVA = _sim("PESQUISA_ATIVA", "sim")
NCBI_EMAIL = os.getenv("NCBI_EMAIL", "")                 # e-mail do DESENVOLVEDOR (pedido pelo NCBI), nunca do paciente
NCBI_API_KEY = os.getenv("NCBI_API_KEY", "")             # opcional: aumenta o limite de 3 para 10 req/s
NCBI_TOOL = "perai-residencia"
PUBMED_ANOS = int(os.getenv("PUBMED_ANOS", "5"))         # só artigos dos últimos N anos
PUBMED_MAX = int(os.getenv("PUBMED_MAX", "5"))           # artigos enviados ao agente de apoio
TIMEOUT_EXTERNAS = float(os.getenv("TIMEOUT_EXTERNAS", "20"))
TRADUCAO_MAX = int(os.getenv("TRADUCAO_MAX", "3"))       # resumos traduzidos por relatório (só os citados)

# ---------------------------------------------------------------- MCP (servidor de ferramentas local, via stdio)
# Pesquisa científica, normas, linguagem regional e PubMed são ferramentas MCP consumidas pelos agentes.
# Com MCP_ATIVO=nao, os agentes chamam as mesmas funções direto, sem o protocolo.
MCP_ATIVO = _sim("MCP_ATIVO", "sim")
MCP_TIMEOUT = float(os.getenv("MCP_TIMEOUT", "90"))
MCP_PAUSA = float(os.getenv("MCP_PAUSA", "300"))      # após uma falha, segundos usando a chamada direta antes de tentar o MCP de novo

# Cadastro de novas profissionais na tela de login:
#   local (padrão): só a partir deste computador (127.0.0.1). Tablets e celulares da rede não conseguem criar conta.
#   sim: de qualquer aparelho que alcance o servidor.   nao: só pelo terminal (scripts/contas.py).
CADASTRO = os.getenv("CADASTRO", "local").strip().lower()
