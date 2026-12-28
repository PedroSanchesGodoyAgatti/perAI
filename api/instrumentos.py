"""Os três questionários completos (sem adaptação e sem seleção de itens) e a pontuação oficial de cada um.

  bat12      Burnout Assessment Tool, versão de 12 itens: média de 3 itens por dimensão, 1 a 5
  copenhagen Copenhagen Burnout Inventory: média de cada escala, 0 a 100 (um item invertido)
  oldenburg  Oldenburg Burnout Inventory: média de 8 itens por dimensão, 1 a 4 (itens positivos invertidos)

Os textos ficam em conhecimento/instrumentos.json (troque pelas versões brasileiras validadas sem mexer no código).
Nada é estimado: o escore é a conta oficial sobre o que a pessoa respondeu."""
import json
from functools import lru_cache

from .config import PASTA_CONHECIMENTO

ORDEM = ["bat12", "copenhagen", "oldenburg"]


@lru_cache
def _dados() -> dict:
    return json.loads((PASTA_CONHECIMENTO / "instrumentos.json").read_text(encoding="utf-8"))["instrumentos"]


def existe(iid: str) -> bool:
    return iid in _dados()


def definicao(iid: str) -> dict:
    return _dados()[iid]


def nome(iid: str) -> str:
    return _dados()[iid]["nome"]


def publico(iid: str) -> dict:
    """O que a tela do paciente precisa: instrução, itens com opções (sem pesos de inversão nem dimensões)."""
    d = _dados()[iid]
    itens = [{"id": i["id"], "texto": i["texto"], "opcoes": [{"rotulo": r, "valor": v} for r, v in d["opcoes"][i["opcoes"]]],
              "grupo": d["dimensoes"][i["dimensao"]]["nome"]} for i in d["itens"]]
    out = {"id": iid, "nome": d["nome"], "instrucao": d["instrucao"], "itens": itens}
    if d.get("nao_se_aplica"):
        nsa = d["nao_se_aplica"]
        out["nao_se_aplica"] = {"texto": nsa["texto"], "itens": [i["id"] for i in d["itens"] if i["dimensao"] == nsa["dimensao"]]}
    return out


def total_itens(iid: str, nao_se_aplica: bool = False) -> int:
    d = _dados()[iid]
    opcional = d.get("nao_se_aplica", {}).get("dimensao") if nao_se_aplica else None
    return sum(1 for i in d["itens"] if i["dimensao"] != opcional)


def validar_parcial(iid: str, respostas: dict) -> dict:
    """Respostas parciais (rascunho): mantém só itens que existem e valores que são opções do item."""
    d = _dados()[iid]
    por_id = {i["id"]: i for i in d["itens"]}
    out = {}
    for k, v in (respostas or {}).items():
        if k in por_id:
            try:
                v = int(v)
            except (TypeError, ValueError):
                continue
            if v in {val for _, val in d["opcoes"][por_id[k]["opcoes"]]}:
                out[k] = v
    return out


def resumo() -> list[dict]:
    return [{"id": k, "nome": v["nome"], "itens": len(v["itens"]), "dimensoes": [x["nome"] for x in v["dimensoes"].values()],
             "autores": v["autores"], "licenca": v["licenca"]} for k, v in _dados().items()]


def br(v: float) -> str:
    return f"{v:.2f}".replace(".", ",")


_br2 = br


def _pontuar(d: dict, item: dict, valor: int) -> float:
    if item.get("invertido"):                                    # Copenhagen: energia no tempo livre
        return d["maximo"] + d["minimo"] - valor
    if d["maximo"] == 4 and not item.get("positivo"):             # Oldenburg: concordar com frase negativa = mais burnout
        return 5 - valor
    return valor


def calcular(iid: str, respostas: dict, nao_se_aplica: bool = False) -> dict:
    """respostas: {id_do_item: valor}. Devolve escores por dimensão no formato que o restante do sistema usa."""
    d = _dados()[iid]
    opcional = d.get("nao_se_aplica", {}).get("dimensao") if nao_se_aplica else None
    exigidos = [i for i in d["itens"] if i["dimensao"] != opcional]
    faltam = [i["id"] for i in exigidos if i["id"] not in respostas]
    if faltam:
        raise ValueError(f"Responda a todos os itens. Faltam: {', '.join(faltam)}")
    validos = {}
    for i in exigidos:
        v = int(respostas[i["id"]])
        if v not in {val for _, val in d["opcoes"][i["opcoes"]]}:
            raise ValueError(f"Resposta inválida em {i['id']}.")
        validos[i["id"]] = v
    escores, n_itens = {}, {}
    for dim in d["dimensoes"]:
        its = [i for i in exigidos if i["dimensao"] == dim]
        if its:
            escores[dim] = round(sum(_pontuar(d, i, validos[i["id"]]) for i in its) / len(its), 2)
            n_itens[dim] = len(its)
    lo, hi = d["minimo"], d["maximo"]
    normalizados = {k: round((v - lo) / (hi - lo), 3) for k, v in escores.items()}
    est = {"instrumento_id": iid, "instrumento": d["nome"], "escala_texto": d["escala_texto"], "minimo": lo, "maximo": hi,
           "escores": escores, "normalizados": normalizados, "itens_por_dimensao": n_itens,
           "dimensoes_nomes": {k: v["nome"] for k, v in d["dimensoes"].items() if k in escores},
           "respostas": validos, "cortes_texto": d["cortes"]["texto"], "total": None, "faixa": "", "percentis": {},
           "nao_se_aplica": [opcional] if opcional else [], "modelo": f"{d['nome']} (pontuação oficial)"}
    if iid == "bat12":
        from . import bat12
        total = round(sum(validos.values()) / len(validos), 2)
        est.update({"total": total, "faixa": bat12.faixa_total(total),
                    "percentis": {k: bat12._percentil(k, v) for k, v in escores.items()},
                    "percentil_total": bat12._percentil("Total", total)})
    return est


def numeros_permitidos(est: dict) -> set[str]:
    """Números que um texto escrito por IA pode citar (vírgula decimal): escores, total e pontos de corte."""
    vals = list(est["escores"].values()) + ([est["total"]] if est.get("total") is not None else [])
    nums = set()
    for v in vals:
        nums |= {_br2(v), f"{v:.1f}".replace(".", ","), f"{v:.0f}"}
    if est.get("instrumento_id") == "bat12":
        nums |= {"2,54", "2,96"}
    nums |= {str(est["minimo"]), str(est["maximo"]), str(len(est["respostas"]))}
    return nums


def tabela_texto(est: dict) -> str:
    return ", ".join(f"{est['dimensoes_nomes'][d]} {_br2(v)}" for d, v in est["escores"].items())
