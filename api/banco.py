"""Banco SQLite com SQLModel: contas, aplicações, relatos, respostas, escores, documentos e registro interno."""
import json
from datetime import datetime
from typing import Optional

from sqlmodel import Field, Session, SQLModel, create_engine, select

from .config import BANCO

from sqlalchemy import event

# timeout: espera até 30 s por uma gravação em andamento, em vez de falhar em 5 s
motor = create_engine(f"sqlite:///{BANCO}", connect_args={"check_same_thread": False, "timeout": 30})


@event.listens_for(motor, "connect")
def _modo_wal(conexao, _):
    """WAL: leituras não esperam as gravações, e gravações curtas não travam o app."""
    cur = conexao.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA busy_timeout=30000")
    cur.close()


def agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Profissional(SQLModel, table=True):
    """Conta da profissional. A senha nunca é guardada: só o hash (scrypt, com sal próprio)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    email: str = Field(index=True, unique=True)
    nome: str
    crp: str = ""
    senha_hash: str
    criada_em: str = Field(default_factory=agora)


class Login(SQLModel, table=True):
    """Sessão de login (cookie httpOnly). Guardamos só o hash do token."""
    id: Optional[int] = Field(default=None, primary_key=True)
    profissional_id: int = Field(foreign_key="profissional.id")
    token_hash: str = Field(index=True, unique=True)
    expira_em: str
    criado_em: str = Field(default_factory=agora)


class Sessao(SQLModel, table=True):
    """Uma aplicação. O paciente entra por um link de uso único; o sistema guarda só o código, nunca o nome.
    estado: link → consentimento → relato → perguntas → aguardando_escolha → questionario → concluida
            (ou risco, ou expirada)"""
    id: Optional[int] = Field(default=None, primary_key=True)
    codigo: str
    profissional_id: Optional[int] = Field(default=None, foreign_key="profissional.id")
    estado: str = "link"
    perguntas_feitas: int = 0
    link_hash: Optional[str] = Field(default=None, index=True)   # hash do token do link (o token em si não fica no banco)
    link_expira_em: Optional[str] = None
    dispositivo: Optional[str] = None            # primeiro aparelho que abriu o link: outro aparelho não entra
    consentimento_em: Optional[str] = None
    ranking_json: str = "[]"                     # sugestões de questionário (a decisão é da profissional)
    instrumento: Optional[str] = None            # escolhido pela profissional: bat12, copenhagen ou oldenburg
    escolhido_em: Optional[str] = None
    nao_se_aplica: bool = False                  # Copenhagen: a pessoa não atende pessoas (escala de clientes fora)
    relato_insuficiente: bool = False
    alerta_risco: bool = False
    docs_estado: str = "aguardando"              # aguardando → processando → resumo → pronto (ou parcial/erro)
    visto: bool = False
    finalizada_em: Optional[str] = None
    arquivada: bool = False
    rascunho_json: str = "{}"                     # respostas do questionário salvas a cada item (fechar a aba não perde nada)
    rascunho_nsa: Optional[bool] = None           # Copenhagen: resposta já dada a "você atende pessoas?"
    modo_aplicacao: str = "tela"                  # tela | voz_leitura (lido em voz alta) | voz (lido e respondido por voz)
    criada_em: str = Field(default_factory=agora)


class Relato(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    sessao_id: int = Field(foreign_key="sessao.id")
    tipo: str                                    # "inicial", "pergunta" ou "resposta"
    texto: str
    criado_em: str = Field(default_factory=agora)


class ItemSelecionado(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    sessao_id: int = Field(foreign_key="sessao.id")
    ordem: int
    item: str
    dimensao: str
    motivo: str
    # trecho do relato ligado ao item (palavras exatas da pessoa) e onde ele está
    trecho: Optional[str] = None
    parte: Optional[int] = None                  # 0 = relato inicial; 1 e 2 = respostas às perguntas extras
    inicio: Optional[int] = None
    fim: Optional[int] = None
    forca: Optional[str] = None                  # "forte" ou "moderada"
    expressao: Optional[str] = None              # expressão da base que mais se parece com o trecho
    origem_trecho: Optional[str] = None          # "agente" ou "busca"


class Resposta(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    sessao_id: int = Field(foreign_key="sessao.id")
    item: str
    valor: int


class Estimativa(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    sessao_id: int = Field(foreign_key="sessao.id")
    escores_json: str                            # {"Exaustão": 3.2, ...}
    percentis_json: str
    modelo: str
    instrumento: str = "bat12"
    criada_em: str = Field(default_factory=agora)


class Relatorio(SQLModel, table=True):
    """Resumo de pré-consulta. Guarda as seções; o HTML é montado na hora (com a conclusão atual)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    sessao_id: int = Field(foreign_key="sessao.id")
    secoes_json: str
    fontes_json: str
    checagens_json: str
    origem: str = "código"
    criado_em: str = Field(default_factory=agora)


class Conclusao(SQLModel, table=True):
    """Escrita só pela profissional. O LLM nunca lê nem escreve este campo."""
    id: Optional[int] = Field(default=None, primary_key=True)
    sessao_id: int = Field(foreign_key="sessao.id", unique=True)
    texto: str
    profissional_nome: str                       # a identificação da profissional entra na assinatura
    profissional_crp: str
    atualizada_em: str = Field(default_factory=agora)


class AnaliseApoio(SQLModel, table=True):
    """Análise de apoio à profissional, gerada por IA a partir do resumo e da literatura (RAG)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    sessao_id: int = Field(foreign_key="sessao.id")
    conteudo_json: str
    fontes_json: str
    checagens_json: str
    revisao_json: str = "{}"
    origem: str = "código"
    criado_em: str = Field(default_factory=agora)


class Evento(SQLModel, table=True):
    """Tudo o que agentes, RAG e modelos fizeram: alimenta o raio-X do painel."""
    id: Optional[int] = Field(default=None, primary_key=True)
    sessao_id: int = Field(foreign_key="sessao.id")
    origem: str                                  # seguranca, analista, rag_itens, bat12, relator, validacao
    descricao: str
    dados_json: str = "{}"
    tokens_entrada: Optional[int] = None
    tokens_saida: Optional[int] = None
    criado_em: str = Field(default_factory=agora)


class Artigo(SQLModel, table=True):
    """Cache dos artigos do PubMed e das traduções: um artigo já traduzido não gasta cota de novo."""
    pmid: str = Field(primary_key=True)
    titulo: str
    resumo: str
    ano: Optional[str] = None
    revista: Optional[str] = None
    autores: Optional[str] = None
    tipo: Optional[str] = None                   # ex.: "Review", "Systematic Review"
    dimensoes: str = ""                          # dimensões para as quais o artigo já apareceu (busca sem internet)
    titulo_pt: Optional[str] = None
    resumo_pt: Optional[str] = None
    traducao_origem: Optional[str] = None        # "Google Translate", modelo de IA ou "não traduzido"
    traducao_revisao_json: str = "{}"
    atualizado_em: str = Field(default_factory=agora)


class MensagemAgente(SQLModel, table=True):
    """Mensagens trocadas entre os agentes (linha do tempo mostrada à profissional e na apresentação)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    sessao_id: int = Field(foreign_key="sessao.id")
    de: str
    para: str
    texto: str
    dados_json: str = "{}"
    criado_em: str = Field(default_factory=agora)


VERSAO_ESQUEMA = 10
# Migrações sem perder dados: versão de origem → comandos que levam à seguinte.
MIGRACOES = {8: ["ALTER TABLE sessao ADD COLUMN rascunho_json VARCHAR NOT NULL DEFAULT '{}'",
                 "ALTER TABLE sessao ADD COLUMN rascunho_nsa BOOLEAN"],
             9: ["ALTER TABLE sessao ADD COLUMN modo_aplicacao VARCHAR NOT NULL DEFAULT 'tela'"]}


def criar_tabelas():
    """Cria as tabelas. Se o banco for de uma versão antiga do protótipo, guarda uma cópia e recomeça."""
    import os
    import sqlite3
    import time
    if os.path.exists(BANCO):
        with sqlite3.connect(BANCO) as c:
            versao = c.execute("PRAGMA user_version").fetchone()[0]
            while versao in MIGRACOES and versao < VERSAO_ESQUEMA:   # atualiza no lugar, sem perder atendimentos
                for cmd in MIGRACOES[versao]:
                    c.execute(cmd)
                versao += 1
                c.execute(f"PRAGMA user_version = {versao}")
        if versao == VERSAO_ESQUEMA:
            pass
        else:                                    # versões anteriores tinham outro fluxo (sem login nem link): não são compatíveis
            motor.dispose()
            os.replace(BANCO, f"{BANCO}.antigo_{int(time.time())}")
    SQLModel.metadata.create_all(motor)
    with sqlite3.connect(BANCO) as c:
        c.execute(f"PRAGMA user_version = {VERSAO_ESQUEMA}")


def registrar(s: Session, sessao_id: int, origem: str, descricao: str, dados=None, tokens=(None, None)):
    s.add(Evento(sessao_id=sessao_id, origem=origem, descricao=descricao,
                 dados_json=json.dumps(dados or {}, ensure_ascii=False), tokens_entrada=tokens[0], tokens_saida=tokens[1]))


def mensagem(s: Session, sessao_id: int, de: str, para: str, texto: str, dados=None):
    s.add(MensagemAgente(sessao_id=sessao_id, de=de, para=para, texto=texto, dados_json=json.dumps(dados or {}, ensure_ascii=False)))


def textos(s: Session, sessao_id: int, tipo: Optional[str] = None):
    q = select(Relato).where(Relato.sessao_id == sessao_id)
    if tipo:
        q = q.where(Relato.tipo == tipo)
    return list(s.exec(q.order_by(Relato.id)))
