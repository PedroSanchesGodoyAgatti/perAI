"""Testa de verdade, com o .env, as partes externas (rode antes da apresentação):

    python scripts/testar_externas.py

1. PubMed: busca curta sobre burnout e exaustão.
2. Agente tradutor (provedor do .env): traduz o título do primeiro artigo (gasta poucos tokens).
Não envia nenhum dado de paciente."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from api import config as C        # noqa: E402
from api import servicos      # noqa: E402
from api.agentes import llm, pesquisador, tradutor   # noqa: E402

print("1) PubMed")
t = time.time()
r = servicos.buscar_pubmed([{"dimensao": "Exaustão", "termo": f"{pesquisador.BASE} AND {pesquisador.TERMOS['Exaustão']}"}], 3, C.PUBMED_ANOS)
print(f"   origem: {r.get('origem')} · {len(r['artigos'])} artigo(s) em {time.time() - t:.1f} s" + (f" · aviso: {r['aviso']}" if r.get("aviso") else ""))
for a in r["artigos"]:
    print(f"   - PMID {a['pmid']} ({a['ano']}, {a['tipo']}): {a['titulo'][:90]}")
if r.get("erro"):
    print(f"   erro: {r['erro']}")

print("\n2) Agente tradutor (", llm.nome_provedor(), ")")
if not llm.ativo():
    print("   provedor indisponível: a tradução não roda (os resumos ficam em inglês)")
else:
    titulo = r["artigos"][0]["titulo"] if r["artigos"] else "Mental distance and cognitive impairment in burnout: a systematic review"
    resumo = r["artigos"][0]["resumo"][:600] if r["artigos"] else "Mental distance may predict cognitive impairment."
    try:
        tt, rr, tokens = tradutor.traduzir_um(titulo, resumo)
        print(f"   original: {titulo}\n   tradução: {tt}\n   tokens: {tokens}")
    except Exception as e:
        print(f"   FALHOU: {type(e).__name__}: {e}")

