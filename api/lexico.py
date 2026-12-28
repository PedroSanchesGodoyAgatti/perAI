"""Linguagem coloquial, regional e de baixo calão: léxico de expressões ligadas aos itens do BAT.

Por que existe: as pessoas dizem "tô no bagaço", "cansado pra burro" ou "de saco cheio do trampo", e não as frases do
questionário. O léxico (conhecimento/lexicon_regional.json) liga essas expressões aos itens, marca a INTENSIDADE
(gíria, hipérbole, baixo calão) e separa o que é intensificador do que é sintoma.

Regras de interpretação (também repassadas aos agentes de IA):
- palavrão e hipérbole são intensidade da linguagem: não indicam agressividade, diagnóstico nem risco à vida;
- risco à vida NÃO é decidido aqui: é verificado à parte (api/seguranca.py e pelo analista);
- o léxico é um RASCUNHO a ser revisado pela psicóloga e por falantes de cada região.

O texto do paciente não é alterado: guardamos só a posição do trecho encontrado."""
import json
import re
import unicodedata
from functools import lru_cache

from .config import PASTA_CONHECIMENTO


def normalizar(t: str) -> str:
    """Minúsculas e sem acentos, mantendo o MESMO tamanho (para as posições valerem no texto original)."""
    saida = []
    for ch in t:
        base = "".join(c for c in unicodedata.normalize("NFD", ch) if not unicodedata.combining(c)).lower()
        saida.append(base[:1] if base else ch.lower())
    return "".join(saida)


def _regex(padrao: str) -> re.Pattern:
    palavras = normalizar(padrao).split()
    partes = ["(?:pra|para)" if w == "pra" else re.escape(w) for w in palavras]
    return re.compile(r"(?<!\w)" + r"[\s-]+".join(partes) + r"(?!\w)")     # hífen vale como espaço


# Palavrões variam muito na fala: "arrombado" vira "arrombadinho", "arrombadas", "arrombadão"; "merda" vira "merdinha".
# Para palavras de uma só parte terminadas em -o/-a, aceitamos gênero, número, diminutivo e aumentativo.
# Palavras curtas (como "cu") e expressões de várias palavras ficam exatas, para não pegar palavras inocentes.
_FLEXOES = r"(?:o|a|os|as|inho|inha|inhos|inhas|ao|oes|ona|onas|aozinho)"


def _regex_palavrao(termo: str) -> re.Pattern:
    n = normalizar(termo)
    if " " not in n and len(n) >= 4 and n[-1] in "oa":
        return re.compile(r"(?<!\w)" + re.escape(n[:-1]) + _FLEXOES + r"(?!\w)")
    return re.compile(r"(?<!\w)" + r"\s+".join(re.escape(w) for w in n.split()) + r"s?(?!\w)")


@lru_cache
def _base() -> dict:
    return json.loads((PASTA_CONHECIMENTO / "lexicon_regional.json").read_text(encoding="utf-8"))


@lru_cache
def _compilado() -> dict:
    b = _base()
    dim_de = {i["id"]: i["dimensao"] for i in json.loads(
        (PASTA_CONHECIMENTO / "itens_expressoes.json").read_text(encoding="utf-8"))["itens"]}
    exp = []
    for g in b["expressoes"]:
        dims = list(dict.fromkeys(dim_de[i] for i in g["itens"]))
        for p in g["padroes"]:
            exp.append({"padrao": p, "re": _regex(p), "categoria": g["categoria"], "intensidade": g["intensidade"],
                        "itens": g["itens"], "dimensoes": dims, "equivale": g["equivale"], "uso": g["uso"]})
    return {"expressoes": exp,
            "intensificadores": [(x, _regex(x["expressao"])) for x in b["intensificadores"]],
            "palavroes": [(x, _regex_palavrao(x["termo"])) for x in b["palavroes"]],
            "trabalho": [(t, _regex(t)) for t in b["trabalho"]]}


def total_de_expressoes() -> int:
    return len(_compilado()["expressoes"])


def expressoes_para_indice() -> list[dict]:
    """Uma entrada por (expressão, item), para a busca por similaridade (RAG de itens) encontrar a gíria também."""
    return [{"item": i, "dimensao": _dim_de_item()[i], "texto": e["padrao"], "origem": "léxico"}
            for e in _compilado()["expressoes"] for i in e["itens"]]


def _achar(regex: re.Pattern, original: str, norm: str):
    return [(m.start(), m.end(), original[m.start():m.end()]) for m in regex.finditer(norm)]


def detectar(texto: str) -> dict:
    """Procura expressões, intensificadores, palavrões e gírias de trabalho. Devolve também um resumo em texto."""
    norm = normalizar(texto)
    if len(norm) != len(texto):                     # proteção: sem posições confiáveis, não destaca
        norm = texto.lower()
    c = _compilado()
    brutos = []
    for e in c["expressoes"]:
        for ini, fim, trecho in _achar(e["re"], texto, norm):
            brutos.append({"expressao": e["padrao"], "trecho": trecho, "inicio": ini, "fim": fim, "categoria": e["categoria"],
                           "intensidade": e["intensidade"], "itens": e["itens"], "dimensoes": e["dimensoes"],
                           "equivale": e["equivale"], "uso": e["uso"]})
    brutos.sort(key=lambda h: (h["inicio"], -(h["fim"] - h["inicio"])))
    expressoes, ate = [], -1
    for h in brutos:                                 # se duas expressões se sobrepõem, fica a mais longa
        if h["inicio"] >= ate:
            expressoes.append(h); ate = h["fim"]
    intens = [{"expressao": x["expressao"], "trecho": t, "grau": x["grau"], "nota": x["nota"]}
              for x, rx in c["intensificadores"] for _, _, t in _achar(rx, texto, norm)]
    # "puta merda" é um achado só (não "puta" + "merda" + "puta merda"): vale o trecho mais longo
    achados = sorted({(ini, fim, t, x["termo"], x["grau"]) for x, rx in c["palavroes"] for ini, fim, t in _achar(rx, texto, norm)},
                     key=lambda a: (a[0], -(a[1] - a[0])))
    pal, ate = [], -1
    for ini, fim, t, termo, grau in achados:
        if fim <= ate:
            continue
        pal.append({"termo": termo, "trecho": t, "grau": grau}); ate = fim
    trab = sorted({t for t, rx in c["trabalho"] if rx.search(norm)})
    return {"expressoes": expressoes, "intensificadores": intens, "palavroes": pal, "termos_de_trabalho": trab,
            "resumo": resumo_em_texto(expressoes, intens, pal, trab)}


def resumo_em_texto(expressoes, intens, pal, trab) -> str:
    partes = []
    for h in expressoes:
        partes.append(f'"{h["trecho"]}" ({h["categoria"].replace("_", " ")}, intensidade {h["intensidade"]}): {h["equivale"]} '
                      f'→ itens {", ".join(h["itens"])}')
    if intens:
        partes.append("intensificadores: " + ", ".join(sorted({x["trecho"] for x in intens})) + " (reforçam a intensidade; não são sintoma)")
    if pal:
        partes.append("palavrões: " + ", ".join(sorted({x["trecho"] for x in pal})) + " (intensidade ou irritação; não indicam agressividade nem risco)")
    if trab:
        partes.append("gírias/termos de trabalho: " + ", ".join(trab))
    return "; ".join(partes) if partes else "nenhuma expressão coloquial ou regional do léxico"


def como_itens_rag(det: dict) -> list[dict]:
    """Converte as expressões encontradas no formato do RAG de itens (similaridade 1,0: correspondência exata)."""
    melhor = {}
    for h in det["expressoes"]:
        for i in h["itens"]:
            dim = h["dimensoes"][0]
            if i not in melhor:
                melhor[i] = {"item": i, "dimensao": _dimensao(i, h), "similaridade": 1.0, "trecho_relato": h["trecho"],
                             "texto_encontrado": h["expressao"], "origem": "léxico"}
    return list(melhor.values())


@lru_cache
def _dim_de_item() -> dict:
    return {i["id"]: i["dimensao"] for i in json.loads(
        (PASTA_CONHECIMENTO / "itens_expressoes.json").read_text(encoding="utf-8"))["itens"]}


def _dimensao(item: str, h: dict) -> str:
    return _dim_de_item()[item]


RAIVA = re.compile(r"\b(raiva|[oó]dio|odeio|irritad[oa]s?|irrita[çc][aã]o|revoltad[oa]|revolta|furios[oa]|f[uú]ria|"
                   r"put[oa] da vida|de saco cheio|saco cheio|n[aã]o aguento mais|explodir|estourar|estouro)\b", re.I)


def sentimentos(texto: str) -> str:
    """Só o que interessa à profissional: palavrões e expressões de raiva ou irritação, que são expressão de sentimento.
    Gírias e regionalismos são reconhecidos pelo sistema (para entender o relato), mas não são relatados: a presença
    ou a ausência deles não acrescenta nada à leitura clínica. Devolve "" quando não há nada a dizer."""
    if not texto:
        return ""
    d = detectar(texto)
    achados = [p["trecho"] for p in d["palavroes"]]
    achados += [e["trecho"] for e in d["expressoes"] if e.get("categoria") == "baixo_calao"]
    achados += [m.group(0) for m in RAIVA.finditer(texto)]
    vistos, unicos = set(), []
    for a in achados:
        if a.lower() not in vistos:
            vistos.add(a.lower()); unicos.append(a)
    unicos = [a for a in unicos if not any(a.lower() != b.lower() and a.lower() in b.lower() for b in unicos)]
    if not unicos:
        return ""
    return ("a pessoa expressou raiva ou irritação com as próprias palavras ("
            + ", ".join(f"“{a}”" for a in unicos[:6]) + "); é expressão de sentimento e intensidade, não agressividade nem risco")
