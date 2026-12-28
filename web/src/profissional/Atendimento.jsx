import { useCallback, useEffect, useRef, useState } from "react";
import { api, quando } from "../api.js";
import { Aviso, SeloDocs, SeloEstado, TituloFocado } from "../componentes/Comuns.jsx";
import Icone from "../componentes/Icone.jsx";
import Mascote from "../componentes/Mascote.jsx";
import { navegar } from "../nav.js";

const MARCOS = [
  ["link", "Link enviado"], ["consentimento", "Termo aceito"], ["relato", "Relato"],
  ["aguardando_escolha", "Escolha do questionário"], ["questionario", "Questionário"], ["concluida", "Documentos"],
];
const ORDEM = { link: 0, consentimento: 1, relato: 2, perguntas: 2, aguardando_escolha: 3, questionario: 4, concluida: 5, risco: 2 };
const FONTE = { trabalho: "tarefas e ambiente de trabalho", pessoas_atendidas: "atendimento a pessoas", vida_geral: "vida em geral, não só o trabalho", nao_clara: "não ficou clara" };

const ABAS = [["geral", "Relato e questionário", "lista"], ["documentos", "Documentos", "documento"], ["assistente", "Assistente clínico", "conversa"]];

// Atalho para o assistente dentro das outras abas: é ali que as dúvidas sobre o caso aparecem.
function AtalhoAssistente({ aoAbrir }) {
  return (
    <div className="atalho-assistente">
      <Icone nome="conversa" />
      <p>Dúvidas sobre este caso? O assistente clínico conhece o relato, os escores e os documentos, e cita a literatura.</p>
      <button type="button" className="botao secundario" onClick={aoAbrir}>Perguntar ao assistente</button>
    </div>
  );
}

export default function Atendimento({ id, evento, aoMudar }) {
  const [c, setC] = useState(null);
  const [erro, setErro] = useState("");
  const [aba, setAba] = useState(null);
  const carregar = useCallback(() => api(`/api/atendimentos/${id}`).then(setC).catch((e) => setErro(e.message)), [id]);
  useEffect(() => { carregar(); api(`/api/atendimentos/${id}/visto`, { metodo: "POST" }).then(aoMudar).catch(() => {}); }, [id]);
  useEffect(() => {
    if (evento && evento.sessao === id) { carregar(); if (evento.tipo === "concluida") setAba("documentos"); }
  }, [evento]);
  useEffect(() => { if (c && aba === null) setAba(c.estado === "concluida" ? "documentos" : "geral"); }, [c, aba]);

  // Padrão de abas acessível: setas (e Home/End) passam de uma aba para a outra; Tab entra no conteúdo.
  const teclaNasAbas = (e) => {
    const i = ABAS.findIndex(([k]) => k === aba);
    const j = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: ABAS.length - 1 }[e.key];
    if (j === undefined) return;
    e.preventDefault();
    const k = ABAS[(j + ABAS.length) % ABAS.length][0];
    setAba(k); setTimeout(() => document.getElementById(`aba-${k}`)?.focus(), 0);
  };

  if (erro) return <Aviso tipo="atencao" papel="alert"><p>{erro}</p></Aviso>;
  if (!c) return <p role="status">Carregando…</p>;
  const atual = c.estado === "concluida" && c.docs === "pronto" ? MARCOS.length : ORDEM[c.estado] ?? 0;

  return (
    <>
      <p><a href="/painel" onClick={(e) => { e.preventDefault(); navegar("/painel"); }}><Icone nome="voltar" /> Atendimentos</a></p>
      <div className="cabecalho">
        <div>
          <TituloFocado>{c.codigo}</TituloFocado>
          <p>Criado em {quando(c.criada_em)}{c.instrumento_nome ? ` · ${c.instrumento_nome}` : ""}</p>
        </div>
        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}><SeloEstado estado={c.estado} />{c.estado === "concluida" && <SeloDocs docs={c.docs} />}</div>
      </div>
      <Gerenciar c={c} aoMudar={() => { carregar(); aoMudar(); }} aoExcluir={aoMudar} />
      {c.progresso && (
        <p className="progresso-paciente" role="status"><Icone nome="relogio" /> O paciente está respondendo: <b>{c.progresso.respondidos} de {c.progresso.total}</b> itens salvos.</p>
      )}
      {c.alerta_risco && (
        <div className="alerta-risco"><Aviso tipo="risco" papel="alert" titulo="Sinais de risco no relato">
          <p>A aplicação foi interrompida e o paciente viu o CVV (188) e o SAMU (192). Entre em contato com ele assim que possível.</p></Aviso></div>
      )}
      {c.estado !== "risco" && (
        <ol className="linha-tempo" aria-label="Andamento">
          {MARCOS.map(([k, rotulo], i) => {
            const est = atual > i ? "feita" : atual === i ? "atual" : "futura";
            return <li key={k} data-estado={est} aria-current={est === "atual" ? "step" : undefined}>
              {rotulo}{est === "feita" && <span className="so-leitor"> (concluído)</span>}</li>;
          })}
        </ol>
      )}
      <div className="abas" role="tablist" aria-label="Seções do atendimento" onKeyDown={teclaNasAbas}>
        {ABAS.map(([k, r, icone]) => (
          <button key={k} role="tab" id={`aba-${k}`} aria-controls={`painel-${k}`} aria-selected={aba === k}
            tabIndex={aba === k ? 0 : -1} onClick={() => setAba(k)}><Icone nome={icone} />{r}</button>
        ))}
      </div>
      <div role="tabpanel" id={`painel-${aba}`} aria-labelledby={`aba-${aba}`}>
        {aba === "geral" && <Geral c={c} aoMudar={(novo) => { setC(novo); aoMudar(); }} />}
        {aba === "documentos" && <Documentos c={c} aoMudar={carregar} />}
        {aba !== "assistente" && <AtalhoAssistente aoAbrir={() => { setAba("assistente"); setTimeout(() => document.getElementById("aba-assistente")?.focus(), 0); }} />}
        {aba === "assistente" && <Assistente id={id} codigo={c.codigo} />}
      </div>
    </>
  );
}

// Ações sobre o atendimento: corrigir o código, novo link, arquivar e excluir. Nada usa diálogos do navegador:
// a confirmação aparece na própria página, com o foco levado até ela.
function Gerenciar({ c, aoMudar, aoExcluir }) {
  const [modo, setModo] = useState(null);              // null | "editar" | "excluir" | "link"
  const [codigo, setCodigo] = useState(c.codigo);
  const [link, setLink] = useState(null);
  const [copiado, setCopiado] = useState(false);
  const [erro, setErro] = useState("");
  const painel = useRef(null);
  useEffect(() => { if (modo) painel.current?.querySelector("input, button")?.focus(); }, [modo]);
  const encerrado = ["concluida", "risco"].includes(c.estado);
  const agir = async (fn) => { setErro(""); try { await fn(); } catch (e) { setErro(e.message); } };
  const salvarCodigo = (e) => { e.preventDefault(); agir(async () => {
    await api(`/api/atendimentos/${c.id}`, { metodo: "PATCH", corpo: { codigo: codigo.trim() } }); setModo(null); aoMudar(); }); };
  const arquivar = () => agir(async () => {
    await api(`/api/atendimentos/${c.id}`, { metodo: "PATCH", corpo: { arquivada: !c.arquivada } }); aoMudar(); });
  const excluir = () => agir(async () => {
    await api(`/api/atendimentos/${c.id}`, { metodo: "DELETE" }); navegar(c.arquivada ? "/painel/arquivados" : "/painel"); aoExcluir(); });
  const novoLink = () => agir(async () => { setLink(await api(`/api/atendimentos/${c.id}/novo-link`, { metodo: "POST" })); setCopiado(false); setModo("link"); });
  const copiar = async () => { try { await navigator.clipboard.writeText(link.link); setCopiado(true); } catch { painel.current?.querySelector("input")?.select(); } };

  return (
    <div className="gerenciar">
      <div className="gerenciar-botoes" role="group" aria-label="Ações do atendimento">
        <button className="botao discreto" aria-expanded={modo === "editar"} onClick={() => { setCodigo(c.codigo); setModo(modo === "editar" ? null : "editar"); }}><Icone nome="editar" />Editar código</button>
        {!encerrado && <button className="botao discreto" onClick={novoLink}><Icone nome="link" />Novo link</button>}
        <button className="botao discreto" onClick={arquivar}><Icone nome="arquivo" />{c.arquivada ? "Desarquivar" : "Arquivar"}</button>
        {!encerrado && <button className="botao discreto perigo" aria-expanded={modo === "excluir"} onClick={() => setModo(modo === "excluir" ? null : "excluir")}><Icone nome="lixeira" />Excluir</button>}
      </div>
      {erro && <Aviso tipo="atencao" papel="alert"><p>{erro}</p></Aviso>}
      <div ref={painel}>
        {modo === "editar" && (
          <form className="cartao gerenciar-painel" onSubmit={salvarCodigo}>
            <div className="campo"><label htmlFor="ed-codigo">Código do paciente</label>
              <input id="ed-codigo" value={codigo} maxLength={40} onChange={(e) => setCodigo(e.target.value)} aria-describedby="ed-dica" />
              <span id="ed-dica" className="dica">Só o código, nunca o nome. A troca fica registrada no histórico.</span></div>
            <div className="acoes"><button className="botao" disabled={!codigo.trim() || codigo.trim() === c.codigo}>Salvar</button>
              <button type="button" className="botao secundario" onClick={() => setModo(null)}>Cancelar</button></div>
          </form>
        )}
        {modo === "link" && link && (
          <div className="cartao gerenciar-painel">
            <div className="campo"><label htmlFor="ed-link">Novo link: o anterior deixou de valer</label>
              <input id="ed-link" readOnly value={link.link} onFocus={(e) => e.target.select()} />
              <span className="dica">Vale até {quando(link.expira_em)}. Pode ser aberto em outro aparelho. O que o paciente já respondeu continua salvo.</span></div>
            <div className="acoes"><button className="botao" onClick={copiar}><Icone nome="copiar" />{copiado ? "Copiado" : "Copiar link"}</button>
              <button className="botao secundario" onClick={() => setModo(null)}>Fechar</button></div>
          </div>
        )}
        {modo === "excluir" && (
          <div className="cartao gerenciar-painel perigo" role="alertdialog" aria-labelledby="ex-t" aria-describedby="ex-d">
            <h3 id="ex-t">Excluir {c.codigo}?</h3>
            <p id="ex-d">Apaga o link, o relato e as respostas deste atendimento. Não dá para desfazer.</p>
            <div className="acoes"><button className="botao perigo" onClick={excluir}><Icone nome="lixeira" />Excluir de vez</button>
              <button className="botao secundario" onClick={() => setModo(null)}>Cancelar</button></div>
          </div>
        )}
        {encerrado && modo === null && <p className="dica" style={{ margin: 0 }}>Atendimentos concluídos ou com alerta de risco são registro clínico: não são excluídos, só arquivados.</p>}
      </div>
    </div>
  );
}

function Geral({ c, aoMudar }) {
  const [erro, setErro] = useState("");
  const escolher = async (instrumento) => {
    setErro("");
    try { aoMudar(await api(`/api/atendimentos/${c.id}/escolher`, { metodo: "POST", corpo: { instrumento } })); }
    catch (e) { setErro(e.message); }
  };
  return (
    <div className="grade-2">
      <section aria-labelledby="t-relato">
        <h2 id="t-relato">O que a pessoa contou</h2>
        {!c.relato.length && (
          <div className="cartao">
            <p>O paciente ainda não escreveu. {["link", "consentimento"].includes(c.estado) ? "Ele ainda não abriu o link ou está lendo o termo." : ""}</p>
          </div>
        )}
        {c.relato.map((b, i) => (
          <div className="relato-bloco" key={i}><span className="titulo">{b.titulo}</span><blockquote>“{b.texto}”</blockquote></div>
        ))}
        {c.fonte && (
          <div className="cartao" style={{ marginTop: "1rem" }}>
            <h3>Leitura do analista</h3>
            {c.fonte && <p><b>De onde vem o cansaço:</b> {FONTE[c.fonte] || c.fonte}.</p>}
            {c.relato_insuficiente && <Aviso tipo="atencao"><p>O relato trouxe pouca informação mesmo depois de {c.perguntas_feitas} pergunta(s). As sugestões ao lado são menos específicas.</p></Aviso>}
          </div>
        )}
      </section>
      <section aria-labelledby="t-ranking">
        <h2 id="t-ranking">Questionários sugeridos</h2>
        {erro && <div style={{ marginBottom: "1rem" }}><Aviso tipo="atencao" papel="alert"><p>{erro}</p></Aviso></div>}
        {!c.ranking.length ? (
          <div className="cartao vazio" style={{ padding: "1.5rem" }}><Mascote estado="aguardando" />
            <p>As sugestões aparecem aqui, sozinhas, assim que o paciente terminar o relato.</p></div>
        ) : (
          <>
            {c.estado === "aguardando_escolha" && (
              <Aviso tipo="atencao" titulo="O paciente está aguardando a sua escolha"><p>A ordem é uma sugestão. A decisão é sua: qualquer um dos três pode ser aplicado.</p></Aviso>
            )}
            <ol className="ranking" style={{ marginTop: "1rem" }}>
              {c.ranking.map((x) => <Sugestao key={x.id} x={x} c={c} aoEscolher={escolher} />)}
            </ol>
          </>
        )}
      </section>
    </div>
  );
}

function Sugestao({ x, c, aoEscolher }) {
  const maior = Math.max(...x.aspectos.map((a) => a.pontos), 0.01);
  const escolhida = c.instrumento === x.id;
  return (
    <li className={`cartao sugestao${x.posicao === 1 ? " primeira" : ""}${escolhida ? " escolhida" : ""}`}>
      <span className="posicao" aria-hidden="true">{x.empate ? x.empate.join("–") : x.posicao}</span>
      <h3><span className="so-leitor">Sugestão {x.empate ? `${x.empate.join(" e ")}, empatadas` : x.posicao}: </span>{x.nome}</h3>
      <p className="contador" style={{ margin: 0 }}>{x.itens} itens · versão completa</p>
      {x.ordem_padrao ? (
        <p className="selo-padrao"><Icone nome="info" />Ordem padrão: sem evidência no relato{x.empate ? ` · empatado (${x.empate.join("º e ")}º)` : ""}</p>
      ) : (
        <div className="aderencia">
          <div className="barra" aria-hidden="true"><div style={{ width: `${x.aderencia}%` }} /></div>
          <span><b>{x.aderencia}%</b> <span className="contador">do peso total</span>{x.empate && <span className="contador"> · empatado</span>}</span>
        </div>
      )}
      <p style={{ marginBottom: "0.4rem" }}><b>O que pesou</b></p>
      <ul className="aspectos">
        {x.aspectos.map((a, i) => (
          <li key={i}>
            {!x.ordem_padrao && <div className="mini" aria-hidden="true"><div style={{ width: `${(100 * a.pontos) / maior}%` }} /></div>}
            <div>{i === 0 && <span className="so-leitor">Aspecto principal: </span>}{a.rotulo}{a.evidencia && <q>{a.evidencia}</q>}</div>
          </li>
        ))}
      </ul>
      <p className="justificativa">{x.justificativa}</p>
      {c.estado === "aguardando_escolha" && (
        <button className={`botao ${x.posicao === 1 ? "" : "secundario"}`} onClick={() => aoEscolher(x.id)}>
          Aplicar o {x.nome}
        </button>
      )}
      {escolhida && <span className="selo ok"><Icone nome="ok" />Escolhido por você</span>}
    </li>
  );
}

function Documentos({ c, aoMudar }) {
  const [doc, setDoc] = useState("resumo");
  const [conc, setConc] = useState(null);
  const [salvo, setSalvo] = useState("");
  const [erro, setErro] = useState("");
  const temResumo = !!c.resumo;
  useEffect(() => { if (temResumo) api(`/api/atendimentos/${c.id}/conclusao`).then(setConc); }, [c.id, temResumo]);
  const salvar = async (e) => {
    e.preventDefault(); setErro("");
    try { const r = await api(`/api/atendimentos/${c.id}/conclusao`, { metodo: "PUT", corpo: conc }); setSalvo(`Salva às ${quando(r.atualizada_em)}`); }
    catch (er) { setErro(er.message); }
  };
  if (c.estado !== "concluida") return <div className="cartao vazio"><Mascote estado="aguardando" /><p>Os documentos ficam prontos depois que o paciente responder ao questionário.</p></div>;
  return (
    <>
      {c.referencia && (
        <section aria-labelledby="t-escores" style={{ marginBottom: "1.5rem" }}>
          <h2 id="t-escores">Escores: {c.instrumento_nome}</h2>
          {c.modo_aplicacao && c.modo_aplicacao !== "tela" && (
            <p className="selo-modo"><Icone nome="info" />{c.modo_aplicacao === "voz"
              ? "Aplicado em modo voz: perguntas lidas em voz alta e respostas faladas, confirmadas pela pessoa."
              : "Aplicado com leitura em voz alta: perguntas lidas pelo sistema, respostas na tela."}</p>)}
          <Referencia r={c.referencia} />
        </section>
      )}
      {["processando"].includes(c.docs) && <Aviso tipo="info" titulo="Preparando os documentos"><p>Os agentes estão escrevendo. Esta tela atualiza sozinha.</p></Aviso>}
      {temResumo && (
        <>
          <div className="segmentado" style={{ maxWidth: "26rem", margin: "1rem 0" }} role="group" aria-label="Documento">
            <button aria-pressed={doc === "resumo"} onClick={() => setDoc("resumo")}>Resumo (CFP 06/2019)</button>
            <button aria-pressed={doc === "analise"} onClick={() => setDoc("analise")} disabled={!c.analise}>Análise de apoio</button>
          </div>
          <iframe className="documento" title={doc === "resumo" ? "Resumo de pré-consulta" : "Análise de apoio"}
            src={`/api/atendimentos/${c.id}/${doc === "resumo" ? "resumo" : "analise"}.html?v=${c.docs}`} />
          <div className="acoes">
            <a className="botao secundario" href={`/api/atendimentos/${c.id}/${doc === "resumo" ? "resumo" : "analise"}.html`} target="_blank" rel="noreferrer">
              <Icone nome="documento" />Abrir para imprimir</a>
            <button className="botao discreto" onClick={async () => { await api(`/api/atendimentos/${c.id}/regerar`, { metodo: "POST", corpo: { etapa: doc === "resumo" ? "resumo" : "analise" } }); aoMudar(); }}>
              Gerar de novo</button>
          </div>
          {conc && (
            <form className="cartao" onSubmit={salvar} style={{ marginTop: "1.5rem" }}>
              <h2>Conclusão da profissional</h2>
              <p className="contador">Escrita só por você. Nenhuma inteligência artificial lê ou escreve este campo.</p>
              {erro && <Aviso tipo="atencao" papel="alert"><p>{erro}</p></Aviso>}
              <div className="campo"><label htmlFor="conclusao">Conclusão</label>
                <textarea id="conclusao" value={conc.texto} onChange={(e) => setConc({ ...conc, texto: e.target.value })} /></div>
              <div className="grade-2">
                <div className="campo"><label htmlFor="assin-nome">Nome na assinatura</label>
                  <input id="assin-nome" type="text" value={conc.profissional_nome} onChange={(e) => setConc({ ...conc, profissional_nome: e.target.value })} /></div>
                <div className="campo"><label htmlFor="assin-crp">CRP</label>
                  <input id="assin-crp" type="text" value={conc.profissional_crp} onChange={(e) => setConc({ ...conc, profissional_crp: e.target.value })} /></div>
              </div>
              <div className="acoes"><button className="botao" type="submit">Salvar conclusão</button><span role="status" className="contador">{salvo}</span></div>
            </form>
          )}
        </>
      )}
    </>
  );
}

const PERGUNTAS_PRONTAS = ["O que mais chama atenção neste caso?", "Por que este questionário foi sugerido em primeiro lugar?",
  "Que perguntas posso fazer na consulta?", "O que a literatura diz sobre a dimensão mais alta?"];

function Assistente({ id, codigo }) {
  const [msgs, setMsgs] = useState([]);
  const [texto, setTexto] = useState("");
  const [esperando, setEsperando] = useState(false);
  const fim = useRef(null);
  useEffect(() => { fim.current?.scrollIntoView({ block: "end" }); }, [msgs]);
  const perguntar = async (pergunta) => {
    if (!pergunta.trim() || esperando) return;
    const historico = msgs.map((m) => ({ papel: m.eu ? "usuario" : "assistente", texto: m.texto }));
    setMsgs((m) => [...m, { eu: true, texto: pergunta }]); setTexto(""); setEsperando(true);
    try {
      const r = await api(`/api/atendimentos/${id}/assistente`, { metodo: "POST", corpo: { pergunta, historico } });
      setMsgs((m) => [...m, { eu: false, texto: r.texto, fontes: r.fontes, trechos: r.trechos }]);
    } catch (e) { setMsgs((m) => [...m, { eu: false, texto: e.message }]); }
    setEsperando(false);
  };
  return (
    <section aria-labelledby="t-assist">
      <h2 id="t-assist">Assistente clínico</h2>
      <p className="contador">Conhece o caso {codigo} e a literatura do sistema. Sugere e explica; não diagnostica. As decisões são suas.</p>
      <div className="chat-prof">
        <div className="conversa" aria-live="polite">
          {!msgs.length && (
            <div className="sugestoes" aria-label="Perguntas sugeridas">{PERGUNTAS_PRONTAS.map((p) => <button key={p} onClick={() => perguntar(p)}>{p}</button>)}</div>
          )}
          {msgs.map((m, i) => (
            <div key={i} className={`msg ${m.eu ? "eu" : "ia"}`} style={{ whiteSpace: "pre-wrap" }}>
              <span className="quem">{m.eu ? "Você" : "Assistente"}</span>{m.texto}
              {m.trechos?.length > 0 && <ul className="fontes">{m.trechos.map((t, k) => <li key={k}>{t}</li>)}</ul>}
              {m.fontes?.length > 0 && <div className="fontes">Fontes: {m.fontes.map((f) => `[${f.n}] ${f.documento}`).join(" · ")}</div>}
            </div>
          ))}
          {esperando && <div className="msg ia" role="status"><span className="quem">Assistente</span>Analisando o caso…</div>}
          <div ref={fim} />
        </div>
        <form className="conversa-form" onSubmit={(e) => { e.preventDefault(); perguntar(texto); }}>
          <label htmlFor="assist-campo" className="so-leitor">Pergunta ao assistente</label>
          <input id="assist-campo" type="text" value={texto} onChange={(e) => setTexto(e.target.value)} placeholder="Pergunte sobre o caso" />
          <button className="botao" type="submit" disabled={!texto.trim() || esperando}><Icone nome="enviar" />Enviar</button>
        </form>
      </div>
    </section>
  );
}


const BR = (v) => Number(v).toFixed(2).replace(".", ",");
const pos = (v, lo, hi) => Math.max(0, Math.min(100, (100 * (v - lo)) / (hi - lo)));

// Régua oficial só no Burnout Assessment Tool (cortes do manual). Nos outros, só barras: sem regra inventada.
// A cor nunca está sozinha: nome da zona escrito, marcador de posição, textura e claridades bem diferentes.
function Referencia({ r }) {
  const g = r.regua;
  const { minimo: lo, maximo: hi } = r;
  return (
    <div className="referencia">
      {g && (
        <div className="cartao regua-cartao">
          <p style={{ marginTop: 0 }}>Escore total <b>{BR(g.total)}</b> <span className={`zona-selo z-${g.zona.chave}`}>{g.zona.nome} · {g.zona.sentido}</span>
            {g.percentil_total != null && <span className="contador"> · maior que {g.percentil_total}% da amostra brasileira</span>}</p>
          <div className="regua" role="img" aria-label={`Régua: total ${BR(g.total)}, ${g.zona.nome}, ${g.zona.sentido}. Cortes ${BR(g.cortes[0])} e ${BR(g.cortes[1])}.`}>
            <div className="regua-marcador" style={{ left: `${pos(g.total, lo, hi)}%` }} aria-hidden="true"><span>{BR(g.total)}</span></div>
            <div className="regua-faixas" aria-hidden="true">
              <div className="z-verde" style={{ width: `${pos(g.cortes[0], lo, hi)}%` }} />
              <div className="z-laranja" style={{ width: `${pos(g.cortes[1], lo, hi) - pos(g.cortes[0], lo, hi)}%` }} />
              <div className="z-vermelha" style={{ flex: 1 }} />
            </div>
            <div className="regua-escala" aria-hidden="true"><span>{BR(lo)}</span><span>{BR(g.cortes[0])}</span><span>{BR(g.cortes[1])}</span><span>{BR(hi)}</span></div>
          </div>
          <ul className="zonas-legenda">
            <li><i className="z-verde" aria-hidden="true" />Zona verde · sem risco (abaixo de {BR(g.cortes[0])})</li>
            <li><i className="z-laranja" aria-hidden="true" />Zona laranja · em risco ({BR(g.cortes[0])} a {BR(g.cortes[1])})</li>
            <li><i className="z-vermelha" aria-hidden="true" />Zona vermelha · risco muito alto ({BR(g.cortes[1])} ou mais)</li>
          </ul>
          <p className="contador" style={{ marginBottom: 0 }}>{g.aviso}</p>
        </div>
      )}
      <h3 style={{ marginTop: g ? "1.25rem" : 0 }}>Por dimensão{!g && <span className="contador"> · este questionário não tem pontos de corte oficiais</span>}</h3>
      <ul className="barras-dim">
        {r.dimensoes.map((d, k) => (
          <li key={d.id}>
            <span className="nome">{d.nome.replace(/^./, (x) => x.toUpperCase())}</span>
            <span className="trilho" aria-hidden="true"><span className={`b${k % 4}`} style={{ width: `${pos(d.valor, lo, hi)}%` }} /></span>
            <b>{BR(d.valor)}</b>
            {d.percentil != null && <span className="contador pct">maior que {d.percentil}% da amostra brasileira</span>}
          </li>
        ))}
      </ul>
      <p className="contador">Escala de {BR(lo)} a {BR(hi)}. Pontuação oficial do instrumento, calculada pelo sistema.</p>
    </div>
  );
}
