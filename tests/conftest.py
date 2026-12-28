import os
import sys
from pathlib import Path

os.environ["LLM_PROVEDOR"] = "simulado"
os.environ["ANTHROPIC_API_KEY"] = ""          # os testes nunca chamam a API de verdade
os.environ["PESQUISA_ATIVA"] = "nao"          # nem o PubMed nem o Google: os testes das APIs externas usam respostas simuladas
os.environ["_SEM_USO"] = ""
os.environ["MCP_ATIVO"] = "nao"             # ferramentas chamadas direto: o teste do protocolo fica em test_mcp.py
os.environ["EMBEDDINGS_MODELO"] = ""        # TF-IDF: os testes não baixam o modelo de embeddings (~470 MB) nem dependem de internet
os.environ["BANCO"] = str(Path(__file__).parent / "teste.db")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
db = Path(os.environ["BANCO"])
if db.exists():
    db.unlink()
