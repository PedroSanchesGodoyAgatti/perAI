"""Documentos em HTML prontos para tela e impressão A4.

- Resumo de pré-consulta (oficial): sóbrio; palavras-chave do relato apenas em negrito.
- Análise de apoio (IA): leitura guiada do relato com cores por dimensão, rótulos escritos e
  sublinhados distintos (funciona em preto e branco), explicações e referências bibliográficas."""
import html
import json
import re
from datetime import date

from . import instrumentos
from . import leitura
from .trechos import destaques_por_parte

FONTE = '"Times New Roman", Times, serif'
DIM_CLASSE = {"Exaustão": "exa", "Distanciamento": "dis", "Cognitivo": "cog", "Emocional": "emo"}
DIM_NOME = {"Exaustão": "Exaustão", "Distanciamento": "Distanciamento mental", "Cognitivo": "Prejuízo cognitivo",
            "Emocional": "Prejuízo emocional"}

ESTILO = f"""
:root {{ color-scheme: light; }}
@page {{ size: A4; margin: 16mm 15mm 18mm; }}
* {{ box-sizing: border-box; }}
body {{ font-family: {FONTE}; color: #1b1f2a; background: #fff; font-size: 12pt; line-height: 1.5; margin: 0; padding: 20px; }}
.folha {{ max-width: 790px; margin: 0 auto; border: 1px solid #c9ced9; border-top: 4px solid #2f3e9e; padding: 26px 30px 22px; }}
header {{ display: flex; justify-content: space-between; gap: 16px; align-items: flex-start; border-bottom: 1px solid #c9ced9; padding-bottom: 10px; margin-bottom: 14px; }}
h1 {{ font-size: 16pt; margin: 0 0 2px; }}
h2 {{ font-size: 13pt; margin: 18px 0 6px; color: #23307d; break-after: avoid; }}
h3 {{ font-size: 12pt; margin: 10px 0 4px; }}
.selo {{ font-size: 9pt; text-transform: uppercase; letter-spacing: .8px; color: #2f3e9e; border: 1px solid #2f3e9e; border-radius: 4px; padding: 3px 7px; white-space: nowrap; }}
.aviso {{ font-size: 10pt; color: #3d4455; margin: 0; }}
table {{ border-collapse: collapse; width: 100%; font-size: 11pt; break-inside: avoid; }}
th, td {{ border: 1px solid #c9ced9; padding: 5px 7px; text-align: left; vertical-align: top; }} th {{ background: #eef0f7; }}
ul, ol {{ margin: 4px 0 8px 20px; padding: 0; }} li {{ margin-bottom: 4px; }}
blockquote {{ margin: 6px 0 10px; padding: 8px 12px; border-left: 3px solid #8a91a5; background: #f7f8fb; }}
blockquote .rotulo {{ display: block; font-size: 10pt; color: #3d4455; margin-bottom: 2px; }}
.reservado {{ border: 1px dashed #8a90a0; padding: 14px; color: #4a5163; font-style: italic; }}
.conclusao {{ border-left: 3px solid #2f3e9e; padding: 6px 12px; white-space: pre-wrap; }}
.assinatura {{ margin-top: 26px; text-align: right; }}
.ia {{ background: #f3f4fb; border: 1px solid #c9ced9; border-radius: 6px; padding: 8px 12px; font-size: 10.5pt; }}
footer {{ margin-top: 20px; font-size: 10pt; color: #3d4455; border-top: 1px solid #c9ced9; padding-top: 8px; }}
/* Destaques da análise: cor + sublinhado próprio + rótulo escrito (não depende só da cor) */
mark {{ color: #1b1f2a; padding: 0 2px; border-radius: 2px; text-decoration-thickness: 2px; text-underline-offset: 3px; }}
mark.exa {{ background: #fde2c8; text-decoration: underline solid #b45309; }}
mark.dis {{ background: #dbe4ff; text-decoration: underline dashed #3647b5; }}
mark.cog {{ background: #d9f2e4; text-decoration: underline dotted #1f7a4d; }}
mark.emo {{ background: #f6dcef; text-decoration: underline double #9d2b7a; }}
mark sup {{ font-size: 7.5pt; margin-left: 2px; color: #3d4455; }}
.legenda {{ display: flex; flex-wrap: wrap; gap: 6px 14px; font-size: 10pt; margin: 4px 0 8px; }}
.trechos li {{ margin-bottom: 8px; }} .forca {{ font-size: 9.5pt; color: #3d4455; }}
.dimensoes {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px 14px; }}
.dimensao {{ border: 1px solid #c9ced9; border-radius: 6px; padding: 8px 10px; break-inside: avoid; }}
.dimensao b {{ display: block; }}
.refs li {{ font-size: 10.5pt; }}
.coerencia {{ border: 1px solid #c9ced9; border-left: 4px solid #2f3e9e; border-radius: 6px; padding: 8px 12px; break-inside: avoid; }}
.coerencia.divergente {{ border-left-color: #b45309; background: #fff7ed; }}
.coerencia b {{ display: block; margin-bottom: 2px; }}
.artigo {{ border: 1px solid #c9ced9; border-radius: 6px; padding: 8px 12px; margin-bottom: 10px; break-inside: avoid; }}
.artigo p {{ margin: 4px 0; font-size: 11pt; }} .artigo a {{ color: #23307d; }}
.selo-trad {{ font-size: 9.5pt; color: #3d4455; font-style: italic; }}
/* Régua oficial do Burnout Assessment Tool: cor + nome escrito + posição + textura (não depende só da cor) */
.regua {{ position: relative; margin: 34px 0 6px; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
.regua .faixas {{ display: flex; height: 22px; border: 1px solid #1b1f2a; border-radius: 4px; overflow: hidden; }}
.regua .z-verde {{ background: #a8dfb6; }}
.regua .z-laranja {{ background: #f0a347 repeating-linear-gradient(45deg, rgba(0,0,0,.14) 0 3px, transparent 3px 8px); }}
.regua .z-vermelha {{ background: repeating-linear-gradient(45deg, rgba(255,255,255,.22) 0 2px, transparent 2px 7px),
  repeating-linear-gradient(-45deg, rgba(255,255,255,.22) 0 2px, transparent 2px 7px), #a3241b; }}
.regua .marcador {{ position: absolute; top: -30px; transform: translateX(-50%); text-align: center; white-space: nowrap; font-size: 10pt; font-weight: bold; }}
.regua .marcador::after {{ content: ""; display: block; margin: 2px auto 0; width: 0; height: 0; border: 7px solid transparent; border-top: 9px solid #1b1f2a; border-bottom: 0; }}
.regua .escala {{ display: flex; justify-content: space-between; font-size: 9pt; color: #3d4455; margin-top: 2px; }}
.zonas-leg {{ display: flex; flex-wrap: wrap; gap: 6px 16px; font-size: 10pt; margin: 6px 0; }}
.zonas-leg span {{ display: inline-flex; align-items: center; gap: 6px; }}
.zonas-leg i {{ display: inline-block; width: 22px; height: 12px; border: 1px solid #1b1f2a; border-radius: 2px; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
.zona-atual {{ display: inline-block; font-weight: bold; border: 2px solid #1b1f2a; border-radius: 4px; padding: 1px 7px; }}
/* Barras por dimensão: tons pastel com borda escura (3:1) e nome escrito; sem cortes onde o instrumento não tem */
.barras {{ display: grid; gap: 7px; margin: 6px 0; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
.barra-linha {{ display: grid; grid-template-columns: 190px 1fr 62px; gap: 10px; align-items: center; font-size: 10.5pt; }}
.barra-trilho {{ height: 16px; border: 1px solid #8a91a5; border-radius: 3px; background: #fff; }}
.barra-trilho > div {{ height: 100%; border-right: 2px solid; }}
.b0 {{ background: #cfe8fb; border-color: #1f4e79 !important; }} .b1 {{ background: #f9d3e3; border-color: #8a2a55 !important; }}
.b2 {{ background: #fbedb5; border-color: #7a5a00 !important; }} .b3 {{ background: #cdeedd; border-color: #1f6146 !important; }}
.metricas {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 8px; margin: 6px 0; }}
.metrica {{ border: 1px solid #c9ced9; border-radius: 6px; padding: 6px 10px; break-inside: avoid; }}
.metrica b {{ display: block; font-size: 15pt; }} .metrica span {{ font-size: 9.5pt; color: #3d4455; }}
td.num {{ text-align: right; white-space: nowrap; }}
.transp li {{ font-size: 10.5pt; }}
@media print {{ body {{ padding: 0; }} .folha {{ border: 0; border-top: 4px solid #2f3e9e; padding: 0; }} }}
"""


def esc(t):
    return html.escape(str(t))


def br(v):
    return f"{v:.2f}".replace(".", ",")


def _pagina(titulo, corpo):
    return (f'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{esc(titulo)}</title><style>{ESTILO}</style></head><body><main class=\"folha\">{corpo}</main></body></html>")


def marcar(texto: str, destaques: list[dict], modo: str, itens_visiveis: bool = True, classes=None, nomes=None) -> str:
    """Devolve o texto escapado com os trechos destacados (negrito ou cores por dimensão)."""
    saida, pos = [], 0
    for d in destaques:
        saida.append(esc(texto[pos:d["inicio"]]))
        trecho = esc(texto[d["inicio"]:d["fim"]])
        if modo == "negrito":
            saida.append(f"<b>{trecho}</b>")
        else:
            dim = d["dimensoes"][0]
            classes, nomes = classes or DIM_CLASSE, nomes or DIM_NOME
            rotulo = " · ".join(nomes[x] for x in d["dimensoes"])
            sup = f'<sup>{esc(", ".join(d["itens"]))}</sup>' if itens_visiveis else ""
            saida.append(f'<mark class="{classes[dim]}" title="{esc(rotulo)}">{trecho}{sup}</mark>')
        pos = d["fim"]
    saida.append(esc(texto[pos:]))
    return "".join(saida)


def _relato(blocos, itens, modo, itens_visiveis=True, classes=None, nomes=None):
    destaques = destaques_por_parte(itens, len(blocos))
    html_blocos = []
    for b, d in zip(blocos, destaques):
        html_blocos.append(f'<blockquote><span class="rotulo">{esc(b["titulo"])}</span>“{marcar(b["texto"], d, modo, itens_visiveis, classes, nomes)}”</blockquote>')
    return "".join(html_blocos)


def _contexto(blocos, it, folga=32):
    """Trecho com um pouco do texto em volta, para a lista de itens do resumo."""
    texto = blocos[it["parte"]]["texto"]
    a, b = max(0, it["inicio"] - folga), min(len(texto), it["fim"] + folga)
    while 0 < a < it["inicio"] and not texto[a - 1].isspace():      # não corta palavras ao meio
        a += 1
    while it["fim"] < b < len(texto) and not texto[b].isspace():
        b -= 1
    antes = ("…" if a > 0 else "") + esc(texto[a:it["inicio"]])
    depois = esc(texto[it["fim"]:b]) + ("…" if b < len(texto) else "")
    return f"“{antes}<b>{esc(texto[it['inicio']:it['fim']])}</b>{depois}”"


def _tabela(est):
    tem_p = bool(est.get("percentis"))
    linhas = "".join(f"<tr><td>{esc(est['dimensoes_nomes'][d].capitalize())}</td><td>{br(v)}</td><td>{est['itens_por_dimensao'][d]}</td>"
                     + (f"<td>{est['percentis'][d]}%</td>" if tem_p else "") + "</tr>" for d, v in est["escores"].items())
    total = f" Total: {br(est['total'])}, {esc(est['faixa'])}." if est.get("total") is not None else ""
    fora = (" Escala de atendimento a pessoas não aplicada: a pessoa informou que não atende pessoas." if est.get("nao_se_aplica") else "")
    return (f"<table><caption class='aviso' style='text-align:left;caption-side:bottom;padding-top:4px'>{esc(est['instrumento'])}: "
            f"{esc(est['escala_texto'])}.{total} {esc(est['cortes_texto'])}{fora}</caption>"
            f"<thead><tr><th scope='col'>Dimensão</th><th scope='col'>Escore</th><th scope='col'>Itens</th>"
            + ("<th scope='col'>Maior que % da referência brasileira</th>" if tem_p else "") + f"</tr></thead><tbody>{linhas}</tbody></table>")


def _respostas(est):
    d = instrumentos.definicao(est["instrumento_id"])
    rotulo = lambda it, v: next((r for r, val in d["opcoes"][it["opcoes"]] if val == v), str(v))
    linhas = "".join(f"<tr><td>{esc(it['texto'])}</td><td>{esc(d['dimensoes'][it['dimensao']]['nome'])}</td>"
                     f"<td>{esc(rotulo(it, est['respostas'][it['id']]))}</td></tr>" for it in d["itens"] if it["id"] in est["respostas"])
    return ("<table class='respostas'><thead><tr><th scope='col'>Item</th><th scope='col'>Dimensão</th>"
            f"<th scope='col'>Resposta</th></tr></thead><tbody>{linhas}</tbody></table>")


def _coerencia_resumo(coer):
    if not coer or not coer.get("divergencias"):
        return ""
    return ("<p><b>Relato × respostas:</b> " + esc(" ".join(d["texto"] for d in coer["divergencias"]))
            + " Comparação descritiva feita pelo sistema.</p>")


def html_resumo(sessao, blocos, itens, est, secoes, fontes, conclusao, coer=None) -> str:
    itens_html = _respostas(est)
    fontes_html = "".join(f"<li>[{f['n']}] {esc(f['documento'])}</li>" for f in fontes)
    if conclusao:
        data = "/".join(reversed(conclusao.atualizada_em[:10].split("-")))
        quinto = (f"<div class='conclusao'>{esc(conclusao.texto)}</div>"
                  f"<div class='assinatura'>_______________________________<br>{esc(conclusao.profissional_nome)}<br>"
                  f"CRP {esc(conclusao.profissional_crp)}<br><span class='aviso'>Conclusão elaborada em {esc(data)}</span></div>")
        responsavel = f"{esc(conclusao.profissional_nome)} — CRP {esc(conclusao.profissional_crp)}"
    else:
        quinto = "<div class='reservado'>Campo reservado à profissional responsável, que se identifica na assinatura.</div>"
        responsavel = "identificada na assinatura da conclusão"
    corpo = f"""<header><div><h1>Resumo de pré-consulta</h1>
<p class="aviso">Uso exclusivo da profissional responsável. Documento auxiliar gerado por sistema: não é documento psicológico nem diagnóstico.</p></div>
<span class="selo">Sigiloso</span></header>
<h2>1. Identificação</h2>
<p>Código do paciente: {esc(sessao.codigo)}<br>Data: {date.today().strftime('%d/%m/%Y')}<br>
Instrumento: {esc(est['instrumento'])} (versão completa, escolhido pela profissional)<br>Profissional responsável: {responsavel}</p>
<h2>2. Descrição da demanda</h2><p>{esc(secoes['descricao_demanda'])}</p>
{_relato(blocos, itens, "negrito")}
<p class="aviso">Trechos em negrito: palavras do relato associadas pelo sistema aos temas do burnout.</p>
<h2>3. Procedimento</h2><p>{esc(secoes['procedimento'])}</p>{itens_html}
<h2>4. Análise dos dados</h2>{_tabela(est)}
<p>{esc(secoes['analise'])}</p><p><b>Pontos de atenção:</b> {esc(secoes['pontos_atencao'])}</p>
{_coerencia_resumo(coer)}
<h2>5. Conclusão</h2>{quinto}
<footer>Fontes:<ol>{fontes_html}</ol>Validade do conteúdo: até a consulta de devolutiva.</footer>"""
    return _pagina(f"Resumo de pré-consulta {sessao.codigo}", corpo)


def citados(conteudo: dict) -> set[int]:
    """Números de fonte citados em qualquer parte da análise ([n] nos textos e o campo 'fonte' das evidências)."""
    nums = {int(e["fonte"]) for e in conteudo.get("evidencias", []) if str(e.get("fonte", "")).isdigit()}
    nums |= {int(n) for n in re.findall(r"\[(\d+)\]", json.dumps(conteudo, ensure_ascii=False))}
    return nums


def _artigos(fontes, artigos, usados=None) -> str:
    """Resumos dos artigos do PubMed citados, traduzidos e revisados (com link para o original)."""
    blocos = []
    for f in fontes:
        a = (artigos or {}).get(f.get("pmid"))
        if not a or f.get("tipo") != "pubmed" or (usados is not None and f["n"] not in usados):
            continue
        traduzido = bool(a.get("resumo_pt"))
        titulo = a.get("titulo_pt") or a["titulo"]
        resumo = a.get("resumo_pt") or a["resumo"]
        paragrafos = "".join(f"<p>{esc(x)}</p>" for x in resumo.split("\n") if x.strip())
        selo = (f"Tradução automática: {esc(a.get('traducao_origem') or '')}. Confira o original antes de citar."
                if traduzido else "Resumo no idioma original (tradução indisponível).")
        blocos.append(f"""<div class="artigo"><b>[{f['n']}] {esc(titulo)}</b>
<p class="aviso">{'<i>' + esc(a['titulo']) + '</i><br>' if traduzido else ''}{esc(a.get('autores') or '')} · {esc(a.get('revista') or '')} · {esc(a.get('ano') or '')}{' · ' + esc(a['tipo']) if a.get('tipo') else ''} ·
<a href="https://pubmed.ncbi.nlm.nih.gov/{esc(a['pmid'])}/">PMID {esc(a['pmid'])}</a></p>{paragrafos}<p class="selo-trad">{selo}</p></div>""")
    if not blocos:
        return ""
    return ("<h2>Artigos recentes citados (PubMed)</h2><p class='aviso'>Trazidos pelo agente pesquisador; resumos traduzidos "
            "pelo agente tradutor e conferidos pelo agente revisor de tradução.</p>" + "".join(blocos))


def _pos(v, lo, hi):
    return max(0.0, min(100.0, 100 * (v - lo) / (hi - lo)))


def _referencia_html(ref: dict) -> str:
    """Régua oficial (só Burnout Assessment Tool) + barras por dimensão em tons pastel."""
    lo, hi = ref["minimo"], ref["maximo"]
    partes = []
    r = ref.get("regua")
    if r:
        c1, c2 = r["cortes"]
        w1, w2 = _pos(c1, lo, hi), _pos(c2, lo, hi) - _pos(c1, lo, hi)
        z = r["zona"]
        pct = f" · maior que {r['percentil_total']}% da amostra brasileira" if r.get("percentil_total") is not None else ""
        partes.append(f"""<p>Escore total <b>{br(r['total'])}</b> (escala de {br(lo)} a {br(hi)}) <span class="zona-atual">{esc(z['nome'])} · {esc(z['sentido'])}</span>{esc(pct)}</p>
<div class="regua" role="img" aria-label="Régua do Burnout Assessment Tool: total {br(r['total'])}, {esc(z['nome'])}, {esc(z['sentido'])}">
<div class="marcador" style="left:{_pos(r['total'], lo, hi):.1f}%">Total {br(r['total'])}</div>
<div class="faixas"><div class="z-verde" style="width:{w1:.1f}%"></div><div class="z-laranja" style="width:{w2:.1f}%"></div><div class="z-vermelha" style="flex:1"></div></div>
<div class="escala"><span>{br(lo)}</span><span>{br(c1)}</span><span>{br(c2)}</span><span>{br(hi)}</span></div></div>
<div class="zonas-leg"><span><i class="z-verde" style="background:#a8dfb6"></i>Zona verde · sem risco (abaixo de {br(c1)})</span>
<span><i style="background:#f0a347 repeating-linear-gradient(45deg, rgba(0,0,0,.14) 0 3px, transparent 3px 8px)"></i>Zona laranja · em risco ({br(c1)} a {br(c2)})</span>
<span><i style="background:#a3241b repeating-linear-gradient(45deg, rgba(255,255,255,.3) 0 2px, transparent 2px 7px)"></i>Zona vermelha · risco muito alto ({br(c2)} ou mais)</span></div>
<p class="aviso">{esc(r['aviso'])} As cores seguem o modelo de semáforo do manual do instrumento; a zona também vem escrita.</p>""")
    linhas = []
    for k, d in enumerate(ref["dimensoes"]):
        pc = f"{d['percentil']}%" if d.get("percentil") is not None else ""
        linhas.append(f'<div class="barra-linha"><span>{esc(d["nome"].capitalize())}</span>'
                      f'<div class="barra-trilho" aria-hidden="true"><div class="b{k % 4}" style="width:{_pos(d["valor"], lo, hi):.1f}%"></div></div>'
                      f'<b>{br(d["valor"])}</b></div>' + (f'<span class="aviso" style="margin-left:200px">maior que {pc} da amostra brasileira</span>' if pc else ""))
    titulo = "Escores por dimensão" + ("" if r else " (este questionário não tem pontos de corte oficiais: só os escores)")
    partes.append(f"<h3>{titulo}</h3><div class='barras'>{''.join(linhas)}</div>")
    return "".join(partes)


def _relato_x_respostas_html(linhas: list[dict], origem: str | None = None) -> str:
    if not linhas:
        return ""
    nota_origem = (" Nesta análise, a força no relato foi estimada pelos trechos ligados aos itens (sem o modelo de linguagem)."
                   if origem == "trechos" else " A força no relato foi estimada pelo agente analista.")
    corpo = "".join(f"<tr><td>{esc(x['dimensao'].capitalize())}</td><td>{esc(x['relato'])}</td><td class='num'>{br(x['escore'])}</td>"
                    f"<td>{esc(x['leitura'])}</td></tr>" for x in linhas)
    return ("<table><thead><tr><th>Dimensão</th><th>No relato</th><th>Nas respostas</th><th>Leitura</th></tr></thead>"
            f"<tbody>{corpo}</tbody></table><p class='aviso'>“No relato”: força do tema no texto livre. "
            "“Leitura”: converge (os dois apontam o mesmo), complementa (só as respostas mostram), diverge (relato e respostas discordam)."
            f"{esc(nota_origem)}</p>")


FONTE_TXT = {"trabalho": "tarefas e ambiente de trabalho", "pessoas_atendidas": "atendimento a pessoas (clientes, pacientes, alunos)",
             "vida_geral": "vida em geral, não só o trabalho", "nao_clara": "não ficou clara no relato"}


def _fonte_html(fonte, trecho) -> str:
    if not fonte:
        return ""
    return (f"<h2>De onde vem o cansaço</h2><p><b>{esc(FONTE_TXT.get(fonte, fonte).capitalize())}.</b>"
            + (f" Trecho que sustenta: “{esc(trecho)}”." if trecho else "") + "</p>")


def _padroes_html(p: dict) -> str:
    cards = (f'<div class="metrica"><b>{p["itens"]}</b><span>itens respondidos</span></div>'
             f'<div class="metrica"><b>{p["pct_extremos"]}%</b><span>respostas nas pontas da escala</span></div>'
             f'<div class="metrica"><b>{p["maior_sequencia"]}</b><span>maior sequência de respostas iguais</span></div>')
    obs = "".join(f"<li>{esc(o)}</li>" for o in p["observacoes"]) or "<li>Nenhum padrão que chame atenção na forma de responder.</li>"
    return (f"<h2>Como a pessoa respondeu</h2><div class='metricas'>{cards}</div><ul>{obs}</ul>"
            "<p class='aviso'>Descrição da forma de marcar, calculada pelo sistema. Não indica validade nem sinceridade: é ponto de partida para conversar.</p>")


def _escolha_html(e: dict | None) -> str:
    if not e:
        return ""
    linhas = "".join(f"<li><b>{x['posicao']}º · {esc(x['nome'])}</b>: {esc(x['aspecto'])}"
                     + (f" (“{esc(x['evidencia'])}”)" if x.get("evidencia") else "") + "</li>" for x in e["ranking"])
    pos = f"{e['posicao']}º sugerido" if e.get("posicao") else "fora da lista"
    nota = (" O relato trouxe pouca informação: a ordem foi a padrão, sem evidência no texto." if e.get("insuficiente") else "")
    return (f"<h2>Por que este questionário</h2><p>A profissional escolheu o <b>{esc(e['escolhido'])}</b> ({pos}).{esc(nota)}</p>"
            f"<ol style='list-style:none;margin-left:0'>{linhas}</ol>")


def _evolucao_html(ev: list[dict], est: dict) -> str:
    if not ev:
        return ""
    dims = list(est["escores"])
    cab = "".join(f"<th>{esc(est['dimensoes_nomes'][d].capitalize())}</th>" for d in dims)
    corpo = "".join(f"<tr><td>{esc(x['data'])}{' (atual)' if x['atual'] else ''}</td>"
                    + "".join(f"<td class='num'>{br(x['escores'].get(d, 0))}</td>" for d in dims) + "</tr>" for x in ev)
    return (f"<h2>Evolução</h2><table><thead><tr><th>Aplicação</th>{cab}</tr></thead><tbody>{corpo}</tbody></table>"
            "<p class='aviso'>Mesmo código, mesma profissional e mesmo questionário.</p>")


def _modo_html(modo) -> str:
    from .metricas import modo_aplicacao
    txt = modo_aplicacao(modo)
    if not txt:
        return ""
    return ("<h2>Modo de aplicação</h2><p>Questionário aplicado com acessibilidade: " + esc(txt) + ". "
            "O texto dos itens e as opções foram lidos literalmente, sem reformulação. Considere o modo de aplicação "
            "ao comparar com aplicações feitas na tela.</p>")


def _transparencia_html(t: dict) -> str:
    return ("<h2>Como esta análise foi feita</h2><ul class='transp'>"
            f"<li>Modelo de linguagem: {esc(t['provedor'])}. Origem do texto: {esc(t['origem'])}.</li>"
            + (f"<li>Plano do orquestrador: {esc(t['plano'])}.</li>" if t.get("plano") else "")
            + f"<li>Versões da análise avaliadas pelo revisor: {t['versoes_analise']}. Resultado final: {esc(t['revisao_final'])}.</li>"
            f"<li>Literatura recente: {esc(t['artigos'])}. Resumos traduzidos e revisados: {t['traducoes']}.</li>"
            "<li>Números, régua e métricas desta página são calculados pelo código, não pela IA.</li></ul>")


def html_analise(sessao, blocos, itens, est, analise, coer=None, artigos=None, extras=None) -> str:
    extras = extras or {}
    c = analise["conteudo"]
    iid = est.get("instrumento_id")
    e_bat = iid == "bat12"
    comentarios = {t.get("trecho", "").strip().lower(): t.get("comentario", "") for t in c.get("comentarios_trechos", [])}
    if not e_bat:                                # nada de códigos de itens do BAT num atendimento com outro questionário
        comentarios = {k: v for k, v in comentarios.items() if not re.search(r"\bBAT\s?-?\d", v)}
    lista = lambda xs: "".join(f"<li>{esc(x)}</li>" for x in xs)

    # leitura guiada nas dimensões do questionário escolhido (api/leitura.py)
    itens, fora = leitura.remapear(itens, iid, [b["texto"] for b in blocos], est["escores"])
    classes, nomes = (DIM_CLASSE, DIM_NOME) if e_bat else leitura.rotulos(iid)
    if not e_bat:
        classes = {k: v for k, v in classes.items() if k in est["escores"]}
    legenda = "".join(f'<span><mark class="{k}">{esc(nomes[d])}</mark></span>' for d, k in classes.items())
    trechos, vistos_trechos = [], set()
    for i in itens:
        if not i.get("trecho"):
            continue
        chave_trecho = (i["trecho"].strip().lower(), i["dimensao"])   # o mesmo trecho ligado a dois itens aparece uma vez
        if chave_trecho in vistos_trechos:
            continue
        vistos_trechos.add(chave_trecho)
        comentario = comentarios.get(i["trecho"].strip().lower(), "")
        explicacao = (f"Associação {esc(i.get('forca') or 'moderada')}"
                      + (f", pela semelhança com “{esc(i['expressao'])}”." if i.get("expressao") else "."))
        trechos.append(f'<li><mark class="{classes[i["dimensao"]]}">{esc(i["trecho"])}</mark> '
                       f'<span class="forca">({esc(nomes[i["dimensao"]])})</span><br>{explicacao}'
                       + (f"<br><i>{esc(comentario)}</i>" if comentario else "") + "</li>")
    sem_trecho = [d for d in classes if not any(i.get("trecho") and i["dimensao"] == d for i in itens)]
    nota_ausentes = (f"<p class='aviso'>O relato não trouxe palavras associadas a: {esc(', '.join(nomes[d] for d in sem_trecho))}. "
                     "Os escores vêm só das respostas ao questionário.</p>") if sem_trecho else ""
    nota_temas = ("" if e_bat else
                  f"<p class='aviso'>Trechos do relato mostrados nas dimensões do {esc(est['instrumento'])}."
                  + (f" O relato também trouxe {esc(' e '.join(fora))}, temas que este questionário não mede: vale explorar na consulta."
                     if fora else "") + "</p>")

    leituras = {d.get("dimensao"): d.get("leitura", "") for d in c.get("leitura_por_dimensao", [])}
    pct = lambda d: f' (maior que {est["percentis"][d]}%)' if est.get("percentis") else ""
    cartoes = "".join(f'<div class="dimensao"><b>{esc(est["dimensoes_nomes"][d].capitalize())} · {br(est["escores"][d])}{pct(d)}</b>'
                      f'{esc(leituras.get(d, "") or leituras.get(est["dimensoes_nomes"][d], ""))}</div>' for d in est["escores"])
    evid = "".join(f"<li>{esc(e['afirmacao'])} [{e['fonte']}]</li>" for e in c.get("evidencias", []))
    refs, vistos = [], set()
    for f in analise["fontes"]:
        chave = f["referencia"]
        if f.get("tipo") == "pubmed":
            refs.append(f"<li>[{f['n']}] {esc(f['documento'])} <a href='{esc(chave)}'>{esc(chave)}</a></li>"); continue
        refs.append(f"<li>[{f['n']}] {esc(f['documento'])}" + ("" if chave in vistos else f"<br><span class='aviso'>{esc(chave)}</span>") + "</li>")
        vistos.add(chave)

    corpo = f"""<header><div><h1>Análise de apoio à profissional</h1>
<p class="aviso">Código do paciente {esc(sessao.codigo)} · {date.today().strftime('%d/%m/%Y')} · uso exclusivo da profissional responsável.</p></div>
<span class="selo">Gerada por IA</span></header>
<p class="ia">Texto gerado por inteligência artificial a partir do resumo de pré-consulta e de literatura científica.
Traz uma leitura de apoio, hipóteses e sugestões; <b>não é diagnóstico nem conclusão</b>. As decisões são da profissional.</p>
<h2>Escores e referência</h2>{_referencia_html(extras["referencia"]) if extras.get("referencia") else ""}
<h2>Panorama</h2><p>{esc(c.get('abertura', ''))}</p>
<h2>Relato × respostas</h2>{_relato_x_respostas_html(extras.get("relato_x_respostas", []), extras.get("forcas_origem"))}
<div class="coerencia{' divergente' if coer and coer.get('divergencias') else ''}"><b>{'Divergência entre o que a pessoa contou e o que respondeu' if coer and coer.get('divergencias') else ('Relato e respostas convergem' if coer and coer.get('coerentes') else 'Comparação entre o relato e as respostas')}</b>{esc(c.get('coerencia') or (coer or {}).get('resumo', ''))}</div>
{_fonte_html(extras.get("fonte"), extras.get("trecho_fonte"))}
<h2>Leitura guiada do relato</h2>{nota_temas}
<div class="legenda" aria-label="Legenda das cores">{legenda}</div>
{_relato(blocos, itens, "cores", e_bat, classes, nomes)}
<p>{esc(c.get('o_que_o_relato_mostra', ''))}</p>
<ul class="trechos">{''.join(trechos) or '<li>Nenhum trecho do relato foi associado a itens específicos.</li>'}</ul>{nota_ausentes}
<h2>Leitura por dimensão</h2><div class="dimensoes">{cartoes}</div>
<p class="aviso">{esc(est['instrumento'])}: {esc(est['escala_texto'])}. {esc(est['cortes_texto'])}</p>
{_padroes_html(extras["padroes"]) if extras.get("padroes") else ""}
{_escolha_html(extras.get("escolha"))}
<h2>Pontos a explorar na consulta</h2><ul>{lista(c.get('pontos_a_explorar', []))}</ul>
<h2>Sugestões para a conversa</h2><ul>{lista(c.get('sugestoes_de_conversa', []))}</ul>
<h2>Cuidados</h2><p>{esc(c.get('cuidados', ''))}</p>
<h2>O que diz a literatura</h2><ul>{evid}</ul>
{_artigos(analise["fontes"], artigos, citados(c))}
{_evolucao_html(extras.get("evolucao", []), est)}
<h2>Limitações</h2><p>{esc(c.get('limitacoes', ''))}</p>
{_modo_html(extras.get("modo_aplicacao"))}
{_transparencia_html(extras["transparencia"]) if extras.get("transparencia") else ""}
<footer><b>Referências bibliográficas</b><ol class="refs">{''.join(refs)}</ol>Origem do texto: {esc(analise['origem'])}.</footer>"""
    return _pagina(f"Análise de apoio {sessao.codigo}", corpo)
