"""Métricas da análise de apoio: números calculados pelo código (nunca pela IA), para a profissional enxergar o caso.

- referencia(est): dados da régua do Burnout Assessment Tool (cortes oficiais provisórios) ou só os escores (outros
  instrumentos não têm cortes oficiais: nada de régua inventada).
- relato_x_respostas(forcas, est): por dimensão, a força do tema no relato e o escore normalizado.
- padroes(est): como a pessoa respondeu (extremos, respostas todas iguais, sequências, "não se aplica").
- escolha(se): o ranking que foi mostrado e o que a profissional escolheu.
- evolucao(s, se): aplicações anteriores do mesmo código, com a mesma profissional.
- transparencia(s, sid): o que cada agente fez, revisões e provedor.
"""
import json

from sqlmodel import Session, select

from . import bat12, coerencia, instrumentos
from .banco import Estimativa, MensagemAgente, Sessao

ZONAS_BAT = [("verde", "Zona verde", "sem risco"), ("laranja", "Zona laranja", "em risco"),
             ("vermelha", "Zona vermelha", "risco muito alto")]


def zona_bat(total: float) -> dict:
    risco, elevado = bat12.CORTES_TOTAL
    k = 2 if total >= elevado else 1 if total >= risco else 0
    chave, nome, sentido = ZONAS_BAT[k]
    return {"chave": chave, "nome": nome, "sentido": sentido}


def referencia(est: dict) -> dict:
    dims = [{"id": d, "nome": est["dimensoes_nomes"][d], "valor": v, "percentil": (est.get("percentis") or {}).get(d)}
            for d, v in est["escores"].items()]
    out = {"instrumento_id": est["instrumento_id"], "instrumento": est["instrumento"], "minimo": est["minimo"],
           "maximo": est["maximo"], "dimensoes": dims, "regua": None}
    if est["instrumento_id"] == "bat12" and est.get("total") is not None:
        out["regua"] = {"total": est["total"], "cortes": list(bat12.CORTES_TOTAL), "zona": zona_bat(est["total"]),
                        "percentil_total": est.get("percentil_total"),
                        "zonas": [{"chave": c, "nome": n, "sentido": s} for c, n, s in ZONAS_BAT],
                        "aviso": "Cortes europeus (Schaufeli e colaboradores, 2023), de uso provisório: ainda não validados no Brasil. "
                                 "Triagem por autorrelato, não diagnóstico."}
    return out


def _palavra_forca(f: float) -> str:
    return "forte" if f >= 0.6 else "moderada" if f >= 0.35 else "fraca" if f > 0.1 else "ausente"


def relato_x_respostas(forcas: dict | None, est: dict, coer: dict | None) -> list[dict]:
    if not forcas:
        return []
    tipo = {}
    for chave, rotulo in (("divergencias", "diverge"), ("complementares", "complementa"), ("coerentes", "converge")):
        for x in (coer or {}).get(chave, []):
            tipo[x.get("dimensao")] = rotulo
    linhas = []
    for d, v in est["escores"].items():
        f = coerencia._forca_da_dimensao(forcas, est, d)
        linhas.append({"dimensao": est["dimensoes_nomes"][d], "relato": _palavra_forca(f), "forca": round(f, 2),
                       "escore": v, "normalizado": est["normalizados"][d], "leitura": tipo.get(d, "sem destaque")})
    return linhas


def padroes(est: dict) -> dict:
    """Só descrição de como a pessoa marcou. Não é validade nem mentira: é ponto de partida para conversar."""
    d = instrumentos.definicao(est["instrumento_id"])
    por_id = {i["id"]: i for i in d["itens"]}
    valores, extremos_max, extremos_min = [], 0, 0
    for item, v in est["respostas"].items():
        opcoes = [val for _, val in d["opcoes"][por_id[item]["opcoes"]]]
        valores.append(v)
        extremos_max += v == max(opcoes)
        extremos_min += v == min(opcoes)
    n = len(valores) or 1
    seq, maior_seq = 1, 1
    for a, b in zip(valores, valores[1:]):
        seq = seq + 1 if a == b else 1
        maior_seq = max(maior_seq, seq)
    iguais = len(set(valores)) == 1
    obs = []
    if iguais:
        obs.append("Todas as respostas foram a mesma opção. Vale conferir se a pessoa leu cada frase com calma.")
    elif maior_seq >= max(5, n // 2):
        obs.append(f"Há uma sequência de {maior_seq} respostas iguais seguidas.")
    if extremos_max / n >= 0.6:
        obs.append("A maioria das respostas ficou na opção mais intensa da escala.")
    if extremos_min / n >= 0.6:
        obs.append("A maioria das respostas ficou na opção menos intensa da escala.")
    if est.get("nao_se_aplica"):
        obs.append("A pessoa informou que não atende pessoas: a escala de burnout relacionado a clientes não foi aplicada.")
    return {"itens": len(valores), "extremos_max": extremos_max, "extremos_min": extremos_min,
            "pct_extremos": round(100 * (extremos_max + extremos_min) / n), "maior_sequencia": maior_seq,
            "todas_iguais": iguais, "observacoes": obs}


def escolha(se: Sessao) -> dict | None:
    rk = json.loads(se.ranking_json or "[]")
    if not rk or not se.instrumento:
        return None
    pos = next((x["posicao"] for x in rk if x["id"] == se.instrumento), None)
    return {"escolhido": instrumentos.nome(se.instrumento), "posicao": pos, "insuficiente": se.relato_insuficiente,
            "ranking": [{"posicao": x["posicao"], "nome": x["nome"], "aspecto": x.get("aspecto_principal", ""),
                         "evidencia": (x.get("aspectos") or [{}])[0].get("evidencia", "")}
                        for x in rk]}


def evolucao(s: Session, se: Sessao) -> list[dict]:
    """Aplicações anteriores do mesmo código (mesma profissional e mesmo questionário), da mais antiga à atual."""
    q = select(Sessao).where(Sessao.codigo == se.codigo, Sessao.profissional_id == se.profissional_id,
                             Sessao.instrumento == se.instrumento, Sessao.estado == "concluida").order_by(Sessao.id)
    saida = []
    for outra in s.exec(q):
        est = s.exec(select(Estimativa).where(Estimativa.sessao_id == outra.id).order_by(Estimativa.id.desc())).first()
        if est:
            saida.append({"data": (outra.finalizada_em or outra.criada_em)[:10], "atual": outra.id == se.id,
                          "escores": json.loads(est.escores_json)})
    return saida if len(saida) > 1 else []


def transparencia(s: Session, sid: int, provedor: str, origem: str) -> dict:
    msgs = list(s.exec(select(MensagemAgente).where(MensagemAgente.sessao_id == sid).order_by(MensagemAgente.id)))
    plano = next((m.texto.replace("plano: ", "") for m in msgs if m.texto.startswith("plano:")), "")
    revisoes = [m.texto for m in msgs if m.de == "revisor"]
    traducoes = [m.texto for m in msgs if m.de == "revisor de tradução"]
    artigos = next((m.texto.split(":")[0] for m in msgs if m.de == "pesquisador" and m.para == "apoio"), "")
    return {"provedor": provedor, "origem": origem, "plano": plano, "versoes_analise": len(revisoes),
            "revisao_final": revisoes[-1] if revisoes else "sem revisão (texto padrão do código)",
            "traducoes": len(traducoes), "artigos": artigos or "nenhum artigo recente nesta análise"}


MODOS = {"tela": "", "voz_leitura": "as perguntas foram lidas em voz alta pelo sistema; a pessoa respondeu na tela",
         "voz": "as perguntas foram lidas em voz alta pelo sistema e a pessoa respondeu falando (cada resposta confirmada por ela)"}


def modo_aplicacao(modo: str) -> str:
    """Texto do modo de aplicação, para o profissional considerar na leitura dos escores. "" quando foi na tela."""
    return MODOS.get(modo or "tela", "")
