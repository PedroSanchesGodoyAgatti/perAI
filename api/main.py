"""API do PerAI: apoio a profissionais de psicologia na pré-consulta de burnout ocupacional. Não faz diagnóstico.

Fluxo: a profissional cria a aplicação e envia o link → o paciente aceita o termo e conta com as próprias palavras (até 2
perguntas extras) → os agentes sugerem e justificam um ranking de questionários → a PROFISSIONAL escolhe → o paciente
responde ao questionário completo → os agentes preparam o resumo (Resolução CFP 06/2019) e a análise de apoio.
Paciente e profissional ficam sincronizados por WebSocket, sem recarregar a página.

Rode com:  uvicorn api.main:app --reload    ·  documentação: http://127.0.0.1:8000/docs"""
import asyncio
from typing import Literal
import json
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import BackgroundTasks, Cookie, Depends, FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from sqlmodel import Session, select

from . import assistentes, auth, banco, instrumentos, lexico, metricas, ranking, seguranca, tempo_real, trechos, voz
from . import config as C
from .agentes import analista, llm
from .auth import COOKIE_APARELHO, COOKIE_LOGIN, profissional_atual, sessao_bd
from .banco import (AnaliseApoio, Artigo, Conclusao, Estimativa, Evento, ItemSelecionado, Login, MensagemAgente, Profissional,
                    Relato, Relatorio, Resposta, Sessao, mensagem, registrar, textos)
from .config import MAX_PERGUNTAS_EXTRAS
from .rag.embeddings import tipo as tipo_embeddings
from .rag.indice import indice_ciencia, indice_itens, indice_normas
from .sessao_dados import _blocos, _forcas, _forcas_origem, _itens, _partes, _respostas, _ultimo

WEB = C.RAIZ / "web" / "dist"


@asynccontextmanager
async def ciclo(app):
    banco.criar_tabelas()
    tempo_real.registrar_laco(asyncio.get_running_loop())
    indice_itens(); indice_normas(); indice_ciencia()                    # aquece os índices do RAG
    yield
    if C.MCP_ATIVO:
        from .mcp_cliente import ponte
        ponte.parar()

app = FastAPI(title="PerAI", version="5.0.0", lifespan=ciclo)


_MSG_TIPO = {"string_too_short": "Precisa ter pelo menos {min_length} caracteres.",
             "string_too_long": "Pode ter no máximo {max_length} caracteres.", "missing": "Preencha este campo."}


@app.exception_handler(RequestValidationError)
async def _validacao(request: Request, exc: RequestValidationError):
    """Mantém o detalhe técnico e acrescenta, em português, a mensagem de cada campo (para a tela destacar)."""
    campos = {}
    for e in exc.errors():
        campo = str(e["loc"][-1]) if e.get("loc") else ""
        if e.get("type") == "value_error":
            msg = str(e.get("msg", "")).removeprefix("Value error, ")
        else:
            msg = _MSG_TIPO.get(e.get("type"), "Confira este campo.").format(**(e.get("ctx") or {}))
        campos.setdefault(campo, msg)
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(exc.errors()), "campos": campos})


# ---------------------------------------------------------------- modelos de entrada
class PrimeiraConta(BaseModel):
    nome: str = Field(min_length=3, max_length=120)
    email: str = Field(min_length=5, max_length=160)
    crp: str = Field(max_length=30)
    senha: str = Field(min_length=10, max_length=200)

    @field_validator("nome")
    @classmethod
    def _nome(cls, v: str) -> str:
        v = " ".join(v.split())
        if (msg := auth.problema_no_nome(v)):
            raise ValueError(msg)
        return auth.formatar_nome(v)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()                       # e-mail não diferencia maiúsculas: guardamos em minúsculas
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v):
            raise ValueError("Escreva o e-mail completo, por exemplo nome@clinica.com.br.")
        return v

    @field_validator("crp")
    @classmethod
    def _crp(cls, v: str) -> str:
        if not (crp := auth.normalizar_crp(v)):
            raise ValueError("Use o formato região/número, por exemplo 06/123456.")
        return crp

    @field_validator("senha")
    @classmethod
    def _senha(cls, v: str) -> str:
        if not (re.search(r"[^\W\d_]", v) and re.search(r"\d", v)):
            raise ValueError("Use letras e números juntos (por exemplo, uma frase com um número).")
        return v


class Entrada(BaseModel):
    email: str
    senha: str


class NovaAplicacao(BaseModel):
    codigo: str = Field(min_length=1, max_length=40, pattern=r"^[\w\-. ]+$")   # só o código: nunca o nome do paciente


class Texto(BaseModel):
    texto: str = Field(min_length=1, max_length=6000)


class Respostas(BaseModel):
    respostas: dict[str, int]
    nao_se_aplica: bool = False
    modo: Literal["tela", "voz_leitura", "voz"] = "tela"     # registrado para o profissional considerar na leitura


class Rascunho(BaseModel):
    respostas: dict[str, int] = {}
    nao_se_aplica: bool | None = None


class Escolha(BaseModel):
    instrumento: str


class Pergunta(BaseModel):
    pergunta: str = Field(min_length=1, max_length=2000)
    historico: list[dict] = []


class TextoConclusao(BaseModel):
    texto: str = Field(min_length=1, max_length=8000)
    profissional_nome: str = Field(min_length=3, max_length=120)
    profissional_crp: str = Field(min_length=3, max_length=30)


class Edicao(BaseModel):
    codigo: str | None = Field(default=None, min_length=1, max_length=40)
    arquivada: bool | None = None


class Etapa(BaseModel):
    etapa: str = Field(pattern="^(tudo|resumo|analise)$")


# ---------------------------------------------------------------- sistema
@app.get("/api/saude")
def saude():
    return {"ok": True, "versao": app.version, "llm": llm.situacao(), "embeddings": tipo_embeddings(),
            "agentes": "LangGraph", "mcp": "ativo" if C.MCP_ATIVO else "desligado", "voz": voz.disponivel(),
            "pubmed": "ativo" if C.PESQUISA_ATIVA else "desligado", "instrumentos": instrumentos.resumo()}


@app.get("/api/config")
def config_publica(p: Profissional = Depends(auth.profissional_atual)):
    """O que o painel precisa saber da instalação (sem segredos). Só para a profissional: a tela do paciente não
    recebe nada sobre o uso de IA, que é apoio à profissional."""
    return {"provedor": llm.provedor(), "provedor_nome": llm.nome_provedor(), "ia": llm.ativo(),
            "relato_sai_do_computador": llm.relato_sai_do_computador(), "voz": voz.disponivel(),
            "espera_minutos": C.ESPERA_MINUTOS, "max_perguntas": MAX_PERGUNTAS_EXTRAS}


# ---------------------------------------------------------------- login da profissional
LOCAIS = {"127.0.0.1", "::1", "localhost", "testclient"}


def _pode_cadastrar(request: Request) -> bool:
    if C.CADASTRO == "sim":
        return True
    if C.CADASTRO == "local":
        return (request.client.host if request.client else "") in LOCAIS
    return False


@app.get("/api/auth/situacao")
def situacao_login(request: Request, bp_login: str | None = Cookie(default=None), s: Session = Depends(sessao_bd)):
    p = auth.profissional_do_token(s, bp_login)
    return {"tem_conta": s.exec(select(Profissional)).first() is not None, "pode_cadastrar": _pode_cadastrar(request),
            "profissional": {"nome": p.nome, "email": p.email, "crp": p.crp} if p else None}


@app.post("/api/auth/cadastro")
def cadastro(dados: PrimeiraConta, request: Request, resposta: Response, s: Session = Depends(sessao_bd)):
    """Nova conta pela tela de login. Por padrão só a partir do computador onde o PerAI roda (CADASTRO=local)."""
    if s.exec(select(Profissional)).first() and not _pode_cadastrar(request):
        raise HTTPException(403, "O cadastro só pode ser feito no computador onde o PerAI está instalado.")
    email = dados.email.strip().lower()
    duplicados = {}
    if s.exec(select(Profissional).where(Profissional.email == email)).first():
        duplicados["email"] = "Já existe uma conta com este e-mail. Use “Entrar”."
    if auth.crp_em_uso(s, dados.crp):
        duplicados["crp"] = "Já existe uma conta com este CRP. Cada CRP pertence a uma só pessoa."
    if duplicados:
        return JSONResponse(status_code=409, content={"detail": " ".join(duplicados.values()), "campos": duplicados})
    p = Profissional(nome=dados.nome.strip(), email=email, crp=dados.crp, senha_hash=auth.hash_senha(dados.senha))
    s.add(p); s.commit(); s.refresh(p)
    auth.iniciar_login(s, p, resposta)
    return {"nome": p.nome, "email": p.email, "crp": p.crp}


@app.post("/api/auth/primeira-conta")
def primeira_conta(dados: PrimeiraConta, resposta: Response, s: Session = Depends(sessao_bd)):
    """Só funciona enquanto não houver nenhuma conta (primeiro uso da instalação)."""
    if s.exec(select(Profissional)).first():
        raise HTTPException(403, "Esta instalação já tem conta. Entre com seu e-mail e senha.")
    p = Profissional(nome=dados.nome.strip(), email=dados.email, crp=dados.crp,
                     senha_hash=auth.hash_senha(dados.senha))
    s.add(p); s.commit(); s.refresh(p)
    auth.iniciar_login(s, p, resposta)
    return {"nome": p.nome, "email": p.email, "crp": p.crp}


@app.post("/api/auth/entrar")
def entrar(dados: Entrada, resposta: Response, s: Session = Depends(sessao_bd)):
    email = dados.email.strip().lower()
    if auth.bloqueado(email):
        raise HTTPException(429, "Muitas tentativas. Espere 5 minutos e tente de novo.")
    p = s.exec(select(Profissional).where(Profissional.email == email)).first()
    if not p or not auth.conferir_senha(dados.senha, p.senha_hash):
        auth.registrar_erro(email)
        raise HTTPException(401, "E-mail ou senha incorretos.")
    auth.iniciar_login(s, p, resposta)
    return {"nome": p.nome, "email": p.email, "crp": p.crp}


@app.post("/api/auth/sair")
def sair(resposta: Response, bp_login: str | None = Cookie(default=None), s: Session = Depends(sessao_bd)):
    auth.encerrar_login(s, bp_login, resposta)
    return {"ok": True}


# ---------------------------------------------------------------- área da profissional
def _minha(s: Session, sid: int, p: Profissional) -> Sessao:
    se = s.get(Sessao, sid)
    if not se or se.profissional_id != p.id:
        raise HTTPException(404, "Aplicação não encontrada.")
    return se


def _cartao(s: Session, se: Sessao) -> dict:
    est = _ultimo(s, Estimativa, se.id)
    return {"id": se.id, "codigo": se.codigo, "estado": se.estado, "docs": se.docs_estado, "visto": se.visto,
            "alerta_risco": se.alerta_risco, "arquivada": se.arquivada, "criada_em": se.criada_em,
            "finalizada_em": se.finalizada_em, "instrumento": se.instrumento,
            "instrumento_nome": instrumentos.nome(se.instrumento) if se.instrumento else None,
            "tem_conclusao": s.exec(select(Conclusao).where(Conclusao.sessao_id == se.id)).first() is not None,
            "escores": json.loads(est.escores_json) if est else None, "progresso": _progresso(se),
            "modo_aplicacao": se.modo_aplicacao}


def _progresso(se: Sessao) -> dict | None:
    """Questionário em andamento: quantos itens já foram respondidos (salvos a cada item)."""
    if se.estado != "questionario" or not se.instrumento:
        return None
    feitos = len(json.loads(se.rascunho_json or "{}"))
    total = instrumentos.total_itens(se.instrumento, bool(se.rascunho_nsa))
    return {"respondidos": min(feitos, total), "total": total}


@app.get("/api/atendimentos")
def atendimentos(arquivadas: bool = False, p: Profissional = Depends(profissional_atual), s: Session = Depends(sessao_bd)):
    q = select(Sessao).where(Sessao.profissional_id == p.id, Sessao.arquivada == arquivadas).order_by(Sessao.id.desc())
    return [_cartao(s, se) for se in s.exec(q)]


@app.post("/api/atendimentos")
def criar(dados: NovaAplicacao, p: Profissional = Depends(profissional_atual), s: Session = Depends(sessao_bd)):
    se = Sessao(codigo=dados.codigo.strip(), profissional_id=p.id)
    token = auth.novo_link(se)
    s.add(se); s.commit(); s.refresh(se)
    registrar(s, se.id, "profissional", "aplicação criada e link gerado"); s.commit()
    return {**_cartao(s, se), "link": f"{C.ENDERECO_PUBLICO}/p/{token}", "expira_em": se.link_expira_em}


@app.post("/api/atendimentos/{sid}/novo-link")
def novo_link(sid: int, p: Profissional = Depends(profissional_atual), s: Session = Depends(sessao_bd)):
    """Gera outro link (ex.: venceu, ou o paciente vai usar outro aparelho). O link antigo deixa de valer."""
    se = _minha(s, sid, p)
    if se.estado in ("concluida", "risco"):
        raise HTTPException(409, "Esta aplicação já foi encerrada.")
    token = auth.novo_link(se)
    s.add(se); registrar(s, sid, "profissional", "novo link gerado"); s.commit()
    tempo_real.avisar_mudanca(se, "link_trocado")
    return {"link": f"{C.ENDERECO_PUBLICO}/p/{token}", "expira_em": se.link_expira_em}


def _caso(s: Session, se: Sessao) -> dict:
    est = _ultimo(s, Estimativa, se.id)
    r, a = _ultimo(s, Relatorio, se.id), _ultimo(s, AnaliseApoio, se.id)
    ling = s.exec(select(Evento).where(Evento.sessao_id == se.id, Evento.origem == "analista").order_by(Evento.id.desc())).first()
    dados_ling = json.loads(ling.dados_json) if ling else {}
    return {**_cartao(s, se), "relato": _blocos(s, se.id), "ranking": json.loads(se.ranking_json or "[]"),
            "relato_insuficiente": se.relato_insuficiente, "perguntas_feitas": se.perguntas_feitas,
            "fonte": dados_ling.get("fonte"),
            "link_expira_em": se.link_expira_em, "consentimento_em": se.consentimento_em,
            "estimativa": {"instrumento": est.instrumento, "escores": json.loads(est.escores_json), "modelo": est.modelo,
                           "nomes": {k: v["nome"] for k, v in instrumentos.definicao(est.instrumento)["dimensoes"].items()}} if est else None,
            "resumo": {"checagens": json.loads(r.checagens_json), "origem": r.origem} if r else None,
            "analise": {"checagens": json.loads(a.checagens_json), "origem": a.origem} if a else None,
            "referencia": _referencia(s, se) if est else None,
            "instrumentos": instrumentos.resumo()}


def _referencia(s: Session, se: Sessao) -> dict | None:
    from .orquestrador import estimativa_da_sessao
    try:
        return metricas.referencia(estimativa_da_sessao(s, se)[0])
    except Exception:
        return None


@app.get("/api/atendimentos/{sid}")
def detalhe(sid: int, p: Profissional = Depends(profissional_atual), s: Session = Depends(sessao_bd)):
    return _caso(s, _minha(s, sid, p))


@app.post("/api/atendimentos/{sid}/escolher")
def escolher(sid: int, dados: Escolha, p: Profissional = Depends(profissional_atual), s: Session = Depends(sessao_bd)):
    """A decisão é da profissional: qualquer um dos três pode ser escolhido, não só o primeiro do ranking."""
    se = _minha(s, sid, p)
    if se.estado != "aguardando_escolha":
        raise HTTPException(409, "O paciente ainda não chegou a esta etapa, ou o questionário já foi escolhido.")
    if not instrumentos.existe(dados.instrumento):
        raise HTTPException(422, "Questionário desconhecido.")
    rk = json.loads(se.ranking_json or "[]")
    posicao = next((x["posicao"] for x in rk if x["id"] == dados.instrumento), None)
    se.instrumento, se.escolhido_em, se.estado = dados.instrumento, banco.agora(), "questionario"
    registrar(s, sid, "profissional", f"questionário escolhido: {instrumentos.nome(dados.instrumento)}",
              {"posicao_no_ranking": posicao})
    s.add(se); s.commit()
    tempo_real.avisar_mudanca(se, "questionario_escolhido")
    return _caso(s, se)


@app.post("/api/atendimentos/{sid}/visto")
def marcar_visto(sid: int, p: Profissional = Depends(profissional_atual), s: Session = Depends(sessao_bd)):
    se = _minha(s, sid, p); se.visto = True; s.add(se); s.commit()
    return {"ok": True}


@app.patch("/api/atendimentos/{sid}")
def editar(sid: int, dados: Edicao, p: Profissional = Depends(profissional_atual), s: Session = Depends(sessao_bd)):
    se = _minha(s, sid, p)
    if dados.codigo is not None:
        registrar(s, sid, "profissional", "código corrigido", {"antes": se.codigo, "depois": dados.codigo.strip()})
        se.codigo = dados.codigo.strip()
    if dados.arquivada is not None:
        se.arquivada = dados.arquivada
    s.add(se); s.commit()
    return _cartao(s, se)


@app.delete("/api/atendimentos/{sid}")
def excluir(sid: int, p: Profissional = Depends(profissional_atual), s: Session = Depends(sessao_bd)):
    """Só aplicações que o paciente ainda não concluiu. Concluídas ou com alerta de risco são registro: use Arquivar."""
    se = _minha(s, sid, p)
    if se.estado in ("concluida", "risco"):
        raise HTTPException(409, "Aplicações concluídas ou com alerta de risco não são excluídas. Use Arquivar.")
    for modelo in (Relato, ItemSelecionado, Resposta, Estimativa, Relatorio, AnaliseApoio, Conclusao, Evento, MensagemAgente):
        for x in s.exec(select(modelo).where(modelo.sessao_id == sid)):
            s.delete(x)
    s.delete(se); s.commit()
    return {"ok": True}


@app.get("/api/atendimentos/{sid}/resumo.html", response_class=HTMLResponse)
def resumo_html(sid: int, p: Profissional = Depends(profissional_atual), s: Session = Depends(sessao_bd)):
    from .documento import html_resumo
    from .orquestrador import estimativa_da_sessao
    se = _minha(s, sid, p)
    r = _ultimo(s, Relatorio, sid)
    if not r:
        raise HTTPException(404, "Resumo ainda não gerado.")
    est, coer = estimativa_da_sessao(s, se)
    conclusao = s.exec(select(Conclusao).where(Conclusao.sessao_id == sid)).first()
    return html_resumo(se, _blocos(s, sid), _itens(s, sid), est, json.loads(r.secoes_json), json.loads(r.fontes_json), conclusao, coer)


@app.get("/api/atendimentos/{sid}/analise.html", response_class=HTMLResponse)
def analise_html(sid: int, p: Profissional = Depends(profissional_atual), s: Session = Depends(sessao_bd)):
    from .documento import html_analise
    from .orquestrador import estimativa_da_sessao
    se = _minha(s, sid, p)
    a = _ultimo(s, AnaliseApoio, sid)
    if not a:
        raise HTTPException(404, "Análise ainda não gerada.")
    est, coer = estimativa_da_sessao(s, se)
    fontes = json.loads(a.fontes_json)
    artigos = {f["pmid"]: s.get(Artigo, f["pmid"]).model_dump() for f in fontes if f.get("tipo") == "pubmed" and s.get(Artigo, f["pmid"])}
    ling = s.exec(select(Evento).where(Evento.sessao_id == sid, Evento.origem == "analista").order_by(Evento.id.desc())).first()
    dl = json.loads(ling.dados_json) if ling else {}
    extras = {"referencia": metricas.referencia(est), "relato_x_respostas": metricas.relato_x_respostas(_forcas(s, sid), est, coer),
              "forcas_origem": _forcas_origem(s, sid),
              "fonte": dl.get("fonte"), "trecho_fonte": dl.get("trecho_fonte"), "padroes": metricas.padroes(est),
              "escolha": metricas.escolha(se), "evolucao": metricas.evolucao(s, se),
              "transparencia": metricas.transparencia(s, sid, llm.nome_provedor(), a.origem),
              "modo_aplicacao": se.modo_aplicacao}
    return html_analise(se, _blocos(s, sid), _itens(s, sid), est,
                        {"conteudo": json.loads(a.conteudo_json), "fontes": fontes, "origem": a.origem}, coer, artigos, extras)


@app.get("/api/atendimentos/{sid}/conclusao")
def ler_conclusao(sid: int, p: Profissional = Depends(profissional_atual), s: Session = Depends(sessao_bd)):
    _minha(s, sid, p)
    c = s.exec(select(Conclusao).where(Conclusao.sessao_id == sid)).first()
    return {"texto": c.texto if c else "", "atualizada_em": c.atualizada_em if c else None,
            "profissional_nome": c.profissional_nome if c else p.nome, "profissional_crp": c.profissional_crp if c else p.crp}


@app.put("/api/atendimentos/{sid}/conclusao")
def salvar_conclusao(sid: int, dados: TextoConclusao, p: Profissional = Depends(profissional_atual), s: Session = Depends(sessao_bd)):
    """Escrita pela profissional. Nenhuma IA lê nem escreve este campo."""
    se = _minha(s, sid, p)
    if not _ultimo(s, Relatorio, sid):
        raise HTTPException(409, "O resumo ainda não está pronto.")
    c = s.exec(select(Conclusao).where(Conclusao.sessao_id == sid)).first() or Conclusao(sessao_id=sid, texto="", profissional_nome="", profissional_crp="")
    c.texto, c.atualizada_em = dados.texto, banco.agora()
    c.profissional_nome, c.profissional_crp = dados.profissional_nome.strip(), dados.profissional_crp.strip()
    s.add(c); registrar(s, se.id, "profissional", "conclusão salva", {"caracteres": len(dados.texto)}); s.commit()
    return {"ok": True, "atualizada_em": c.atualizada_em}


@app.post("/api/atendimentos/{sid}/regerar")
def regerar(sid: int, dados: Etapa, tarefas: BackgroundTasks, p: Profissional = Depends(profissional_atual),
            s: Session = Depends(sessao_bd)):
    se = _minha(s, sid, p)
    if se.estado != "concluida":
        raise HTTPException(409, "O paciente ainda não concluiu o questionário.")
    from .orquestrador import gerar_documentos
    se.docs_estado = "processando"; s.add(se); s.commit()
    tempo_real.avisar_mudanca(se, "documentos")
    tarefas.add_task(gerar_documentos, sid, dados.etapa)
    return {"ok": True}


def _texto_do_caso(s: Session, se: Sessao) -> str:
    c = _caso(s, se)
    partes = [f"Código: {se.codigo}. Etapa: {se.estado}."]
    partes += [f"{b['titulo']}: \"{b['texto']}\"" for b in c["relato"]]
    if c.get("fonte"):
        partes.append(f"Fonte do cansaço indicada no relato: {c['fonte']}.")
    sent = lexico.sentimentos(" ".join(b["texto"] for b in c["relato"]))
    if sent:
        partes.append(f"Expressões de sentimento: {sent}.")
    for x in c["ranking"]:
        partes.append(f"Sugestão {x['posicao']}: {x['nome']} (aspecto principal: {x['aspecto_principal']}).")
    if se.instrumento:
        partes.append(f"Questionário escolhido pela profissional: {instrumentos.nome(se.instrumento)}.")
    if c["estimativa"]:
        from .orquestrador import estimativa_da_sessao
        est, coer = estimativa_da_sessao(s, se)
        partes.append(f"Escores ({est['escala_texto']}): {instrumentos.tabela_texto(est)}. {est.get('faixa') or ''} {est['cortes_texto']}")
        partes.append(f"Coerência relato × respostas: {coer.get('resumo', '')}")
    a = _ultimo(s, AnaliseApoio, se.id)
    if a:
        partes.append("Análise de apoio já gerada: " + json.dumps(json.loads(a.conteudo_json), ensure_ascii=False)[:2500])
    return "\n".join(partes)


@app.post("/api/atendimentos/{sid}/assistente")
def assistente_profissional(sid: int, dados: Pergunta, p: Profissional = Depends(profissional_atual), s: Session = Depends(sessao_bd)):
    se = _minha(s, sid, p)
    caso = _texto_do_caso(s, se)
    s.commit()                                                           # nada aberto durante a chamada à IA
    r = assistentes.profissional(caso, dados.historico, dados.pergunta)
    registrar(s, sid, "assistente_profissional", "pergunta respondida", {"origem": r["origem"]}); s.commit()
    return r


@app.get("/api/historico/{codigo}")
def historico(codigo: str, p: Profissional = Depends(profissional_atual), s: Session = Depends(sessao_bd)):
    saida = []
    for se in s.exec(select(Sessao).where(Sessao.codigo == codigo, Sessao.profissional_id == p.id).order_by(Sessao.id)):
        est = _ultimo(s, Estimativa, se.id)
        if est:
            saida.append({"id": se.id, "data": se.finalizada_em or se.criada_em, "instrumento": instrumentos.nome(est.instrumento),
                          "escores": json.loads(est.escores_json)})
    return saida


# ---------------------------------------------------------------- tela do paciente (link de uso único)
def _paciente(token: str, request: Request, resposta: Response, s: Session) -> Sessao:
    se, novo = auth.sessao_do_link(s, token, request.cookies.get(COOKIE_APARELHO))
    if novo:
        resposta.set_cookie(COOKIE_APARELHO, novo, httponly=True, samesite="lax", secure=C.COOKIE_SEGURO,
                            max_age=int(C.LINK_HORAS * 3600 * 2), path="/")
    return se


def _visao_paciente(s: Session, se: Sessao) -> dict:
    """O que a tela do paciente mostra. Nunca leva escores, ranking ou documentos."""
    v = {"estado": se.estado, "etapa": {"consentimento": 0, "relato": 1, "perguntas": 1, "aguardando_escolha": 2,
                                         "questionario": 3, "concluida": 4, "risco": 4}.get(se.estado, 0),
         "voz": voz.disponivel(),
         "espera_minutos": C.ESPERA_MINUTOS}
    if se.estado == "perguntas":
        ultima = [x for x in textos(s, se.id) if x.tipo == "pergunta"][-1]
        v.update(pergunta=ultima.texto, restantes=MAX_PERGUNTAS_EXTRAS - se.perguntas_feitas)
    if se.estado == "questionario":
        v["questionario"] = instrumentos.publico(se.instrumento)
        v["rascunho"] = {"respostas": json.loads(se.rascunho_json or "{}"), "nao_se_aplica": se.rascunho_nsa}
    if se.estado == "risco":
        v["mensagem"] = seguranca.MENSAGEM
    return v


@app.get("/api/p/{token}")
def paciente_estado(token: str, request: Request, resposta: Response, s: Session = Depends(sessao_bd)):
    se = _paciente(token, request, resposta, s)
    if se.estado == "link":
        se.estado = "consentimento"; s.add(se); s.commit()
        tempo_real.avisar_mudanca(se)
    return _visao_paciente(s, se)


@app.post("/api/p/{token}/consentimento")
def consentir(token: str, request: Request, resposta: Response, s: Session = Depends(sessao_bd)):
    se = _paciente(token, request, resposta, s)
    if se.estado != "consentimento":
        raise HTTPException(409, "Esta etapa já passou.")
    se.consentimento_em, se.estado = banco.agora(), "relato"
    registrar(s, se.id, "paciente", "consentimento aceito", {"provedor": llm.provedor()})
    s.add(se); s.commit()
    tempo_real.avisar_mudanca(se)
    return _visao_paciente(s, se)


def _interromper(s: Session, se: Sessao, origem: str, motivo: str, tokens=(None, None)) -> dict:
    registrar(s, se.id, origem, "risco detectado", {"motivo": motivo}, tokens)
    se.estado, se.alerta_risco, se.docs_estado, se.finalizada_em = "risco", True, "interrompida", banco.agora()
    s.add(se); s.commit()
    tempo_real.avisar_mudanca(se, "risco")
    return _visao_paciente(s, se)


def _justificar_ranking(sid: int):
    """Em segundo plano: a IA escreve as justificativas; o painel recebe a versão final em tempo real."""
    with Session(banco.motor) as s:
        se = s.get(Sessao, sid)
        lista, origem = ranking.justificar(json.loads(se.ranking_json))
        se = s.get(Sessao, sid)
        se.ranking_json = json.dumps(lista, ensure_ascii=False)
        registrar(s, sid, "ranking", f"justificativas escritas ({origem})")
        s.add(se); s.commit()
        tempo_real.avisar_mudanca(se, "ranking")


@app.post("/api/p/{token}/relato")
def paciente_relato(token: str, dados: Texto, request: Request, resposta: Response, tarefas: BackgroundTasks,
                    s: Session = Depends(sessao_bd)):
    """Relato inicial ou resposta a uma pergunta extra. Guardião → analista → pergunta extra OU ranking para a profissional."""
    se = _paciente(token, request, resposta, s)
    if se.estado not in ("relato", "perguntas"):
        raise HTTPException(409, "Esta etapa já passou.")
    s.add(Relato(sessao_id=se.id, tipo="inicial" if se.estado == "relato" else "resposta", texto=dados.texto))
    if seguranca.risco_explicito(dados.texto):                        # Guardião: regra fixa, instantânea
        return _interromper(s, se, "guardiao", "regra fixa")
    if seguranca.risco_ambiguo(dados.texto) and not llm.ativo():       # sem IA para avaliar o contexto: por precaução
        return _interromper(s, se, "guardiao", "frase ambígua sem IA para avaliar o contexto (precaução)")
    s.commit()
    partes = _partes(s, se.id)
    a = analista.analisar(partes, se.perguntas_feitas)                 # o analista também avalia risco indireto no contexto
    if a.get("instrucoes_ignoradas"):
        registrar(s, se.id, "guardiao", "instrução ao sistema ignorada", {"frases": a["instrucoes_ignoradas"]})
    if a.get("risco"):
        return _interromper(s, se, "analista", a.get("motivo_risco") or "indicado pelo analista", a["tokens"])
    registrar(s, se.id, "analista", f"indícios ({a['modo']})", {"forcas": a["forcas"], "trechos_itens": a["trechos_itens"],
              "trechos": a.get("trechos", []), "fonte": a.get("fonte"), "trecho_fonte": a.get("trecho_fonte"),
              "linguagem": a.get("linguagem"), "resposta_desconexa": bool(a.get("resposta_desconexa"))}, a["tokens"])

    if a["pergunta"] and se.perguntas_feitas < MAX_PERGUNTAS_EXTRAS:
        se.perguntas_feitas += 1; se.estado = "perguntas"
        s.add(Relato(sessao_id=se.id, tipo="pergunta", texto=a["pergunta"]))
        s.add(se); s.commit()
        tempo_real.avisar_mudanca(se)
        return _visao_paciente(s, se)

    # sem mais perguntas: trechos do relato por tema (destaques nos documentos) e ranking para a profissional
    partes_limpas = [seguranca.mascarar_instrucoes(p) for p in partes]
    from . import bat12
    for k, it in enumerate(trechos.associar(bat12.itens_aplicados(), partes_limpas, a["trechos_itens"], a["forcas"])):
        s.add(ItemSelecionado(sessao_id=se.id, ordem=k, **it))
    insuficiente = max(a["forcas"].values() or [0]) < analista.FORCA_MINIMA
    lista = ranking.calcular(a, insuficiente)
    for x in lista:
        x["justificativa"] = ranking._padrao(x)                         # texto provisório; a IA reescreve em segundo plano
    se.ranking_json, se.relato_insuficiente, se.estado = json.dumps(lista, ensure_ascii=False), insuficiente, "aguardando_escolha"
    registrar(s, se.id, "ranking", "sugestões calculadas", {"ordem": [x["id"] for x in lista], "insuficiente": insuficiente})
    s.add(se); s.commit()
    tempo_real.avisar_mudanca(se, "ranking")
    tarefas.add_task(_justificar_ranking, se.id)
    return _visao_paciente(s, se)


@app.post("/api/p/{token}/respostas")
def paciente_respostas(token: str, dados: Respostas, request: Request, resposta: Response, tarefas: BackgroundTasks,
                       s: Session = Depends(sessao_bd)):
    se = _paciente(token, request, resposta, s)
    if se.estado != "questionario":
        raise HTTPException(409, "O questionário não está aberto.")
    try:
        est = instrumentos.calcular(se.instrumento, dados.respostas, dados.nao_se_aplica)
    except ValueError as e:
        raise HTTPException(422, str(e))
    for item, v in est["respostas"].items():
        s.add(Resposta(sessao_id=se.id, item=item, valor=v))
    s.add(Estimativa(sessao_id=se.id, instrumento=se.instrumento, escores_json=json.dumps(est["escores"], ensure_ascii=False),
                     percentis_json=json.dumps(est["percentis"], ensure_ascii=False), modelo=est["modelo"]))
    registrar(s, se.id, "questionario", "escores calculados (pontuação oficial)", {"escores": est["escores"], "modo": dados.modo})
    se.nao_se_aplica = dados.nao_se_aplica
    se.modo_aplicacao = dados.modo
    se.estado, se.docs_estado, se.finalizada_em = "concluida", "processando", banco.agora()
    s.add(se); s.commit()
    tempo_real.avisar_mudanca(se, "concluida")
    from .orquestrador import gerar_documentos
    tarefas.add_task(gerar_documentos, se.id)
    return _visao_paciente(s, se)                                       # o paciente não recebe escores


@app.put("/api/p/{token}/rascunho")
def paciente_rascunho(token: str, dados: Rascunho, request: Request, resposta: Response, s: Session = Depends(sessao_bd)):
    """Salva as respostas a cada item. Se a aba fechar, o paciente volta (ou recebe um novo link) e continua de onde parou."""
    se = _paciente(token, request, resposta, s)
    if se.estado != "questionario":
        raise HTTPException(409, "O questionário não está aberto.")
    validas = instrumentos.validar_parcial(se.instrumento, dados.respostas)
    se.rascunho_json = json.dumps(validas)
    if dados.nao_se_aplica is not None:
        se.rascunho_nsa = dados.nao_se_aplica
    s.add(se); s.commit()
    tempo_real.avisar_mudanca(se, "progresso")
    return {"ok": True, "salvas": len(validas)}


@app.post("/api/p/{token}/guia")
def paciente_guia(token: str, dados: Pergunta, request: Request, resposta: Response, s: Session = Depends(sessao_bd)):
    """Guia do paciente. A mensagem passa pelo Guardião, como o relato."""
    se = _paciente(token, request, resposta, s)
    if se.estado in ("risco",):
        return {"texto": seguranca.MENSAGEM, "origem": "guardião"}
    if seguranca.risco_explicito(dados.pergunta):
        s.add(Relato(sessao_id=se.id, tipo="guia", texto=dados.pergunta))
        _interromper(s, se, "guardiao", "mensagem ao guia")
        return {"texto": seguranca.MENSAGEM, "origem": "guardião", "risco": True}
    s.commit()
    return assistentes.guia(se.estado, dados.historico, dados.pergunta)


# ---------------------------------------------------------------- tempo real (WebSocket)
async def _manter(ws: WebSocket, canal: str):
    await tempo_real.entrar(canal, ws)
    try:
        while True:
            if await ws.receive_text() == "ping":
                await ws.send_text('{"tipo":"pong"}')
    except WebSocketDisconnect:
        pass
    finally:
        tempo_real.sair(canal, ws)


@app.websocket("/ws/p/{token}")
async def ws_paciente(ws: WebSocket, token: str):
    with Session(banco.motor) as s:
        try:
            se, _ = auth.sessao_do_link(s, token, ws.cookies.get(COOKIE_APARELHO))
        except HTTPException:
            await ws.close(code=4403); return
        canal = f"sessao:{se.id}"
    await ws.accept()
    await _manter(ws, canal)


@app.websocket("/ws/profissional")
async def ws_profissional(ws: WebSocket):
    with Session(banco.motor) as s:
        p = auth.profissional_do_token(s, ws.cookies.get(COOKIE_LOGIN))
    if not p:
        await ws.close(code=4401); return
    await ws.accept()
    await _manter(ws, f"profissional:{p.id}")


@app.websocket("/ws/voz/{token}")
async def ws_voz(ws: WebSocket, token: str):
    """Áudio do microfone → texto parcial e final (Vosk, local). Só para quem tem o link e o aparelho certos."""
    with Session(banco.motor) as s:
        try:
            auth.sessao_do_link(s, token, ws.cookies.get(COOKIE_APARELHO))
        except HTTPException:
            await ws.close(code=4403); return
    if not voz.disponivel():
        await ws.close(code=4404); return
    await ws.accept()
    rec = voz.Reconhecedor()
    try:
        while True:
            msg = await ws.receive()
            if msg.get("bytes"):
                await ws.send_text(json.dumps(rec.receber(msg["bytes"]), ensure_ascii=False))
            elif msg.get("text") == "fim":
                await ws.send_text(json.dumps(rec.terminar(), ensure_ascii=False))
            elif msg.get("type") == "websocket.disconnect":
                break
    except WebSocketDisconnect:
        pass


# ---------------------------------------------------------------- interface web (React, gerada em web/dist)
if (WEB / "assets").exists():
    app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")


# Service workers deixados no navegador por OUTROS projetos que rodaram em 127.0.0.1:8000 (ex.: um app Flutter web)
# continuam pedindo o próprio script e podem servir páginas antigas do cache. Este script os desliga e limpa o cache.
_SW_DESLIGAR = """self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil((async () => {
  for (const k of await caches.keys()) await caches.delete(k);
  await self.registration.unregister();
  for (const c of await self.clients.matchAll({type: 'window'})) c.navigate(c.url);
})()));"""


@app.get("/{caminho:path}", include_in_schema=False)
def interface(caminho: str):
    if caminho.startswith(("api/", "ws/")):
        raise HTTPException(404)
    if caminho.endswith(("service_worker.js", "service-worker.js", "sw.js")):
        return Response(_SW_DESLIGAR, media_type="application/javascript", headers={"Cache-Control": "no-store"})
    alvo = WEB / caminho
    if caminho and alvo.is_file() and WEB in alvo.resolve().parents:
        return FileResponse(alvo)
    if "." in caminho.rsplit("/", 1)[-1]:                       # arquivo que não existe: 404, nunca a página no lugar
        raise HTTPException(404)
    if (WEB / "index.html").exists():
        return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-store"})
    return HTMLResponse("<p>Interface ainda não gerada. Rode <code>npm run build</code> em <code>web/</code>.</p>")
