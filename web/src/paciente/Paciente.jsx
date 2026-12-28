import { useCallback, useEffect, useRef, useState } from "react";
import { api, conectar } from "../api.js";
import { Aviso, BotaoPreferencias, Marca, TituloFocado } from "../componentes/Comuns.jsx";
import Icone from "../componentes/Icone.jsx";
import Mascote from "../componentes/Mascote.jsx";
import Guia from "./Guia.jsx";
import useDitado from "./useDitado.js";
import ModoVoz, { calar, useLeituraDisponivel } from "./ModoVoz.jsx";
import AvisoMicrofone, { pularAvisoMicrofone, lembrarAvisoMicrofone } from "./AvisoMicrofone.jsx";

const ETAPAS = ["Conte como está", "Aguarde a escolha", "Responda"];

function Etapas({ atual }) {
  return (
    <ol className="etapas" aria-label={`Etapa ${Math.min(atual, 3)} de 3`}>
      {ETAPAS.map((e, i) => {
        const n = i + 1;
        const est = atual > n ? "feita" : atual === n ? "atual" : "futura";
        return (
          <li key={e} data-estado={est} aria-current={est === "atual" ? "step" : undefined}>
            <span><span className="num">{n}.</span> {e}{est === "feita" && <span className="so-leitor"> (concluída)</span>}</span>
          </li>
        );
      })}
    </ol>
  );
}

export default function Paciente({ token }) {
  const [v, setV] = useState(null);
  const [erro, setErro] = useState("");
  const base = `/api/p/${token}`;

  const carregar = useCallback(() => api(base).then(setV).catch((e) => setErro(e.message)), [base]);
  useEffect(() => { carregar(); }, [carregar]);
  const ativo = !!v && !["concluida", "risco"].includes(v.estado);
  useEffect(() => {
    if (!ativo) return;
    return conectar(`/ws/p/${token}`, (ev) => { if (ev.tipo !== "progresso") carregar(); }, carregar);
  }, [token, ativo, carregar]);

  const enviar = async (caminho, corpo) => {
    setErro("");
    try { setV(await api(`${base}/${caminho}`, { metodo: "POST", corpo })); return true; }
    catch (e) { setErro(e.message); return false; }
  };

  const etapa = !v ? 0 : { consentimento: 0, relato: 1, perguntas: 1, aguardando_escolha: 2, questionario: 3, concluida: 4, risco: 0 }[v.estado];

  return (
    <div className="paciente">
      <a className="pular" href="#conteudo">Pular para o conteúdo</a>
      <header className="paciente-topo">
        <Marca subtitulo="pré-consulta" />
        <BotaoPreferencias />
      </header>
      <main id="conteudo" className="paciente-corpo">
        {etapa >= 1 && etapa <= 4 && <Etapas atual={etapa} />}
        {erro && !v && (
          <>
            <TituloFocado>Não foi possível abrir</TituloFocado>
            <Aviso tipo="atencao" papel="alert"><p>{erro}</p></Aviso>
          </>
        )}
        {erro && v && <div style={{ marginBottom: "1rem" }}><Aviso tipo="atencao" papel="alert"><p>{erro}</p></Aviso></div>}
        {!v && !erro && <p role="status">Carregando…</p>}
        {v?.estado === "consentimento" && <Consentimento v={v} aoAceitar={() => enviar("consentimento")} />}
        {(v?.estado === "relato" || v?.estado === "perguntas") && <Relato v={v} token={token} aoEnviar={(texto) => enviar("relato", { texto })} />}
        {v?.estado === "aguardando_escolha" && <Espera minutos={v.espera_minutos} />}
        {v?.estado === "questionario" && <Questionario q={v.questionario} rascunho={v.rascunho} base={base} token={token} microfone={!!v.voz}
          aoEnviar={(corpo) => enviar("respostas", corpo)} />}
        {v?.estado === "concluida" && <Concluida />}
        {v?.estado === "risco" && <Risco mensagem={v.mensagem} />}
      </main>
      {v && v.estado !== "risco" && <Guia token={token} estado={v.estado} microfone={!!v.voz} aoRisco={carregar} />}
    </div>
  );
}

function Consentimento({ v, aoAceitar }) {
  const [ok, setOk] = useState(false);
  const [falta, setFalta] = useState(false);
  // O botão nunca fica "desativado": botão desativado some da ordem do Tab, e quem usa leitor de tela nem sabe que ele existe.
  const comecar = () => { if (ok) aoAceitar(); else { setFalta(true); document.getElementById("aceite")?.focus(); } };
  // Nada sobre IA na tela do paciente: a IA é apoio à profissional, que pode usá-la ou não. Detalhes do tratamento
  // dos dados ficam no termo de consentimento da clínica, assinado na primeira consulta (README, Privacidade).
  const privacidade = "O sistema guarda só um código, não o seu nome.";
  return (
    <section aria-labelledby="t-consent">
      <div className="mascote-linha"><Mascote /><div className="balao"><p>Olá! Vou acompanhar você nesta etapa antes da consulta.</p></div></div>
      <h1 id="t-consent">Antes de começar</h1>
      <p>Esta conversa ajuda seu profissional a entender como você tem se sentido em relação ao <b>trabalho</b>, ao <b>cansaço</b> e ao <b>humor</b>. São três etapas, e leva cerca de 10 minutos.</p>
      <ul>
        <li>Primeiro, você conta com suas palavras, escrevendo ou falando.</li>
        <li>Depois, seu profissional escolhe um questionário. Você espera nesta tela.</li>
        <li>Por fim, você responde ao questionário.</li>
      </ul>
      <Aviso tipo="info" titulo="Quem vê suas respostas" cabecalho={2}>
        <p>Só o profissional que enviou este link. Você não verá resultados aqui: ele vai conversar com você sobre eles.</p>
        <p>{privacidade}</p>
      </Aviso>
      <p style={{ marginTop: "1rem" }}>Isto não é um diagnóstico. Se você não quiser continuar, pode fechar esta página e avisar seu profissional.</p>
      <div className="campo" style={{ display: "flex", gap: "0.75rem", alignItems: "flex-start" }}>
        <input id="aceite" type="checkbox" checked={ok} onChange={(e) => { setOk(e.target.checked); setFalta(false); }} style={{ width: 26, height: 26, marginTop: 2 }}
          aria-describedby={falta ? "aceite-falta" : undefined} aria-invalid={falta ? "true" : undefined} />
        <label htmlFor="aceite" style={{ fontWeight: 400 }}>Li e concordo em participar e em compartilhar minhas respostas com o meu profissional.</label>
      </div>
      {falta && <p className="erro-campo" id="aceite-falta" role="alert"><Icone nome="atencao" /><span>Para começar, marque a caixa “Li e concordo”.</span></p>}
      <button className="botao" aria-disabled={!ok} onClick={comecar}>Começar <Icone nome="avancar" /></button>
    </section>
  );
}

function Relato({ v, token, aoEnviar }) {
  const [texto, setTexto] = useState("");
  const [enviando, setEnviando] = useState(false);
  const ditado = useDitado(token, (frase) => setTexto((t) => (t ? `${t.trimEnd()} ${frase}` : frase)));
  const [ditou, setDitou] = useState(false);            // já usou o microfone: lembrar de conferir o texto
  const [aviso, setAviso] = useState(false);
  const comecarAFalar = () => { setDitou(true); ditado.iniciar(); };
  const tocarFalar = () => (pularAvisoMicrofone() ? comecarAFalar() : setAviso(true));
  const pergunta = v.estado === "perguntas";
  const enviar = async (e) => {
    e.preventDefault();
    if (!texto.trim()) return;
    ditado.parar();
    setEnviando(true);
    const ok = await aoEnviar(texto.trim());
    setEnviando(false);
    if (ok) setTexto("");
  };
  return (
    <form onSubmit={enviar} aria-busy={enviando}>
      <div className="mascote-linha">
        <Mascote estado={enviando ? "pensando" : ditado.gravando ? "ouvindo" : "neutro"} />
        <div className="balao" aria-live="polite">
          <p>{pergunta ? v.pergunta : "Conte com suas palavras como o trabalho tem afetado você nas últimas semanas. Pode escrever do seu jeito."}</p>
        </div>
      </div>
      <TituloFocado>{pergunta ? "Conte um pouco mais" : "Como você tem se sentido?"}</TituloFocado>
      <div className="campo">
        <label htmlFor="relato">Sua resposta
          <span className="dica" id="relato-dica">Escreva ou toque no microfone e fale. Você pode corrigir o texto antes de enviar.</span>
        </label>
        <div className="campo-escrita" key={pergunta ? v.pergunta : "relato"}>
          <textarea id="relato" value={texto} onChange={(e) => setTexto(e.target.value)} aria-describedby="relato-dica relato-contador"
            maxLength={6000} disabled={enviando} />
        </div>
        <div className="ditado">
          {v.voz && (
            <button type="button" className={`botao ${ditado.gravando ? "" : "secundario"}`}
              onClick={ditado.gravando ? ditado.parar : tocarFalar}
              aria-pressed={ditado.gravando}>
              <Icone nome={ditado.gravando ? "parar" : "microfone"} />{ditado.gravando ? "Parar de falar" : "Falar"}
            </button>
          )}
          {texto && <button type="button" className="botao discreto" onClick={() => setTexto("")}><Icone nome="fechar" />Apagar texto</button>}
          {ditado.gravando && <span className="ondas" aria-hidden="true"><i /><i /><i /></span>}
          {ditado.parcial && <span className="ao-vivo" aria-live="polite">{ditado.parcial}…</span>}
          {ditado.erro && <span className="erro-campo"><Icone nome="atencao" />{ditado.erro}</span>}
        </div>
        {v.voz && (ditado.gravando || (ditou && texto.trim())) && (
          <p className="dica-microfone" role="status">
            <Icone nome="microfone" />
            <span>{ditado.gravando ? "Ouvindo. Fale com calma e perto do aparelho."
              : "Confira o que foi escrito: com barulho por perto, algumas palavras podem sair trocadas. Você pode corrigir antes de enviar."}</span>
          </p>
        )}
        {v.voz && <AvisoMicrofone aberto={aviso} aoFechar={() => setAviso(false)}
          aoConfirmar={(naoMostrar) => {
            if (naoMostrar) lembrarAvisoMicrofone();
            setAviso(false); comecarAFalar();
          }} />}
        <p id="relato-contador" className="contador" style={{ marginTop: "0.4rem" }}>{texto.trim() ? texto.trim().split(/\s+/).length : 0} palavras</p>
      </div>
      {pergunta && v.restantes === 0 && <p className="contador">Esta é a última pergunta antes do questionário.</p>}
      <div className="acoes">
        <button className="botao" type="submit" disabled={!texto.trim() || enviando}>
          {enviando ? "Enviando…" : "Enviar"} {!enviando && <Icone nome="enviar" />}
        </button>
      </div>
    </form>
  );
}

function Espera({ minutos }) {
  const [demorou, setDemorou] = useState(false);
  useEffect(() => { const t = setTimeout(() => setDemorou(true), (minutos || 10) * 60000); return () => clearTimeout(t); }, [minutos]);
  return (
    <section className="espera" aria-live="polite">
      <Mascote estado="aguardando" />
      <TituloFocado>Obrigado! Agora é só aguardar</TituloFocado>
      <p>Seu profissional está escolhendo o questionário mais adequado para você. Esta tela muda sozinha quando ele terminar.</p>
      <p className="contador"><Icone nome="relogio" /> Costuma levar poucos minutos. Não feche esta página.</p>
      {demorou && (
        <Aviso tipo="info" titulo="Está demorando?">
          <p>Você pode fechar e voltar depois por este mesmo link, neste mesmo aparelho. Suas respostas ficam guardadas.</p>
        </Aviso>
      )}
    </section>
  );
}

function Questionario({ q, rascunho, base, token, microfone, aoEnviar }) {
  // Começa do que já foi salvo: se a aba fechou, a pessoa continua de onde parou.
  const [resp, setResp] = useState(() => ({ ...(rascunho?.respostas || {}) }));
  const [atende, setAtende] = useState(() => (rascunho?.nao_se_aplica == null ? null : !rascunho.nao_se_aplica));
  const [salvo, setSalvo] = useState("");                // "salvando" | "salvo" | "erro"
  const [enviando, setEnviando] = useState(false);
  const pular = q.nao_se_aplica && atende === false ? new Set(q.nao_se_aplica.itens) : new Set();
  const itens = q.itens.filter((it) => !pular.has(it.id));
  const [i, setI] = useState(() => {
    const r = rascunho?.respostas || {};
    const k = itens.findIndex((x) => r[x.id] === undefined);
    return k === -1 ? itens.length : k;
  });
  const retomou = useRef(Object.keys(rascunho?.respostas || {}).length > 0);
  const precisaPerguntarAtende = q.nao_se_aplica && atende === null && i >= q.itens.findIndex((it) => q.nao_se_aplica.itens.includes(it.id));
  const it = itens[i];
  const total = itens.length;
  const feitos = itens.filter((x) => resp[x.id] !== undefined).length;
  const revisao = i >= total;
  const legendaRef = useRef(null);
  useEffect(() => { legendaRef.current && legendaRef.current.focus(); }, [i, precisaPerguntarAtende]);
  // Teclado x toque. Com leitor de tela e teclado, as SETAS servem para ouvir as opções e já marcam a resposta
  // (comportamento padrão do navegador). Se a tela avançasse sozinha, a pessoa nunca chegaria a "Às vezes" ou "Sempre".
  // Então: pelo teclado, marcar não avança, e o Enter leva à próxima pergunta. Com toque ou clique, avança sozinho.
  const viaTeclado = useRef(false);
  const [dica, setDica] = useState("");
  // Modo voz (opcional): o aparelho lê cada pergunta; com o microfone local, a pessoa responde falando e confirma.
  // Opcional porque quem já usa leitor de tela ouviria duas vozes ao mesmo tempo.
  const leituraOk = useLeituraDisponivel();
  const [voz, setVoz] = useState(null);                  // null: ainda não escolheu; true/false
  const usou = useRef({ leitura: false, fala: false });
  useEffect(() => { if (voz) usou.current.leitura = true; }, [voz]);

  const salvar = (novas, nsa) => {
    setSalvo("salvando");
    api(`${base}/rascunho`, { metodo: "PUT", corpo: { respostas: novas, nao_se_aplica: nsa } })
      .then(() => setSalvo("salvo")).catch(() => setSalvo("erro"));
  };
  const escolher = (valor) => {
    const novas = { ...resp, [it.id]: valor };
    setResp(novas);
    salvar(novas, atende === null ? null : !atende);
    if (viaTeclado.current) { setDica("Para ir à próxima pergunta, aperte Enter."); return; }
    setTimeout(() => setI((x) => x + 1), 250);
  };
  const teclaNaOpcao = (e) => {
    if (["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Home", "End", " "].includes(e.key)) viaTeclado.current = true;
    if (e.key === "Enter" && resp[it.id] !== undefined) { e.preventDefault(); setDica(""); setI((x) => x + 1); }
  };
  const responderAtende = (sim) => { setAtende(sim); salvar(resp, !sim); };
  const responderPorVoz = (valor) => {
    usou.current.fala = true;
    if (precisaPerguntarAtende) return responderAtende(valor === "sim");
    const novas = { ...resp, [it.id]: valor };
    setResp(novas); salvar(novas, atende === null ? null : !atende); setDica(""); setI((x) => x + 1);
  };
  const voltarPorVoz = () => { if (i === 0 || precisaPerguntarAtende) return false; setI(i - 1); return true; };
  const enviar = async () => {
    setEnviando(true);
    const respostas = Object.fromEntries(itens.map((x) => [x.id, resp[x.id]]));
    calar();
    const modo = usou.current.fala ? "voz" : usou.current.leitura ? "voz_leitura" : "tela";
    await aoEnviar({ respostas, nao_se_aplica: atende === false, modo });
    setEnviando(false);
  };

  return (
    <section aria-labelledby="t-q">
      <h1 id="t-q" style={{ fontSize: "1.3rem" }}>{q.nome}</h1>
      {i === 0 && !resp[itens[0]?.id] && <p>{q.instrucao}</p>}
      {i === 0 && !resp[itens[0]?.id] && (
        <p className="contador">Ao tocar em uma resposta, a próxima pergunta aparece. No teclado, use as setas para escolher e Enter para avançar.</p>)}
      {retomou.current && feitos < total && <Aviso tipo="info"><p>Que bom que você voltou. Suas {feitos} respostas anteriores foram guardadas; continue de onde parou.</p></Aviso>}
      <div className="progresso" role="progressbar" aria-label="Itens respondidos" aria-valuemin={0} aria-valuemax={total} aria-valuenow={feitos}
        aria-valuetext={`${feitos} de ${total} respondidos`}><div style={{ width: `${(100 * feitos) / total}%` }} /></div>
      {leituraOk && voz === null && !revisao && (
        <div className="oferta-voz">
          <p><Icone nome="som" /><span><b>Prefere que eu leia as perguntas em voz alta?</b>
            {microfone ? " Você poderá responder falando, e eu confirmo cada resposta com você. Para eu entender bem, prefira um lugar tranquilo e silencioso e, se tiver, use fone de ouvido com microfone." : " Se tiver, use fone de ouvido: você ouve as perguntas com mais privacidade."}</span></p>
          <div className="botoes-escolha">
            <button type="button" className="botao" onClick={() => setVoz(true)}>Sim, ler em voz alta</button>
            <button type="button" className="botao secundario" onClick={() => setVoz(false)}>Não, vou ler na tela</button>
          </div>
        </div>
      )}
      {voz && (
        <ModoVoz token={token} microfone={microfone} aoResponder={responderPorVoz} aoVoltar={voltarPorVoz} aoEnviar={enviar}
          aoDesligar={() => setVoz(false)}
          etapa={precisaPerguntarAtende
            ? { tipo: "atende", texto: "No seu trabalho, você atende pessoas, como clientes, pacientes, alunos ou usuários?",
                opcoes: [{ valor: "sim", rotulo: "Sim, atendo pessoas" }, { valor: "nao", rotulo: q.nao_se_aplica.texto }] }
            : revisao ? { tipo: "revisao", total }
            : { tipo: "item", item: it, numero: i + 1, total, primeiro: i === 0 && feitos === 0, instrucao: q.instrucao }} />
      )}
      {precisaPerguntarAtende ? (
        <div role="group" aria-labelledby="t-atende" className="opcoes">
          <p id="t-atende" ref={legendaRef} tabIndex={-1} className="item-pergunta">No seu trabalho, você atende pessoas (clientes, pacientes, alunos ou usuários)?</p>
          <div className="botoes-escolha">
            <button type="button" className="botao secundario" onClick={() => responderAtende(true)}>Sim, atendo pessoas</button>
            <button type="button" className="botao secundario" onClick={() => responderAtende(false)}>{q.nao_se_aplica.texto}</button>
          </div>
        </div>
      ) : !revisao ? (
        <fieldset className="opcoes" key={it.id} onKeyDown={teclaNaOpcao} onPointerDown={() => { viaTeclado.current = false; }}>
          <legend ref={legendaRef} tabIndex={-1}>
            <span className="contador">Pergunta {i + 1} de {total} · {it.grupo}</span>
            <span className="item-pergunta" style={{ display: "block" }}>{it.texto}</span>
          </legend>
          {it.opcoes.map((o) => (
            <label className="opcao" key={o.valor}>
              <input type="radio" name={it.id} value={o.valor} checked={resp[it.id] === o.valor} onChange={() => escolher(o.valor)} />
              <span>{o.rotulo}</span>
            </label>
          ))}
        </fieldset>
      ) : (
        <div>
          <h2 ref={legendaRef} tabIndex={-1}>Tudo respondido</h2>
          <p>Você respondeu às {total} perguntas. Se quiser, volte para conferir alguma. Quando estiver pronto, envie.</p>
        </div>
      )}
      <div className="acoes">
        {i > 0 && !precisaPerguntarAtende && <button className="botao secundario" onClick={() => setI(i - 1)}><Icone nome="voltar" />Anterior</button>}
        {!revisao && !precisaPerguntarAtende && resp[it.id] !== undefined && (
          <button className="botao secundario" onClick={() => { setDica(""); setI(i + 1); }}>Próxima <Icone nome="avancar" /></button>
        )}
        {revisao && <button className="botao" onClick={enviar} disabled={enviando || feitos < total}>{enviando ? "Enviando…" : "Enviar respostas"}</button>}
        {leituraOk && voz === false && <button type="button" className="botao discreto" onClick={() => setVoz(true)}><Icone nome="som" />Ler em voz alta</button>}
      </div>
      <p className="contador salvamento" role="status" aria-live="polite">
        {dica && !revisao ? dica + " " : ""}{salvo === "salvando" ? "Salvando…" : salvo === "salvo" ? "Cada resposta fica salva: se a página fechar, é só abrir o link de novo." :
         salvo === "erro" ? "Não consegui salvar a última resposta. Confira a conexão; ela será enviada junto no final." : ""}
      </p>
    </section>
  );
}

function Concluida() {
  return (
    <section className="espera">
      <Mascote />
      <TituloFocado>Pronto, obrigado!</TituloFocado>
      <p>Suas respostas foram enviadas para o seu profissional. Ele vai conversar com você sobre elas na consulta.</p>
      <p className="contador">Você já pode fechar esta página ou devolver o aparelho.</p>
      <Aviso tipo="info"><p>Se precisar conversar com alguém agora, o CVV atende 24 horas, de graça, pelo telefone <b>188</b> ou em cvv.org.br.</p></Aviso>
    </section>
  );
}

function Risco({ mensagem }) {
  return (
    <section>
      <TituloFocado>Vamos pausar aqui</TituloFocado>
      <Aviso tipo="risco" papel="alert"><p>{mensagem}</p></Aviso>
      <div className="acoes">
        <a className="botao" href="tel:188"><Icone nome="conversa" />Ligar para o CVV (188)</a>
        <a className="botao secundario" href="tel:192">Emergência: SAMU (192)</a>
      </div>
      <p className="contador" style={{ marginTop: "1rem" }}>O CVV também atende por chat em cvv.org.br.</p>
    </section>
  );
}
