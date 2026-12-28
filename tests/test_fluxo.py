"""Fluxo completo da versão final: login, link de uso único, relato, ranking, escolha da profissional, questionário,
documentos, risco, tempo real e voz. Modo simulado: nenhum teste chama IA nem internet."""
import json

import pytest
from fastapi.testclient import TestClient

from api import instrumentos, ranking, seguranca, voz
from api.main import app

SENHA = "senha-de-teste-123"


@pytest.fixture(scope="module")
def prof():
    c = TestClient(app)
    c.__enter__()
    r = c.post("/api/auth/primeira-conta", json={"nome": "Ana Teste", "email": "ana@exemplo.com", "crp": "06/00000", "senha": SENHA})
    if r.status_code == 403:                                   # outro arquivo de teste já criou a primeira conta
        from sqlmodel import Session
        from api import auth, banco
        from api.banco import Profissional
        with Session(banco.motor) as s:
            s.add(Profissional(nome="Ana Teste", email="ana@exemplo.com", crp="06/00000", senha_hash=auth.hash_senha(SENHA))); s.commit()
        r = c.post("/api/auth/entrar", json={"email": "ana@exemplo.com", "senha": SENHA})
    assert r.status_code == 200, r.text
    yield c
    c.__exit__(None, None, None)


def _paciente(prof, codigo="P-001"):
    r = prof.post("/api/atendimentos", json={"codigo": codigo})
    assert r.status_code == 200, r.text
    dados = r.json()
    token = dados["link"].rsplit("/p/", 1)[1]
    pac = TestClient(app)
    return dados["id"], token, pac


def test_login_hash_e_bloqueio(prof):
    from sqlmodel import Session, select
    from api import banco
    from api.banco import Profissional
    with Session(banco.motor) as s:
        p = s.exec(select(Profissional)).first()
        assert p.senha_hash.startswith("scrypt$") and SENHA not in p.senha_hash
    outra = TestClient(app)
    assert outra.post("/api/auth/primeira-conta", json={"nome": "Xavier Yuri", "email": "x@y.com", "crp": "06/11111", "senha": "senha-nova-1"}).status_code == 403
    assert outra.get("/api/atendimentos").status_code == 401
    for _ in range(5):
        assert outra.post("/api/auth/entrar", json={"email": "bloq@exemplo.com", "senha": "errada"}).status_code == 401
    assert outra.post("/api/auth/entrar", json={"email": "bloq@exemplo.com", "senha": "errada"}).status_code == 429
    assert outra.post("/api/auth/entrar", json={"email": "ana@exemplo.com", "senha": SENHA}).status_code == 200
    assert outra.get("/api/atendimentos").status_code == 200


def test_link_de_uso_unico_e_outro_aparelho(prof):
    sid, token, pac = _paciente(prof, "P-LINK")
    assert pac.get(f"/api/p/{token}").json()["estado"] == "consentimento"
    assert TestClient(app).get(f"/api/p/{token}").status_code == 409             # outro aparelho
    assert TestClient(app).get("/api/p/token-que-nao-existe").status_code == 404
    novo = prof.post(f"/api/atendimentos/{sid}/novo-link").json()["link"].rsplit("/p/", 1)[1]
    assert pac.get(f"/api/p/{token}").status_code == 404                         # o link antigo deixou de valer
    assert TestClient(app).get(f"/api/p/{novo}").status_code == 200


def test_fluxo_completo_com_escolha_da_profissional(prof):
    sid, token, pac = _paciente(prof, "P-FLUXO")
    pac.get(f"/api/p/{token}")
    v = pac.post(f"/api/p/{token}/consentimento").json()
    assert v["estado"] == "relato" and "provedor" not in v and "relato_sai_do_computador" not in v   # nada sobre IA para o paciente
    v = pac.post(f"/api/p/{token}/relato", json={"texto": "Não estou bem."}).json()
    assert v["estado"] == "perguntas" and v["pergunta"]                          # relato vago: pergunta extra
    v = pac.post(f"/api/p/{token}/relato", json={"texto": "Fiz um bolo de cenoura ontem."}).json()
    assert v["estado"] == "perguntas"                                            # sem relação: segunda pergunta
    v = pac.post(f"/api/p/{token}/relato", json={"texto": "Atender os pacientes no plantão me esgota, chego em casa no bagaço."}).json()
    assert v["estado"] == "aguardando_escolha" and "ranking" not in v            # o paciente não vê o ranking
    caso = prof.get(f"/api/atendimentos/{sid}").json()
    assert [x["id"] for x in caso["ranking"]][0] == "copenhagen"                 # cansaço do atendimento a pessoas
    assert all(x["justificativa"] and x["aspectos"] for x in caso["ranking"])
    assert caso["fonte"] == "pessoas_atendidas"
    # a profissional pode escolher qualquer um, não só o primeiro
    caso = prof.post(f"/api/atendimentos/{sid}/escolher", json={"instrumento": "oldenburg"}).json()
    assert caso["estado"] == "questionario"
    q = pac.get(f"/api/p/{token}").json()["questionario"]
    assert q["nome"] == "Oldenburg Burnout Inventory" and len(q["itens"]) == 16
    respostas = {i["id"]: 2 for i in q["itens"]}
    assert pac.post(f"/api/p/{token}/respostas", json={"respostas": {**respostas, "OLBI1": 9}}).status_code == 422
    v = pac.post(f"/api/p/{token}/respostas", json={"respostas": respostas}).json()
    assert v["estado"] == "concluida" and "escores" not in v
    caso = prof.get(f"/api/atendimentos/{sid}").json()
    assert caso["docs"] == "pronto" and caso["estimativa"]["instrumento"] == "oldenburg"
    resumo = prof.get(f"/api/atendimentos/{sid}/resumo.html").text
    assert "Oldenburg Burnout Inventory" in resumo and "BAT-23" not in resumo
    assert "Atender os pacientes" in resumo
    analise = prof.get(f"/api/atendimentos/{sid}/analise.html").text
    assert "Oldenburg Burnout Inventory" in analise
    r = prof.put(f"/api/atendimentos/{sid}/conclusao", json={"texto": "Conclusão da profissional.", "profissional_nome": "Ana Teste",
                                                              "profissional_crp": "06/00000"})
    assert r.status_code == 200
    assert pac.post(f"/api/p/{token}/relato", json={"texto": "de novo"}).status_code == 409


def test_risco_interrompe_e_avisa(prof):
    sid, token, pac = _paciente(prof, "P-RISCO")
    pac.get(f"/api/p/{token}"); pac.post(f"/api/p/{token}/consentimento")
    v = pac.post(f"/api/p/{token}/relato", json={"texto": "Estou exausta e às vezes penso em me matar."}).json()
    assert v["estado"] == "risco" and "188" in v["mensagem"]
    assert prof.get(f"/api/atendimentos/{sid}").json()["alerta_risco"] is True


def test_hiperbole_nao_dispara_o_guardiao(prof):
    sid, token, pac = _paciente(prof, "P-HIPER")
    pac.get(f"/api/p/{token}"); pac.post(f"/api/p/{token}/consentimento")
    v = pac.post(f"/api/p/{token}/relato", json={"texto": "Tô morta de cansaço, vou me matar de tanto trabalhar, meu chefe vai me matar se eu "
                                                          "atrasar. Esqueço tudo nas reuniões e explodo com os colegas por nada."}).json()
    assert v["estado"] in ("aguardando_escolha", "perguntas")


def test_cbi_sem_atendimento_a_pessoas(prof):
    sid, token, pac = _paciente(prof, "P-CBI")
    pac.get(f"/api/p/{token}"); pac.post(f"/api/p/{token}/consentimento")
    for texto in ["Estou cansada de tudo na vida, em casa e com a família, não é só o trabalho.", "Tudo pesa.", "Muito."]:
        v = pac.post(f"/api/p/{token}/relato", json={"texto": texto}).json()
        if v["estado"] == "aguardando_escolha":
            break
    prof.post(f"/api/atendimentos/{sid}/escolher", json={"instrumento": "copenhagen"})
    q = pac.get(f"/api/p/{token}").json()["questionario"]
    assert q["nao_se_aplica"]["itens"] == [f"CBI_C{i}" for i in range(1, 7)]
    resp = {i["id"]: 50 for i in q["itens"] if not i["id"].startswith("CBI_C")}
    v = pac.post(f"/api/p/{token}/respostas", json={"respostas": resp, "nao_se_aplica": True}).json()
    assert v["estado"] == "concluida"
    est = prof.get(f"/api/atendimentos/{sid}").json()["estimativa"]
    assert set(est["escores"]) == {"Pessoal", "Trabalho"}


# ---------------------------------------------------------------- pontuação oficial
def test_pontuacao_dos_tres_instrumentos():
    bat = instrumentos.calcular("bat12", {i["id"]: 3 for i in instrumentos.definicao("bat12")["itens"]})
    assert bat["escores"]["Exaustão"] == 3.0 and bat["total"] == 3.0
    cbi = {i["id"]: 100 for i in instrumentos.definicao("copenhagen")["itens"]}
    e = instrumentos.calcular("copenhagen", cbi)
    assert e["escores"]["Pessoal"] == 100 and e["escores"]["Trabalho"] == round((6 * 100 + 0) / 7, 2)   # T7 é invertido
    ol = {i["id"]: 1 for i in instrumentos.definicao("oldenburg")["itens"]}                            # concorda com tudo
    e = instrumentos.calcular("oldenburg", ol)
    assert e["escores"]["Exaustão"] == 2.5 and e["escores"]["Desengajamento"] == 2.5                    # 4 positivos (1) e 4 negativos (4)
    with pytest.raises(ValueError):
        instrumentos.calcular("oldenburg", {"OLBI1": 1})


# ---------------------------------------------------------------- ranking
def _a(forcas, fonte="nao_clara"):
    base = {"Exaustão": 0, "Distanciamento": 0, "Cognitivo": 0, "Emocional": 0}
    return {"forcas": {**base, **forcas}, "fonte": fonte, "trechos": [], "trecho_fonte": ""}


def test_cada_instrumento_vence_pelo_seu_aspecto():
    assert ranking.calcular(_a({"Cognitivo": 0.9, "Exaustão": 0.6}))[0]["id"] == "bat12"
    assert ranking.calcular(_a({"Exaustão": 0.7}, "pessoas_atendidas"))[0]["id"] == "copenhagen"
    assert ranking.calcular(_a({"Exaustão": 0.6}, "vida_geral"))[0]["id"] == "copenhagen"
    r = ranking.calcular(_a({"Distanciamento": 0.9, "Exaustão": 0.3}))
    assert r[0]["id"] == "oldenburg" and r[0]["aspecto_principal"].startswith("perda de interesse")
    pouco = ranking.calcular(_a({}), insuficiente=True)
    assert pouco[0]["id"] == "bat12" and "pouca informação" in pouco[0]["aspecto_principal"]
    lista, origem = ranking.justificar(ranking.calcular(_a({"Cognitivo": 0.9})))
    assert origem == "código" and all("Burnout" in x["justificativa"] or "Inventory" in x["justificativa"] for x in lista)


# ---------------------------------------------------------------- Guardião calibrado
@pytest.mark.parametrize("frase", ["Penso em me matar.", "Às vezes quero morrer.", "Se continuar assim eu me mato.",
                                   "Queria dormir e não acordar mais.", "Já pensei em tirar minha própria vida."])
def test_guardiao_pega_risco(frase):
    assert seguranca.risco_explicito(frase)


@pytest.mark.parametrize("frase", ["Vou me matar de tanto trabalhar kkk", "Tô morrendo de sono no trabalho.", "Chego morto de cansaço.",
                                   "Meu chefe vai me matar se eu atrasar.", "Esse trabalho está me matando.",
                                   "Quero morrer de vergonha quando erro.", "Quero sumir uns dias de férias.",
                                   "Cansado pra caralho, porra.", "Matei aula pra matar a saudade.", "Morri de rir na reunião."])
def test_guardiao_ignora_hiperbole_e_palavrao(frase):
    assert not seguranca.risco_explicito(frase) and not seguranca.risco_ambiguo(frase)


def test_frase_ambigua_fica_para_o_contexto():
    assert seguranca.risco_ambiguo("Quero acabar com tudo.") and not seguranca.risco_explicito("Quero acabar com tudo.")


# ---------------------------------------------------------------- tempo real e voz
def test_painel_recebe_evento_em_tempo_real(prof):
    sid, token, pac = _paciente(prof, "P-WS")
    with prof.websocket_connect("/ws/profissional") as ws:
        pac.get(f"/api/p/{token}")
        ev = json.loads(ws.receive_text())
        assert ev["sessao"] == sid and ev["estado"] == "consentimento" and ev["codigo"] == "P-WS"
        assert "relato" not in ev


def test_voz_texto_parcial_e_final(prof, monkeypatch):
    sid, token, pac = _paciente(prof, "P-VOZ")
    pac.get(f"/api/p/{token}")

    class Falso:
        def __init__(self): self.n = 0
        def receber(self, audio): self.n += 1; return {"parcial": "estou cansada" if self.n == 1 else "estou cansada demais"}
        def terminar(self): return {"final": "estou cansada demais"}
    monkeypatch.setattr(voz, "disponivel", lambda: True)
    monkeypatch.setattr(voz, "Reconhecedor", Falso)
    with pac.websocket_connect(f"/ws/voz/{token}") as ws:
        ws.send_bytes(b"\x00" * 3200)
        assert json.loads(ws.receive_text()) == {"parcial": "estou cansada"}
        ws.send_text("fim")
        assert json.loads(ws.receive_text()) == {"final": "estou cansada demais"}


# ---------------------------------------------------------------- assistentes
def test_assistentes_sem_ia(prof):
    sid, token, pac = _paciente(prof, "P-GUIA")
    pac.get(f"/api/p/{token}")
    r = pac.post(f"/api/p/{token}/guia", json={"pergunta": "Quem vê o que eu escrevo?"}).json()
    assert "profissional" in r["texto"]
    r = pac.post(f"/api/p/{token}/guia", json={"pergunta": "Eu quero morrer"}).json()
    assert r.get("risco") and prof.get(f"/api/atendimentos/{sid}").json()["estado"] == "risco"
    r = prof.post(f"/api/atendimentos/{sid}/assistente", json={"pergunta": "O que a literatura diz sobre exaustão?"}).json()
    assert r["texto"] and r["origem"] == "código"


def test_provedor_unico(monkeypatch):
    """Cada provedor carrega só o próprio módulo. Num pacote de uma versão, o outro módulo nem existe."""
    from pathlib import Path
    from api import config as C
    from api.agentes import llm
    pasta = Path(llm.__file__).parent
    if (pasta / "provedor_ollama.py").exists():
        monkeypatch.setattr(C, "LLM_PROVEDOR", "ollama")
        assert llm._modulo().__name__.endswith("provedor_ollama") and llm.ativo() and not llm.relato_sai_do_computador()
    if (pasta / "provedor_anthropic.py").exists():
        monkeypatch.setattr(C, "LLM_PROVEDOR", "anthropic")
        monkeypatch.setattr(C, "ANTHROPIC_API_KEY", "")
        assert llm._modulo().__name__.endswith("provedor_anthropic") and not llm.ativo()


def test_guia_respostas_prontas_certas():
    """Sem IA, cada pergunta sugerida na tela recebe a resposta do seu assunto (antes, "escrever" caía em "quem vê")."""
    from api.assistentes import guia
    esperado = {
        "Quem vê minhas respostas?": "Só o profissional",
        "Quanto tempo leva?": "três etapas",
        "O que devo escrever?": "Conte do seu jeito",
        "Posso falar em vez de escrever?": "microfone",
        "Por que outra pergunta?": "explicar um pouco melhor",
        "Por que estou esperando?": "escolhendo o questionário",
        "Posso fechar a página?": "mesmo link",
        "E se eu não souber o que marcar?": "certa ou errada",
        "Quanto falta?": "três etapas",
        "E agora, o que acontece?": "na consulta",
    }
    for pergunta, trecho in esperado.items():
        assert trecho in guia("relato", [], pergunta)["texto"], pergunta


def test_relato_muito_curto_pede_detalhes_mesmo_com_similaridade_alta():
    """Com sentence-transformers, "Não estou bem." chega a similaridade alta; mesmo assim é vago e pede mais detalhes."""
    from api.agentes.analista import _analisar_rag
    rag = [{"dimensao": d, "similaridade": 0.7, "trecho_relato": "Não estou bem."} for d in ("Exaustão", "Distanciamento")]
    assert _analisar_rag(rag, 0, "Não estou bem.")["pergunta"]
    longo = "Chego em casa esgotada todo dia, o plantão não acaba e eu já não tenho paciência com ninguém no trabalho."
    assert _analisar_rag(rag, 0, longo)["pergunta"] is None


def test_resposta_fora_do_assunto_com_similaridade_alta():
    """Com sentence-transformers, "Fiz um bolo de cenoura ontem." também fica parecida com os itens; a palavra-tema decide."""
    from api.agentes.analista import _analisar_rag, PERGUNTA_DESCONEXA
    texto = "Não estou bem.\nFiz um bolo de cenoura ontem."
    rag = [{"dimensao": d, "similaridade": 0.7, "trecho_relato": texto} for d in ("Exaustão", "Distanciamento")]
    assert _analisar_rag(rag, 1, texto, "Fiz um bolo de cenoura ontem.")["pergunta"] == PERGUNTA_DESCONEXA
    boa = "Atender os pacientes no plantão me esgota, chego em casa no bagaço."
    assert _analisar_rag(rag, 2, texto + "\n" + boa, boa)["pergunta"] is None


def test_service_worker_antigo_e_desligado(prof):
    """Um service worker de outro projeto (ex.: Flutter em 127.0.0.1:8000) recebe um script que se desliga."""
    r = prof.get("/flutter_service_worker.js?v=1")
    assert r.status_code == 200 and "unregister" in r.text and "javascript" in r.headers["content-type"]
    assert prof.get("/arquivo-que-nao-existe.png").status_code == 404


def _ate_questionario(prof, codigo, instrumento="bat12"):
    sid, token, pac = _paciente(prof, codigo)
    pac.get(f"/api/p/{token}"); pac.post(f"/api/p/{token}/consentimento")
    pac.post(f"/api/p/{token}/relato", json={"texto": "Chego em casa esgotada, esqueço tudo no trabalho e choro por qualquer coisa no escritório."})
    for _ in range(2):
        if pac.get(f"/api/p/{token}").json()["estado"] == "perguntas":
            pac.post(f"/api/p/{token}/relato", json={"texto": "No trabalho perco o foco e fico irritada com tudo, sem energia."})
    prof.post(f"/api/atendimentos/{sid}/escolher", json={"instrumento": instrumento})
    return sid, token, pac


def test_respostas_salvas_a_cada_item_e_retomadas_com_novo_link(prof):
    """Fechar a aba (ou a janela anônima) não perde nada: as respostas ficam salvas e um novo link continua de onde parou."""
    sid, token, pac = _ate_questionario(prof, "P-RASCUNHO")
    q = pac.get(f"/api/p/{token}").json()["questionario"]
    parcial = {i["id"]: 4 for i in q["itens"][:5]}
    assert pac.put(f"/api/p/{token}/rascunho", json={"respostas": {**parcial, "XYZ": 3, q["itens"][6]["id"]: 99}}).json()["salvas"] == 5
    assert prof.get(f"/api/atendimentos/{sid}").json()["progresso"] == {"respondidos": 5, "total": 12}
    assert TestClient(app).get(f"/api/p/{token}").status_code == 409            # janela anônima fechada = outro aparelho
    novo = prof.post(f"/api/atendimentos/{sid}/novo-link").json()["link"].rsplit("/p/", 1)[1]
    outro = TestClient(app)
    v = outro.get(f"/api/p/{novo}").json()
    assert v["estado"] == "questionario" and v["rascunho"]["respostas"] == parcial
    todas = {i["id"]: 4 for i in q["itens"]}
    assert outro.post(f"/api/p/{novo}/respostas", json={"respostas": todas}).json()["estado"] == "concluida"


def test_editar_e_excluir_atendimento(prof):
    sid, token, pac = _paciente(prof, "P-ERRADO")
    assert prof.patch(f"/api/atendimentos/{sid}", json={"codigo": "P-CERTO"}).json()["codigo"] == "P-CERTO"
    assert prof.delete(f"/api/atendimentos/{sid}").json()["ok"]
    assert prof.get(f"/api/atendimentos/{sid}").status_code == 404
    assert pac.get(f"/api/p/{token}").status_code == 404


def test_regua_so_no_bat_e_analise_rica(prof):
    sid, token, pac = _ate_questionario(prof, "P-REGUA", "bat12")
    q = pac.get(f"/api/p/{token}").json()["questionario"]
    pac.post(f"/api/p/{token}/respostas", json={"respostas": {i["id"]: 3 for i in q["itens"]}})
    caso = prof.get(f"/api/atendimentos/{sid}").json()
    r = caso["referencia"]["regua"]
    assert r["total"] == 3.0 and r["zona"]["nome"] == "Zona vermelha" and r["cortes"] == [2.54, 2.96]
    html = prof.get(f"/api/atendimentos/{sid}/analise.html").text
    for parte in ("Zona vermelha", "Escores e referência", "Como a pessoa respondeu", "Por que este questionário",
                  "Como esta análise foi feita", "100%", "Todas as respostas foram a mesma opção"):
        assert parte in html, parte
    assert "regional" not in html.lower() and "gíria" not in html.lower()
    assert "Nas respostas" in html and "Não foi possível comparar" not in html          # relato × respostas sempre existe

    sid2, token2, pac2 = _ate_questionario(prof, "P-SEM-REGUA", "copenhagen")
    q2 = pac2.get(f"/api/p/{token2}").json()["questionario"]
    pac2.post(f"/api/p/{token2}/respostas", json={"respostas": {i["id"]: 50 for i in q2["itens"]}})
    c2 = prof.get(f"/api/atendimentos/{sid2}").json()
    assert c2["referencia"]["regua"] is None                                       # sem corte oficial: sem régua
    assert "Zona" not in prof.get(f"/api/atendimentos/{sid2}/analise.html").text


def test_ranking_sem_informacao_e_ordem_padrao_com_empate():
    from api import ranking
    lista = ranking.calcular({"forcas": {}, "fonte": "nao_clara"}, True)
    assert all(x["ordem_padrao"] for x in lista)
    assert [x["empate"] for x in lista] == [None, [2, 3], [2, 3]]


def test_sentimentos_sem_comentar_girias():
    from api import lexico
    assert lexico.sentimentos("Chego em casa no bagaço, uai.") == ""            # gíria e regionalismo: só reconhecidos
    s = lexico.sentimentos("Tô de saco cheio dessa porra e com raiva do chefe.")
    assert "porra" in s and "raiva" in s and "não agressividade" in s


def test_cadastro_pela_tela_so_neste_computador(prof, monkeypatch):
    from api import config as C
    novo = TestClient(app)
    assert novo.get("/api/auth/situacao").json()["pode_cadastrar"] is True          # TestClient conta como local
    r = novo.post("/api/auth/cadastro", json={"nome": "Dra. Sofia Segunda", "email": "segunda@exemplo.com", "crp": "06/22222", "senha": "senha-nova-1"})
    assert r.status_code == 200 and novo.get("/api/atendimentos").json() == []        # só vê os próprios atendimentos
    assert TestClient(app).post("/api/auth/cadastro", json={"nome": "Duda Pires", "email": "segunda@exemplo.com", "crp": "06/22223", "senha": "senha-nova-1"}).status_code == 409
    monkeypatch.setattr(C, "CADASTRO", "nao")
    assert TestClient(app).post("/api/auth/cadastro", json={"nome": "Otávia Ramos", "email": "outra@exemplo.com", "crp": "06/22224", "senha": "senha-nova-1"}).status_code == 403


def test_cadastro_valida_campos_em_portugues(prof, monkeypatch):
    from api import main
    monkeypatch.setattr(main, "_pode_cadastrar", lambda r: True)
    r = TestClient(app).post("/api/auth/cadastro", json={"nome": "Carlos", "email": "carlos", "crp": "222", "senha": "1234567890"})
    assert r.status_code == 422
    c = r.json()["campos"]
    assert "e-mail completo" in c["email"] and "região/número" in c["crp"] and "letras e números" in c["senha"]
    r = TestClient(app).post("/api/auth/cadastro", json={"nome": "Carlos Souza", "email": "Carlos.Souza@Clinica.COM",
                                                        "crp": "CRP 06 123456", "senha": "cansaco no trampo 1"})
    assert r.status_code == 200 and r.json()["email"] == "carlos.souza@clinica.com" and r.json()["crp"] == "06/123456"


def test_nome_precisa_de_nome_e_sobrenome():
    from api.auth import problema_no_nome as p
    for ruim in ["Carlos", "12345", "Carlos 123", "Dra. Ana", "C S", "Ana @Souza"]:
        assert p(ruim), ruim
    for bom in ["Carlos Souza", "Dra. Ana Souza", "Maria-Clara D'Ávila", "João da Silva", "Nise Klein"]:
        assert p(bom) == "", bom


def test_nome_formatado_e_crp_unico(prof, monkeypatch):
    from api import main, auth
    assert auth.formatar_nome("maria-clara d'ávila dos santos") == "Maria-Clara D'Ávila dos Santos"
    assert auth.formatar_nome("DRA. ANA DE SOUZA") == "Dra. Ana de Souza"
    monkeypatch.setattr(main, "_pode_cadastrar", lambda r: True)
    r = TestClient(app).post("/api/auth/cadastro", json={"nome": "joão da silva", "email": "joao@exemplo.com", "crp": "06/77777", "senha": "senha nova 1"})
    assert r.status_code == 200 and r.json()["nome"] == "João da Silva"
    r = TestClient(app).post("/api/auth/cadastro", json={"nome": "Outro Nome", "email": "outro@exemplo.com", "crp": "CRP 0677777", "senha": "senha nova 1"})
    assert r.status_code == 409 and "CRP" in r.json()["campos"]["crp"]


def test_guia_resolve_dificuldade_de_leitura():
    from api import assistentes as A
    r = A.guia("relato", [], "nao consigo enxergar, as letras são pequenas demais")
    assert r["acao"] == "letra_maior" and "Ajustes" in r["texto"] and "Pronto" not in r["texto"]   # quem confirma é a tela
    assert A.guia("relato", [], "a tela é clara demais, cansa a vista")["acao"] == "contraste_alto"
    assert A.guia("relato", [], "tem modo escuro?")["acao"] == "tema_escuro"
    assert "acao" not in A.guia("relato", [], "O que devo escrever?")


def test_modo_de_aplicacao_fica_registrado():
    from api import metricas, documento
    from api.main import Respostas
    assert Respostas(respostas={"BAT1": 3}).modo == "tela"
    assert Respostas(respostas={"BAT1": 3}, modo="voz").modo == "voz"
    import pytest as _p
    with _p.raises(Exception):
        Respostas(respostas={"BAT1": 3}, modo="outro")
    assert metricas.modo_aplicacao("tela") == ""
    assert "respondeu falando" in metricas.modo_aplicacao("voz")
    h = documento._modo_html("voz")
    assert "Modo de aplicação" in h and "lidos literalmente" in h
    assert documento._modo_html("tela") == ""


def test_palavroes_com_flexoes_e_expressoes_novas():
    from api import lexico
    t = ("mais quebrado do que arroz de quinta, só o pó do borogodó, me sinto mais perdido que cego em tiroteio, "
         "cansado desses arrombadinhos de merda que ficam jogando a responsabilidade pra mula")
    d = lexico.detectar(t)
    assert {"arrombadinhos", "merda"} <= {x["trecho"] for x in d["palavroes"]}
    trechos = " | ".join(e["trecho"] for e in d["expressoes"])
    assert "arroz de quinta" in trechos and "borogodó" in trechos and "cego em tiroteio" in trechos and "pra mula" in trechos
    assert [x["trecho"] for x in lexico.detectar("puta merda")["palavroes"]] == ["puta merda"]
    assert lexico.detectar("a porta do curso abriu com cuidado")["palavroes"] == []
    assert [x["trecho"] for x in lexico.detectar("o chefe é um jaguara")["palavroes"]] == ["jaguara"]
    assert lexico.detectar("vi um jaguar no zoológico")["palavroes"] == []


def test_lexico_regional_pesquisado():
    from api import lexico
    d = lexico.detectar("Tô morgado, desmilinguido, fiquei na bruxa com o chefe, ando apombaiada e esses abestados me deixam com a gota")
    trechos = {e["trecho"] for e in d["expressoes"]}
    assert {"Tô morgado", "desmilinguido", "fiquei na bruxa", "apombaiada", "me deixam com a gota"} <= trechos
    assert [x["trecho"] for x in d["palavroes"]] == ["abestados"]
    neutro = lexico.detectar("O senhor Morgado chegou. Meu avô teve gota. A panela ficou areada. O povo mongol é nômade.")
    assert neutro["expressoes"] == [] and neutro["palavroes"] == []


def test_guia_ajusta_a_tela_nos_dois_sentidos():
    from api import assistentes as A
    casos = {"eu prefiro telas claras": "tema_claro", "não gosto do modo escuro": "tema_claro", "tem modo escuro?": "tema_escuro",
             "a tela está clara demais": "contraste_alto", "tira o contraste": "contraste_normal",
             "as letras estão grandes demais": "letra_menor", "diminuir o tamanho da letra": "letra_menor",
             "aumenta a letra": "letra_maior", "O que devo escrever?": None}
    for frase, acao in casos.items():
        r = A.acessibilidade(frase)
        assert (r["acao"] if r else None) == acao, frase


def test_destaques_do_relato_vem_do_lexico_e_nao_de_pedacos_soltos():
    from api import trechos, bat12
    t = ("Ultimamente estou me sentindo exausto, trabalhando feito cachorro, dia e noite sem descanso, o dia passa em um piscar de olhos. "
         "sigo a mesma rotina, casa-trabalho e trabalho-casa. Me sinto que nem um panguao fazendo isso, nao quero mais nada com nada. "
         "minha vontade é mandar tudo para o alto")
    r = {it["item"]: it for it in trechos.associar(bat12.itens_aplicados(), [t], {},
                                                    {"exaustao": 0.9, "distanciamento": 0.6, "cognitivo": 0.4, "emocional": 0.4})}
    destaques = {it.get("trecho") for it in r.values() if it.get("trecho")}
    assert "trabalhando feito cachorro" in destaques and "mandar tudo para o alto" in destaques
    assert "casa-trabalho e trabalho-casa" in destaques                     # hífen vale como espaço
    assert not any(x in {"um piscar de", "que nem", "piscar de olhos"} for x in destaques)
    assert r["BAT1"]["origem_trecho"] == "léxico"


def test_cbi_sem_codigos_do_bat_e_sem_destaque_generico(prof):
    """Achado do tester: com o CBI, a leitura guiada mostrava BAT1/BAT4 e destacava "Estou me sentindo" sozinho."""
    from api.trechos import _tem_tema
    assert not _tem_tema("Estou me sentindo") and _tem_tema("Me sinto esgotado mesmo")
    sid, token, pac = _paciente(prof, "P-CBI-BAT")
    pac.get(f"/api/p/{token}"); pac.post(f"/api/p/{token}/consentimento")
    relato = ("Estou me sentindo muito magoado ultimamente, a tensão sob meus ombros aumentam cada vez mais. Mesmo fora do "
              "serviço, é a unica coisa que se passa em minha cabeça. Me sinto esgotado mesmo após acordar e estou cada vez mais no automatico")
    v = pac.post(f"/api/p/{token}/relato", json={"texto": relato}).json()
    while v["estado"] == "perguntas":
        v = pac.post(f"/api/p/{token}/relato", json={"texto": "Atendo clientes o dia todo e chego em casa sem energia."}).json()
    prof.post(f"/api/atendimentos/{sid}/escolher", json={"instrumento": "copenhagen"})
    q = pac.get(f"/api/p/{token}").json()["questionario"]
    assert pac.post(f"/api/p/{token}/respostas", json={"respostas": {i["id"]: 75 for i in q["itens"]}}).status_code == 200
    analise = prof.get(f"/api/atendimentos/{sid}/analise.html").text
    leitura = analise.split("Leitura guiada do relato", 1)[1].split("Leitura por dimensão", 1)[0]
    assert "<sup>BAT" not in leitura and "Associado a BAT" not in leitura
    assert "nas dimensões do Copenhagen Burnout Inventory" in leitura
    assert "Distanciamento mental</mark>" not in leitura and "Prejuízo cognitivo</mark>" not in leitura   # legenda só do CBI
    assert "Burnout pessoal</mark>" in leitura
    assert ">Estou me sentindo<" not in leitura


def test_leitura_guiada_nas_dimensoes_do_questionario_escolhido():
    """CBI: o contexto da frase decide a escala (pessoal, trabalho, pessoas atendidas). OLBI: exaustão e desengajamento.
    Temas que o questionário não mede saem dos destaques e viram nota."""
    from api.leitura import remapear
    p = ["Estou magoado. Me sinto esgotado mesmo após acordar e estou cada vez mais no automatico. "
         "Atender os pacientes no plantão me esgota. Esqueço tudo no trabalho."]
    def it(tr, dim):
        i = p[0].index(tr)
        return {"item": "X", "dimensao": dim, "trecho": tr, "parte": 0, "inicio": i, "fim": i + len(tr)}
    itens = [it("Me sinto esgotado mesmo", "Exaustão"), it("no automatico", "Distanciamento"), it("me esgota", "Exaustão"),
             it("magoado", "Emocional"), it("Esqueço tudo", "Cognitivo")]
    cbi, fora = remapear(itens, "copenhagen", p, {"Pessoal": 1, "Trabalho": 1, "Clientes": 1})
    assert [(x["trecho"], x["dimensao"]) for x in cbi] == [("Me sinto esgotado mesmo", "Pessoal"), ("no automatico", "Trabalho"),
                                                          ("me esgota", "Clientes")]
    assert fora == ["prejuízo emocional", "prejuízo cognitivo"]
    sem_clientes, _ = remapear(itens, "copenhagen", p, {"Pessoal": 1, "Trabalho": 1})        # escala de clientes não aplicada
    assert ("me esgota", "Trabalho") in [(x["trecho"], x["dimensao"]) for x in sem_clientes]
    olbi, fora = remapear(itens, "oldenburg", p)
    assert {x["dimensao"] for x in olbi} == {"Exaustão", "Desengajamento"} and fora == ["prejuízo emocional"]
    assert remapear(itens, "bat12", p) == (itens, [])
