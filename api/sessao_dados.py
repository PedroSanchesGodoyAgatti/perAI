"""Consultas aos dados de uma sessão, usadas pela API e pelo orquestrador."""
import json

from sqlmodel import Session, select

from .banco import Evento, ItemSelecionado, Resposta, textos
from .rag.indice import base_itens


def _partes(s: Session, sid: int) -> list[str]:
    return [r.texto for r in textos(s, sid) if r.tipo in ("inicial", "resposta")]


def _blocos(s: Session, sid: int) -> list[dict]:
    """Relato em partes, com títulos: relato inicial e respostas às perguntas extras."""
    blocos, pergunta, n = [], None, 0
    for r in textos(s, sid):
        if r.tipo == "inicial":
            blocos.append({"titulo": "Relato inicial", "texto": r.texto})
        elif r.tipo == "pergunta":
            pergunta = r.texto; n += 1
        elif r.tipo == "resposta":
            blocos.append({"titulo": f"Resposta à pergunta extra {n}: {pergunta}", "texto": r.texto})
    return blocos


def _itens(s: Session, sid: int) -> list[dict]:
    campos = ["item", "dimensao", "motivo", "trecho", "parte", "inicio", "fim", "forca", "expressao", "origem_trecho"]
    lst = s.exec(select(ItemSelecionado).where(ItemSelecionado.sessao_id == sid).order_by(ItemSelecionado.ordem)).all()
    return [{c: getattr(i, c) for c in campos} for i in lst]


def _com_texto(itens):
    textos_itens = {i["id"]: i["texto"] for i in base_itens()["itens"]}
    return [{**i, "texto": textos_itens[i["item"]]} for i in itens]


def _respostas(s: Session, sid: int) -> dict:
    return {r.item: r.valor for r in s.exec(select(Resposta).where(Resposta.sessao_id == sid))}


def _forcas(s: Session, sid: int) -> dict | None:
    """Força dos indícios do relato por dimensão (0 a 1), para comparar com os escores.
    Com modelo de linguagem: as forças que o analista deu. Sem ele (ou se a análise caiu para a busca), as forças
    são estimadas pelos trechos do relato ligados aos itens: trecho forte = 0,8; moderado = 0,5; nenhum = 0.
    Assim a comparação relato × respostas sempre existe; a origem fica registrada em _forcas_origem."""
    ev = s.exec(select(Evento).where(Evento.sessao_id == sid, Evento.origem == "analista")
                .order_by(Evento.id.desc())).first()
    if not ev:
        return None
    if "simulado" not in ev.descricao and "RAG sem LLM" not in ev.descricao and "rag" not in ev.descricao.lower():
        f = json.loads(ev.dados_json).get("forcas")
        if f:
            return f
    valor = {"forte": 0.8, "moderada": 0.5}
    forcas = {d: 0.0 for d in base_itens()["dimensoes"]}
    for it in _itens(s, sid):
        if it.get("trecho") and it["dimensao"] in forcas:
            forcas[it["dimensao"]] = max(forcas[it["dimensao"]], valor.get(it.get("forca") or "", 0.5))
    return forcas


def _forcas_origem(s: Session, sid: int) -> str:
    ev = s.exec(select(Evento).where(Evento.sessao_id == sid, Evento.origem == "analista")
                .order_by(Evento.id.desc())).first()
    if ev and "simulado" not in ev.descricao and "rag" not in ev.descricao.lower() and json.loads(ev.dados_json).get("forcas"):
        return "modelo"
    return "trechos"


def _ultimo(s: Session, modelo, sid: int):
    return s.exec(select(modelo).where(modelo.sessao_id == sid).order_by(modelo.id.desc())).first()




def _linguagem(s: Session, sid: int) -> dict | None:
    """Linguagem regional/coloquial reconhecida no relato (guardada pelo analista; é só intensidade, nunca risco)."""
    ev = s.exec(select(Evento).where(Evento.sessao_id == sid, Evento.origem == "analista")
                .order_by(Evento.id.desc())).first()
    return json.loads(ev.dados_json).get("linguagem") if ev else None
