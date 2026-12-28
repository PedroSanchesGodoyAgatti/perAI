"""Porta única dos agentes para o modelo de linguagem. Cada versão do PerAI usa UM provedor (LLM_PROVEDOR):

- ollama     modelo local (api/agentes/provedor_ollama.py). Nada do relato sai do computador.
- anthropic  API da Anthropic (api/agentes/provedor_anthropic.py), pelo LangChain.
- simulado   sem modelo: os agentes usam o texto padrão do código.

Não existe troca automática entre provedores: se o escolhido falhar, a chamada levanta LLMIndisponivel e o agente
usa o texto padrão. Os agentes descrevem a resposta como um esquema JSON ("ferramenta") e o resultado é conferido."""
import json
import re
from importlib import import_module

from .. import config as C


class LLMIndisponivel(RuntimeError):
    pass


_estado = {"ultimo_provedor": None, "ultimo_modelo": None}
NOMES = {"anthropic": "IA na nuvem (Claude, Anthropic)", "ollama": "IA local (Ollama)"}


def provedor() -> str:
    return C.LLM_PROVEDOR


def _modulo():
    return import_module(f".provedor_{C.LLM_PROVEDOR}", __package__)


def ativo() -> bool:
    if C.LLM_PROVEDOR == "anthropic":
        return bool(C.ANTHROPIC_API_KEY)
    return C.LLM_PROVEDOR == "ollama"


def ultimo_provedor() -> str | None:
    return _estado["ultimo_provedor"]


def nome_provedor(p: str | None = None) -> str:
    return NOMES.get(p or C.LLM_PROVEDOR, "texto padrão do código")


def relato_sai_do_computador() -> bool:
    return C.LLM_PROVEDOR == "anthropic"


def situacao() -> dict:
    if C.LLM_PROVEDOR == "simulado":
        return {"provedor": "simulado", "ia_disponivel": False}
    try:
        return {"provedor": C.LLM_PROVEDOR, "ia_disponivel": ativo(), **_modulo().situacao()}
    except Exception as e:                         # biblioteca do provedor não instalada nesta versão
        return {"provedor": C.LLM_PROVEDOR, "ia_disponivel": False, "erro": f"{type(e).__name__}: {e}"}


def json_do_texto(texto: str) -> dict:
    texto = re.sub(r"```(?:json)?", "", texto or "")
    ini, fim = texto.find("{"), texto.rfind("}")
    if ini < 0 or fim <= ini:
        raise ValueError("Resposta sem JSON.")
    return json.loads(texto[ini:fim + 1])


def faltando(resposta: dict, esquema: dict) -> list[str]:
    return [k for k in esquema.get("required", []) if k not in resposta]


def estruturado(sistema: str, usuario: str, ferramenta: dict, max_tokens: int = 1500,
                papel: str = "geral", temperatura: float = 0.2) -> tuple[dict, tuple]:
    """Resposta no formato de ferramenta["input_schema"]. Devolve (resposta, (tokens de entrada, de saída))."""
    if not ativo():
        raise LLMIndisponivel(f"Sem modelo de linguagem (provedor: {C.LLM_PROVEDOR}).")
    try:
        resposta, tokens, modelo = _modulo().estruturado(sistema, usuario, ferramenta, max_tokens, papel, temperatura)
    except (LLMIndisponivel, ValueError):
        raise
    except Exception as e:
        raise LLMIndisponivel(f"{nome_provedor()} indisponível ({type(e).__name__}: {str(e)[:200]}).") from e
    faltam = faltando(resposta, ferramenta["input_schema"])
    if faltam:
        raise ValueError(f"A resposta do modelo não trouxe os campos {faltam}")
    _estado["ultimo_provedor"], _estado["ultimo_modelo"] = C.LLM_PROVEDOR, modelo
    return resposta, tokens


def conversar(sistema: str, mensagens: list[dict], papel: str = "geral", max_tokens: int = 900) -> str:
    """Conversa livre (assistentes). mensagens: [{"papel": "usuario"|"assistente", "texto": ...}]."""
    if not ativo():
        raise LLMIndisponivel(f"Sem modelo de linguagem (provedor: {C.LLM_PROVEDOR}).")
    try:
        texto, modelo = _modulo().conversar(sistema, mensagens, papel, max_tokens)
    except LLMIndisponivel:
        raise
    except Exception as e:
        raise LLMIndisponivel(f"{nome_provedor()} indisponível ({type(e).__name__}: {str(e)[:200]}).") from e
    _estado["ultimo_provedor"], _estado["ultimo_modelo"] = C.LLM_PROVEDOR, modelo
    return texto.strip()
