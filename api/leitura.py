"""Leitura guiada do relato nas dimensões do QUESTIONÁRIO ESCOLHIDO pela profissional.

O analista lê o relato antes da escolha, nos quatro temas centrais do burnout (exaustão, distanciamento mental,
prejuízo cognitivo e prejuízo emocional). Depois da escolha, cada trecho é mostrado na dimensão do questionário
aplicado, para que a leitura fale a mesma língua dos escores:

- BAT-12: as próprias dimensões (nada muda).
- OLBI: exaustão (inclui o esgotamento cognitivo, como na descrição do instrumento) e desengajamento.
- CBI: as três escalas medem cansaço em contextos diferentes. O contexto vem da frase onde o trecho está:
  pessoas atendidas (clientes, pacientes, alunos...), trabalho (serviço, chefe, expediente...) ou vida em geral.

Temas que o questionário escolhido não mede ficam de fora dos destaques e são citados numa nota."""
import re

from .instrumentos import definicao
from .trechos import frase_de

CLASSES = ["exa", "dis", "emo", "cog"]                       # cores e texturas da página (uma por dimensão)

OLBI = {"Exaustão": "Exaustão", "Cognitivo": "Exaustão", "Distanciamento": "Desengajamento"}

CLIENTES = re.compile(r"\b(client\w*|pacient\w*|alun\w*|usu[aá]ri\w*|atend\w*|plant[aã]o|consumidor\w*|p[uú]blico|"
                      r"cidad[aã]\w*|crian[cç]as?)\b", re.I)
TRABALHO = re.compile(r"\b(trabalh\w*|servi[cç]o|emprego|empresa|chefe|gestor\w*|expediente|reuni\w*|escrit[oó]rio|"
                      r"turno|metas?|cobran[cç]\w*|firma|colegas?|jornada|profiss\w*|carreira|demandas?|prazos?)\b", re.I)

NOMES_TEMAS = {"Exaustão": "exaustão", "Distanciamento": "distanciamento mental", "Cognitivo": "prejuízo cognitivo",
               "Emocional": "prejuízo emocional"}


def _dimensao_cbi(tema: str, frase: str):
    if CLIENTES.search(frase) and tema in ("Exaustão", "Emocional"):
        return "Clientes"
    if tema == "Distanciamento" or (TRABALHO.search(frase) and tema == "Exaustão"):
        return "Trabalho"
    if tema == "Exaustão":
        return "Pessoal"
    return None                                              # cognitivo e emocional fora do atendimento: o CBI não mede


def rotulos(iid: str) -> tuple[dict, dict]:
    """(classe por dimensão, nome por dimensão) do questionário, para a legenda e os destaques."""
    dims = definicao(iid)["dimensoes"]
    classes = {k: CLASSES[i % len(CLASSES)] for i, k in enumerate(dims)}
    nomes = {k: v["nome"][:1].upper() + v["nome"][1:] for k, v in dims.items()}
    return classes, nomes


def remapear(itens: list[dict], iid: str, partes: list[str], disponiveis=None) -> tuple[list[dict], list[str]]:
    """Itens com trecho passados para as dimensões do questionário. Devolve (itens, temas que ele não mede)."""
    if iid == "bat12":
        return itens, []
    novos, fora = [], []
    for it in itens:
        if not it.get("trecho"):
            continue
        tema = it["dimensao"]
        if iid == "oldenburg":
            dim = OLBI.get(tema)
        elif iid == "copenhagen":
            texto = partes[it["parte"]] if 0 <= it.get("parte", -1) < len(partes) else it["trecho"]
            dim = _dimensao_cbi(tema, frase_de(texto, it["inicio"], it["fim"]))
            if dim == "Clientes" and disponiveis is not None and "Clientes" not in disponiveis:
                dim = "Trabalho"                         # escala de pessoas atendidas não aplicada: fica no trabalho
        else:
            dim = None
        if dim is None:
            if NOMES_TEMAS.get(tema, tema) not in fora:
                fora.append(NOMES_TEMAS.get(tema, tema))
            continue
        novos.append({**it, "dimensao": dim, "tema_relato": tema})
    return novos, fora
