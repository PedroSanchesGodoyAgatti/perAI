"""Versão Anthropic: o Claude pela API, usado pelo LangChain (ChatAnthropic). Só é carregado com LLM_PROVEDOR=anthropic."""
from .. import config as C

_forcar = {"ferramenta": True}


def modelo(papel: str) -> str:
    return C.ANTHROPIC_MODELO_APOIO if papel in ("apoio", "revisor", "assistente_profissional") else C.ANTHROPIC_MODELO


def situacao() -> dict:
    return {"chave": "configurada" if C.ANTHROPIC_API_KEY else "ausente", "modelo": C.ANTHROPIC_MODELO,
            "modelo_apoio": C.ANTHROPIC_MODELO_APOIO, "framework": "LangChain (langchain-anthropic)"}


def _chat(nome: str, max_tokens: int):
    from langchain_anthropic import ChatAnthropic
    return ChatAnthropic(model=nome, api_key=C.ANTHROPIC_API_KEY, max_tokens=max_tokens,
                         timeout=C.ANTHROPIC_TIMEOUT, max_retries=2)


def _texto(msg) -> str:
    c = getattr(msg, "content", "")
    return c if isinstance(c, str) else "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in c)


def estruturado(sistema, usuario, ferramenta, max_tokens, papel, temperatura):
    import anthropic
    from langchain_core.messages import HumanMessage, SystemMessage
    from .llm import json_do_texto
    nome = modelo(papel)
    chat = _chat(nome, max_tokens)

    def chamar(forcar: bool):
        sist = sistema if forcar else sistema + f"\n\nIMPORTANTE: responda chamando a ferramenta `{ferramenta['name']}`."
        ligado = chat.bind_tools([ferramenta], tool_choice=ferramenta["name"] if forcar else "auto")
        return ligado.invoke([SystemMessage(content=sist), HumanMessage(content=usuario)])

    try:
        msg = chamar(_forcar["ferramenta"])
    except anthropic.BadRequestError as e:
        if _forcar["ferramenta"] and "tool_choice" in str(e):     # alguns modelos recusam a escolha forçada
            _forcar["ferramenta"] = False
            msg = chamar(False)
        else:
            raise
    uso = getattr(msg, "usage_metadata", None) or {}
    chamada = next((c for c in (getattr(msg, "tool_calls", None) or []) if c.get("name") == ferramenta["name"]), None)
    resposta = chamada["args"] if chamada else json_do_texto(_texto(msg))
    return resposta, (uso.get("input_tokens"), uso.get("output_tokens")), nome


def conversar(sistema, mensagens, papel, max_tokens):
    from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
    nome = modelo(papel)
    hist = [SystemMessage(content=sistema)] + [HumanMessage(content=m["texto"]) if m["papel"] == "usuario"
                                               else AIMessage(content=m["texto"]) for m in mensagens]
    return _texto(_chat(nome, max_tokens).invoke(hist)), nome
