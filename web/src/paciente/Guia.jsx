import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { ESCALAS, mudarPrefs } from "../prefs.js";
import Icone from "../componentes/Icone.jsx";
import Mascote from "../componentes/Mascote.jsx";
import AvisoMicrofone, { lembrarAvisoMicrofone, pularAvisoMicrofone } from "./AvisoMicrofone.jsx";
import { calar, falar, useLeituraDisponivel } from "./ModoVoz.jsx";
import useDitado from "./useDitado.js";

const SUGESTOES = {
  consentimento: ["Quem vê minhas respostas?", "Quanto tempo leva?"],
  relato: ["O que devo escrever?", "Posso falar em vez de escrever?", "As letras estão pequenas"],
  perguntas: ["Por que outra pergunta?", "O que devo escrever?"],
  aguardando_escolha: ["Por que estou esperando?", "Posso fechar a página?"],
  questionario: ["E se eu não souber o que marcar?", "Quanto falta?"],
  concluida: ["E agora, o que acontece?"],
};

const proxima = (e) => ESCALAS.find((x) => x > e) ?? e;
const anterior = (e) => [...ESCALAS].reverse().find((x) => x < e) ?? e;
const MAIOR = ESCALAS[ESCALAS.length - 1];
const ACOES = {
  letra_maior: (p) => ({ escala: Math.max(proxima(p.escala), 1.25) }),
  contraste_alto: () => ({ contraste: "alto" }),
  tema_escuro: () => ({ tema: "escuro" }),
  tema_claro: () => ({ tema: "claro" }),
  contraste_normal: () => ({ contraste: "normal" }),
  letra_menor: (p) => ({ escala: anterior(p.escala) }),
};
const AJUSTES = " Tamanho, contraste e modo escuro também ficam no botão Ajustes (o ícone de sol, no alto da tela).";

// O zoom do próprio aparelho, para quando a página já está no maior tamanho.
function dicaZoom() {
  if (matchMedia("(pointer: coarse)").matches) return "afaste dois dedos na tela para ampliar";
  if (/Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent)) return "aperte ⌘ e + juntos";
  return "aperte Ctrl e + juntos";
}

// O que está valendo na página agora (lido da própria página, não do que pedimos).
// "escura" é a cor EFETIVA: no modo "sistema", a tela segue o aparelho.
function naTela() {
  const r = document.documentElement;
  const tema = r.getAttribute("data-tema") || "sistema";
  const escura = tema === "escuro" || (tema === "sistema" && matchMedia("(prefers-color-scheme: dark)").matches);
  return { escala: Number(getComputedStyle(r).getPropertyValue("--escala")) || 1,
           contraste: r.getAttribute("data-contraste") || "normal", tema, escura };
}

// Aplica a ação e escreve a resposta conforme o que REALMENTE mudou.
function aplicar(acao) {
  const viuAntes = naTela();
  const antes = mudarPrefs(ACOES[acao]);
  const agora = naTela();
  if (acao === "tema_claro") {
    if (viuAntes.escura && !agora.escura) return { antes, mudou: true, texto: "Pronto, deixei a tela clara." + AJUSTES };
    return { antes, mudou: false, texto: "A tela já está clara." + AJUSTES };
  }
  if (acao === "tema_escuro") {
    if (!viuAntes.escura && agora.escura) return { antes, mudou: true, texto: "Pronto, coloquei a tela no modo escuro." + AJUSTES };
    return { antes, mudou: false, texto: "O modo escuro já está ligado." + AJUSTES };
  }
  if (acao === "contraste_normal") {
    if (viuAntes.contraste === "alto" && agora.contraste !== "alto") return { antes, mudou: true, texto: "Pronto, voltei o contraste ao normal." + AJUSTES };
    return { antes, mudou: false, texto: "O contraste já está no normal." + AJUSTES };
  }
  if (acao === "letra_menor") {
    if (agora.escala < viuAntes.escala) return { antes, mudou: true, texto: "Pronto, diminuí as letras desta página." + AJUSTES };
    return { antes, mudou: false, texto: "As letras já estão no tamanho normal da página." + AJUSTES };
  }
  if (acao === "letra_maior") {
    if (agora.escala > antes.escala) return { antes, mudou: true, texto: "Pronto, aumentei as letras desta página. Se ainda estiver pequeno, toque em “Aumentar mais”." + AJUSTES };
    return { antes, mudou: false, texto: `As letras já estão no maior tamanho desta página. Para ampliar mais, ${dicaZoom()}.` };
  }
  if (acao === "contraste_alto") {
    if (agora.contraste === "alto" && antes.contraste !== "alto") return { antes, mudou: true, texto: "Pronto, deixei o contraste mais forte." + AJUSTES };
    return { antes, mudou: false, texto: "O contraste forte já está ligado. Se a tela ainda cansar a vista, experimente o modo escuro." };
  }
  return { antes, mudou: false, texto: AJUSTES.trim() };
}

// Botões embaixo da resposta do guia.
function Acao({ acao, antes, mudou }) {
  const [, atualizar] = useState(0);
  const [desfeito, setDesfeito] = useState(false);
  if (desfeito) return <p className="acao-guia-status" role="status">Voltei como estava.</p>;
  const { escala, tema } = naTela();
  const fazer = (fn) => { mudarPrefs(fn); atualizar((n) => n + 1); };
  return (
    <div className="acao-guia">
      {acao === "letra_maior" && mudou && (escala < MAIOR
        ? <button type="button" className="botao secundario" onClick={() => fazer((p) => ({ escala: proxima(p.escala) }))}>Aumentar mais</button>
        : <p className="acao-guia-status" role="status">Agora está no maior tamanho da página. Para ampliar mais, {dicaZoom()}.</p>)}
      {acao === "letra_menor" && mudou && escala > 1 && (
        <button type="button" className="botao secundario" onClick={() => fazer((p) => ({ escala: anterior(p.escala) }))}>Diminuir mais</button>)}
      {acao === "contraste_alto" && !mudou && tema !== "escuro" && (
        <button type="button" className="botao secundario" onClick={() => fazer(() => ({ tema: "escuro" }))}>Ligar o modo escuro</button>)}
      {(mudou || (acao === "contraste_alto" && tema === "escuro")) && <button type="button" className="botao-link" onClick={() => { mudarPrefs(() => antes); setDesfeito(true); }}>Voltar como estava</button>}
    </div>
  );
}

// Guia do paciente: explica a etapa; não interpreta, não vê resultados e não sugere respostas.
// O guia também ouve e fala: quem tem dificuldade para escrever não pode depender de um chat só de texto.
// - Microfone (Vosk local): a pessoa fala a dúvida, e a pergunta vai sozinha quando ela termina a frase.
// - Respostas em voz alta (voz do próprio aparelho): liga no botão "Ouvir respostas" ou sozinha quando a pessoa pergunta falando.
export default function Guia({ token, estado, microfone, aoRisco }) {
  const [aberto, setAberto] = useState(false);
  const [msgs, setMsgs] = useState([]);
  const [texto, setTexto] = useState("");
  const [esperando, setEsperando] = useState(false);
  const leituraOk = useLeituraDisponivel();
  const [ouvir, setOuvir] = useState(false);              // ler as respostas em voz alta
  const ouvirRef = useRef(false); ouvirRef.current = ouvir;
  const [aviso, setAviso] = useState(false);
  const campo = useRef(null);
  const botao = useRef(null);
  const fim = useRef(null);
  const perguntarRef = useRef(null);
  const pararRef = useRef(null);
  const ditado = useDitado(token, (frase) => { pararRef.current?.(); perguntarRef.current?.(frase, true); });
  pararRef.current = ditado.parar;
  useEffect(() => { if (aberto) campo.current?.focus(); }, [aberto]);
  useEffect(() => { fim.current?.scrollIntoView({ block: "end" }); }, [msgs]);
  const responder = (m) => {                              // mostra a resposta e, se a leitura estiver ligada, fala
    setMsgs((x) => [...x, m]);
    if (ouvirRef.current && leituraOk) falar(m.texto);
  };
  const perguntar = async (pergunta, porVoz = false) => {
    if (!pergunta.trim() || esperando) return;
    if (porVoz && leituraOk) { setOuvir(true); ouvirRef.current = true; }   // perguntou falando: a resposta vem falada
    calar();
    const historico = msgs.map((m) => ({ papel: m.eu ? "usuario" : "assistente", texto: m.texto }));
    setMsgs((m) => [...m, { eu: true, texto: pergunta }]); setTexto(""); setEsperando(true);
    try {
      const r = await api(`/api/p/${token}/guia`, { metodo: "POST", corpo: { pergunta, historico } });
      if (r.acao && ACOES[r.acao]) {
        const feito = aplicar(r.acao);
        responder({ eu: false, texto: feito.texto, acao: r.acao, antes: feito.antes, mudou: feito.mudou });
      } else responder({ eu: false, texto: r.texto });
      if (r.risco) aoRisco();
    } catch { responder({ eu: false, texto: "Não consegui responder agora. Tente de novo em instantes." }); }
    setEsperando(false);
  };
  perguntarRef.current = perguntar;
  const comecarAFalar = () => { calar(); ditado.iniciar(); };
  const tocarMicrofone = () => {
    if (ditado.gravando) return ditado.parar();
    return pularAvisoMicrofone() ? comecarAFalar() : setAviso(true);
  };
  const alternarOuvir = () => { if (ouvir) calar(); setOuvir(!ouvir); };
  const fechar = () => { calar(); ditado.parar(); setAberto(false); setTimeout(() => botao.current?.focus(), 0); };

  if (!aberto) {
    return (
      <button ref={botao} className="botao guia-botao" onClick={() => setAberto(true)} aria-haspopup="dialog">
        <Icone nome="ajuda" />Ajuda
      </button>
    );
  }
  return (
    <section className="guia" role="dialog" aria-modal="false" aria-labelledby="t-guia" onKeyDown={(e) => e.key === "Escape" && fechar()}>
      <div className="guia-topo">
        <Mascote estado={esperando ? "pensando" : "neutro"} />
        <h2 id="t-guia">Guia do PerAI</h2>
        {leituraOk && (
          <button type="button" className={`botao ${ouvir ? "" : "secundario"} ouvir-botao`} aria-pressed={ouvir} onClick={alternarOuvir}
            aria-label="Ouvir as respostas em voz alta" title="Ouvir as respostas em voz alta">
            <Icone nome="som" />{ouvir ? "Ouvindo" : "Ouvir"}</button>
        )}
        <button className="botao discreto icone-botao" onClick={fechar} aria-label="Fechar o guia"><Icone nome="fechar" /></button>
      </div>
      <div className="conversa" aria-live="polite">
        <div className="msg ia"><span className="quem">Guia</span>Oi! Eu explico cada etapa. Não vejo suas respostas nem resultados.</div>
        {msgs.map((m, i) => (
          <div key={i} className={`msg ${m.eu ? "eu" : "ia"}`}><span className="quem">{m.eu ? "Você" : "Guia"}</span>{m.texto}
            {m.acao && <Acao acao={m.acao} antes={m.antes} mudou={m.mudou} />}
            {!m.eu && leituraOk && (
              <button type="button" className="botao-link ouvir-msg" onClick={() => falar(m.texto)}><Icone nome="som" />Ouvir esta resposta</button>)}</div>
        ))}
        {esperando && <div className="msg ia" role="status"><span className="quem">Guia</span>Pensando…</div>}
        {!msgs.length && (
          <div className="sugestoes" aria-label="Perguntas comuns">
            {(SUGESTOES[estado] || []).map((s) => <button key={s} onClick={() => perguntar(s)}>{s}</button>)}
          </div>
        )}
        <div ref={fim} />
      </div>
      <form className="conversa-form" onSubmit={(e) => { e.preventDefault(); perguntar(texto); }}>
        <label htmlFor="guia-campo" className="so-leitor">Sua pergunta ao guia</label>
        <input id="guia-campo" ref={campo} type="text" value={ditado.gravando ? ditado.parcial : texto} readOnly={ditado.gravando}
          onChange={(e) => setTexto(e.target.value)} placeholder={ditado.gravando ? "Ouvindo… fale a sua dúvida" : microfone ? "Escreva ou fale sua dúvida" : "Escreva sua dúvida"} />
        {microfone && (
          <button type="button" className={`botao icone-botao ${ditado.gravando ? "gravando" : "secundario"}`} onClick={tocarMicrofone}
            aria-pressed={ditado.gravando} aria-label={ditado.gravando ? "Parar de falar" : "Falar a dúvida"}>
            <Icone nome={ditado.gravando ? "parar" : "microfone"} /></button>
        )}
        <button className="botao icone-botao" type="submit" aria-label="Enviar pergunta" disabled={!texto.trim() || esperando || ditado.gravando}><Icone nome="enviar" /></button>
      </form>
      {ditado.erro && <p className="erro-campo guia-erro"><Icone nome="atencao" /><span>{ditado.erro}</span></p>}
      {microfone && <AvisoMicrofone aberto={aviso} aoFechar={() => setAviso(false)}
        aoConfirmar={(naoMostrar) => { if (naoMostrar) lembrarAvisoMicrofone(); setAviso(false); comecarAFalar(); }} />}
    </section>
  );
}
