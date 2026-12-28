"""Coerência entre o relato e as respostas aos itens (calculada pelo código, sem IA).

Compara a força dos indícios que o analista encontrou no relato, por dimensão, com o escore estimado a
partir das respostas. Para não virar hábito, só é apontada DIVERGÊNCIA quando a diferença é muito grande:

- relato_forte_escore_baixo: o relato descreve a dimensão com muita clareza, mas as respostas ficaram muito
  baixas (ex.: fala de exaustão o tempo todo e marca "nunca" nos itens de exaustão);
- relato_sem_relacao: o relato não traz nada dos temas avaliados (por exemplo, a pessoa se confundiu com a
  tarefa ou escreveu sobre outro assunto), mas as respostas indicam escores altos em várias dimensões.

Respostas altas num tema que o relato não citou, num relato que fala de outros temas, não são divergência:
viram um achado complementar, sem alerta. O sistema não interpreta o motivo; isso fica com o agente de
apoio (como hipótese) e com a profissional."""

FORTE_MUITO = 0.75         # indício muito claro no relato (0 a 1)
FRACO = 0.20               # indício fraco ou ausente
SEM_RELACAO = 0.20         # se TODAS as forças ficam abaixo disso, o relato não fala dos temas avaliados
BAIXO_MUITO = 0.15         # escore muito baixo na escala do questionário (0 = mínimo, 1 = máximo)
ALTO = 0.60                # escore alto na escala do questionário
MIN_DIMENSOES_ALTAS = 2    # para "relato sem relação": pelo menos 2 dimensões com escore alto


def _forca_da_dimensao(forcas: dict, est: dict, d: str) -> float:
    """O relato é lido nos temas do BAT (exaustão, distanciamento, cognitivo, emocional). Cada dimensão de cada
    questionário diz de quais temas vem a sua força (conhecimento/instrumentos.json, campo forcas_de)."""
    from .instrumentos import definicao
    temas = definicao(est["instrumento_id"])["dimensoes"][d].get("forcas_de", [d])
    return max(float(forcas.get(x, 0) or 0) for x in temas)


def comparar(forcas: dict | None, est: dict) -> dict:
    """Devolve {"disponivel", "divergencias", "complementares", "coerentes", "resumo"}."""
    vazio = {"divergencias": [], "complementares": [], "coerentes": []}
    if not forcas:
        return {"disponivel": False, **vazio, "resumo": "Não foi possível comparar o relato com as respostas nesta aplicação."}
    nomes = est["dimensoes_nomes"]
    divergencias, complementares, coerentes = [], [], []
    altas = [d for d, n in est["normalizados"].items() if n >= ALTO]
    if max(float(v or 0) for v in forcas.values()) < SEM_RELACAO and len(altas) >= MIN_DIMENSOES_ALTAS:
        divergencias.append({"dimensao": "Geral", "tipo": "relato_sem_relacao",
                             "texto": f"O relato não traz relação com os temas avaliados, mas as respostas indicam escores altos em "
                                      f"{', '.join(nomes[d] for d in altas)}. A pessoa pode ter se confundido com a tarefa do relato."})
    else:
        for d, escore in est["escores"].items():
            f, n = _forca_da_dimensao(forcas, est, d), est["normalizados"][d]
            item = {"dimensao": d, "forca_relato": round(f, 2), "escore": escore}
            if f >= FORTE_MUITO and n <= BAIXO_MUITO:
                divergencias.append({**item, "tipo": "relato_forte_escore_baixo",
                                     "texto": f"O relato descreve {nomes[d]} com muita clareza, mas as respostas ficaram muito baixas nessa dimensão."})
            elif f <= FRACO and n >= ALTO:
                complementares.append({**item, "tipo": "escore_alto_sem_relato",
                                       "texto": f"As respostas indicam {nomes[d]} elevado, tema que não apareceu no relato e pode ser explorado na consulta."})
            elif f >= 0.6 and n >= 0.5:
                coerentes.append({**item, "texto": f"Relato e respostas convergem em {nomes[d]}."})

    partes = [x["texto"] for x in divergencias] + [x["texto"] for x in coerentes] + [x["texto"] for x in complementares]
    resumo = " ".join(partes) if partes else "Não há divergências marcantes entre o relato e as respostas."
    return {"disponivel": True, "divergencias": divergencias, "complementares": complementares,
            "coerentes": coerentes, "resumo": resumo}
