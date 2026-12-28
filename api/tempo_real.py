"""Sincronia em tempo real entre a tela do paciente e o painel da profissional (WebSocket, sem recarregar a página).

Canais: "sessao:<id>" (tela do paciente) e "profissional:<id>" (painel). Os eventos levam só o necessário:
tipo, id da aplicação e estado. Nunca o relato nem os escores (a tela busca o que precisa pela API, com autorização).
O código síncrono (rotas e tarefas em segundo plano) publica com publicar(); o envio acontece no laço do servidor."""
import asyncio
import json
from collections import defaultdict

from fastapi import WebSocket

_canais: dict[str, set[WebSocket]] = defaultdict(set)
_laco: dict = {"loop": None}


def registrar_laco(loop):
    _laco["loop"] = loop


async def entrar(canal: str, ws: WebSocket):
    _canais[canal].add(ws)


def sair(canal: str, ws: WebSocket):
    _canais[canal].discard(ws)


async def _enviar(canal: str, evento: dict):
    texto = json.dumps(evento, ensure_ascii=False)
    for ws in list(_canais.get(canal, ())):
        try:
            await ws.send_text(texto)
        except Exception:
            sair(canal, ws)


def publicar(canal: str, evento: dict):
    """Pode ser chamada de qualquer lugar (rota síncrona, tarefa em segundo plano ou código assíncrono)."""
    loop = _laco["loop"]
    if loop is None or not _canais.get(canal):
        return
    try:
        atual = asyncio.get_running_loop()
    except RuntimeError:
        atual = None
    if atual is loop:
        loop.create_task(_enviar(canal, evento))
    else:
        asyncio.run_coroutine_threadsafe(_enviar(canal, evento), loop)


def avisar_mudanca(se, tipo: str = "estado", **extra):
    """Mesma notícia para o paciente e para o painel da profissional dona da aplicação."""
    ev = {"tipo": tipo, "sessao": se.id, "estado": se.estado, "docs": se.docs_estado, **extra}
    publicar(f"sessao:{se.id}", ev)
    if se.profissional_id:
        publicar(f"profissional:{se.profissional_id}", {**ev, "codigo": se.codigo})
