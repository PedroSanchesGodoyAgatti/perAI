import { useEffect, useRef, useState } from "react";
import Icone from "./Icone.jsx";
import { aplicarPrefs, lerPrefs } from "../prefs.js";

export function Aviso({ tipo = "info", titulo, children, papel, cabecalho }) {
  const icone = { info: "info", atencao: "atencao", ok: "ok", risco: "risco" }[tipo];
  const Titulo = cabecalho ? `h${cabecalho}` : "p";
  return (
    <div className={`aviso ${tipo}`} role={papel}>
      <Icone nome={icone} />
      <div>{titulo && (cabecalho ? <Titulo className="aviso-titulo">{titulo}</Titulo> : <p><b>{titulo}</b></p>)}{children}</div>
    </div>
  );
}

// Situação de uma aplicação, sempre com ícone e texto (nunca só cor).
const ESTADOS = {
  link: ["neutro", "relogio", "Link enviado"],
  consentimento: ["info", "info", "Lendo o termo"],
  relato: ["info", "conversa", "Escrevendo o relato"],
  perguntas: ["info", "conversa", "Respondendo pergunta"],
  aguardando_escolha: ["atencao", "atencao", "Escolha o questionário"],
  questionario: ["info", "documento", "Respondendo questionário"],
  concluida: ["ok", "ok", "Concluída"],
  risco: ["risco", "risco", "Alerta de risco"],
};
export function SeloEstado({ estado }) {
  const [tipo, icone, texto] = ESTADOS[estado] || ["neutro", "info", estado];
  return <span className={`selo ${tipo}`}><Icone nome={icone} />{texto}</span>;
}
const DOCS = {
  processando: ["neutro", "relogio", "Documentos em preparo"], resumo: ["info", "documento", "Resumo pronto"],
  pronto: ["ok", "documento", "Documentos prontos"], parcial: ["atencao", "atencao", "Análise com falha"],
  erro: ["atencao", "atencao", "Falha nos documentos"],
};
export function SeloDocs({ docs }) {
  if (!DOCS[docs]) return null;
  const [tipo, icone, texto] = DOCS[docs];
  return <span className={`selo ${tipo}`}><Icone nome={icone} />{texto}</span>;
}

export function Preferencias() {
  const [p, setP] = useState(lerPrefs);
  useEffect(() => { aplicarPrefs(p); }, [p]);
  useEffect(() => {                                   // o guia também pode mudar (ex.: "as letras estão pequenas")
    const ouvir = (e) => setP((atual) => (JSON.stringify(atual) === JSON.stringify(e.detail) ? atual : e.detail));
    window.addEventListener("perai:prefs", ouvir);
    return () => window.removeEventListener("perai:prefs", ouvir);
  }, []);
  const opc = (campo, valor, rotulo) => (
    <button type="button" aria-pressed={p[campo] === valor} onClick={() => setP({ ...p, [campo]: valor })}>{rotulo}</button>
  );
  return (
    <div className="preferencias">
      <fieldset><legend>Tema</legend>
        <div className="segmentado">{opc("tema", "sistema", "Auto")}{opc("tema", "claro", "Claro")}{opc("tema", "escuro", "Escuro")}</div>
      </fieldset>
      <fieldset><legend>Tamanho do texto</legend>
        <div className="segmentado">{opc("escala", 1, "A")}{opc("escala", 1.125, "A+")}{opc("escala", 1.25, "A++")}{opc("escala", 1.5, "A+++")}</div>
      </fieldset>
      <fieldset><legend>Contraste</legend>
        <div className="segmentado">{opc("contraste", "normal", "Normal")}{opc("contraste", "alto", "Alto")}</div>
      </fieldset>
    </div>
  );
}

// Menu de preferências num botão (tela do paciente)
export function BotaoPreferencias() {
  const [aberto, setAberto] = useState(false);
  const ref = useRef(null);
  useEffect(() => {
    if (!aberto) return;
    const fora = (e) => ref.current && !ref.current.contains(e.target) && setAberto(false);
    const esc = (e) => e.key === "Escape" && setAberto(false);
    document.addEventListener("mousedown", fora); document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", fora); document.removeEventListener("keydown", esc); };
  }, [aberto]);
  return (
    <div ref={ref} className="prefs-envoltorio">
      <button className="botao discreto" aria-expanded={aberto} aria-controls="prefs-paciente" aria-label="Ajustes de leitura e cores" onClick={() => setAberto(!aberto)}>
        <Icone nome="ajustes" /><span className="rotulo-leitura">Ajustes</span>
      </button>
      {aberto && (
        <div id="prefs-paciente" className="cartao prefs-pop" role="group" aria-label="Ajustes de leitura e cores">
          <Preferencias />
        </div>
      )}
    </div>
  );
}

export function Marca({ subtitulo }) {
  return (
    <div className="marca">
      <svg viewBox="0 0 64 64" aria-hidden="true"><rect x="6" y="10" width="52" height="40" rx="14" fill="var(--primaria)" />
        <path d="M20 50l-4 10 14-10z" fill="var(--primaria)" /><circle cx="24" cy="30" r="4" fill="var(--superficie)" />
        <circle cx="40" cy="30" r="4" fill="var(--superficie)" /></svg>
      <span>PerAI{subtitulo && <span className="so-leitor"> — {subtitulo}</span>}</span>
    </div>
  );
}

// Título que recebe o foco quando a tela muda (o leitor de tela anuncia a nova etapa)
export function TituloFocado({ children, nivel = 1 }) {
  const ref = useRef(null);
  useEffect(() => { ref.current && ref.current.focus(); }, [children]);
  const Tag = `h${nivel}`;
  return <Tag ref={ref} tabIndex={-1} style={{ outline: "none" }}>{children}</Tag>;
}

export function Toast({ texto, aoFechar }) {
  useEffect(() => { if (!texto) return; const t = setTimeout(aoFechar, 4000); return () => clearTimeout(t); }, [texto, aoFechar]);
  if (!texto) return null;
  return <div className="toast" role="status"><Icone nome="ok" />{texto}</div>;
}
