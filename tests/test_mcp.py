"""Ponte MCP: se o servidor não sobe (ex.: Windows lento ou bloqueado), o sistema espera UMA vez e depois segue direto.
Antes, cada chamada esperava o tempo limite de novo, e um relato parecia travado por vários minutos."""
import asyncio
import time

from api import config as C
from api import ferramentas
from api.mcp_cliente import PonteMCP


def test_servidor_que_nao_sobe_so_espera_uma_vez(monkeypatch):
    ponte = PonteMCP()

    async def nunca_sobe():
        ponte._parar = asyncio.Event()
        ponte._fim.clear()
        await asyncio.sleep(3600)

    monkeypatch.setattr(ponte, "_servir", nunca_sobe)
    monkeypatch.setattr(C, "MCP_TIMEOUT", 0.5)
    monkeypatch.setattr(C, "MCP_PAUSA", 300)
    monkeypatch.setattr(C, "MCP_ATIVO", True)
    monkeypatch.setattr("api.mcp_cliente.ponte", ponte)

    t = time.monotonic()
    _, via = ferramentas.interpretar_linguagem("tô morgado de tanto trabalhar")
    assert via == "direto" and time.monotonic() - t < 5           # esperou o limite uma vez e seguiu direto
    t = time.monotonic()
    for _ in range(3):
        _, via = ferramentas.interpretar_linguagem("tô no bagaço")
        assert via == "direto"
    assert time.monotonic() - t < 1                                # as próximas nem esperam
