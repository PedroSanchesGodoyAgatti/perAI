import { useCallback, useEffect, useRef, useState } from "react";
import Icone from "../componentes/Icone.jsx";
import { comando, entenderResposta, listaFalada, simOuNao } from "./respostaFalada.js";
import useDitado from "./useDitado.js";

// Modo voz do questionário: lê cada item em voz alta (voz do próprio aparelho, sem IA e sem enviar nada para fora) e,
// se o microfone local (Vosk) estiver instalado, ouve a resposta falada e CONFIRMA com a pessoa antes de registrar.
// Leitura literal: o texto do item e das opções nunca é reformulado (aplicação padronizada do instrumento).

function vozPt() {
  const vozes = window.speechSynthesis?.getVoices() || [];
  const lang = (v) => v.lang.replace("_", "-").toLowerCase();
  return vozes.find((v) => lang(v) === "pt-br") || vozes.find((v) => lang(v).startsWith("pt")) || null;
}

// Há leitura em voz alta em português neste aparelho? (as vozes chegam depois de a página abrir)
export function useLeituraDisponivel() {
  const [ok, setOk] = useState(() => !!vozPt());
  useEffect(() => {
    const s = window.speechSynthesis;
    if (!s) return;
    const ver = () => setOk(!!vozPt());
    ver();
    s.addEventListener?.("voiceschanged", ver);
    return () => s.removeEventListener?.("voiceschanged", ver);
  }, []);
  return ok;
}

// Fala com proteção contra o defeito do Chrome/Safari em que um cancel() seguido logo de um speak() é ignorado
// (as perguntas iam se acumulando na fila e o áudio ficava várias perguntas atrás da tela).
// Cada fala recebe um número de vez ("geração"): só a mais recente pode tocar e avisar que terminou.
let geracao = 0;

export function calar() {
  geracao++;
  window.speechSynthesis?.cancel();
}

export function falar(texto, aoFim) {
  const s = window.speechSynthesis;
  const g = ++geracao;
  if (!s) { aoFim?.(); return; }
  s.cancel();
  let comecou = false, feito = false, tentativas = 0;
  const fim = () => { if (!feito && g === geracao) { feito = true; aoFim?.(); } };
  const tentar = (n) => {
    if (g !== geracao) return;                                  // já pediram outra fala
    if ((s.speaking || s.pending) && n < 20) { s.cancel(); setTimeout(() => tentar(n + 1), 60); return; }   // ainda não parou
    const u = new SpeechSynthesisUtterance(texto);
    u.lang = "pt-BR"; u.rate = 0.95;
    const v = vozPt(); if (v) u.voice = v;
    u.onstart = () => { comecou = true; if (g !== geracao) s.cancel(); };        // fala velha que escapou: corta
    u.onend = fim;
    u.onerror = () => {                                         // cancelada antes de começar: tenta de novo (uma vez)
      if (!comecou && g === geracao && tentativas++ < 1) setTimeout(() => tentar(0), 80); else fim();
    };
    s.speak(u);
  };
  setTimeout(() => tentar(0), 60);                              // dá tempo do cancel() valer antes de falar
}

// etapa: { tipo: "item", item, numero, total, primeiro, instrucao } | { tipo: "atende", texto, opcoes } | { tipo: "revisao", total }
export default function ModoVoz({ token, microfone, etapa, aoResponder, aoVoltar, aoEnviar, aoDesligar }) {
  const [estado, setEstado] = useState("lendo");          // lendo | ouvindo | confirmando | confirmando_envio | pronto
  const [ouvido, setOuvido] = useState("");
  const pendente = useRef(null);
  const naoEntendi = useRef(0);                         // falhas seguidas: na segunda, sugere lugar silencioso ou toque
  const handler = useRef(() => {});
  const ditado = useDitado(token, useCallback((frase) => handler.current(frase), []));
  const estadoRef = useRef(estado); estadoRef.current = estado;

  const opcoes = etapa.tipo === "item" ? etapa.item.opcoes : etapa.tipo === "atende" ? etapa.opcoes : [];
  const lista = listaFalada(opcoes);

  // fala e, quando termina, volta a ouvir (o microfone fica desligado enquanto o aparelho fala, para não ouvir a si mesmo)
  const dizer = useCallback((texto, depois = "ouvindo") => {
    ditado.parar();
    setEstado("lendo"); estadoRef.current = "lendo";
    falar(texto, () => {
      setEstado(depois); estadoRef.current = depois;
      if (microfone && depois !== "pronto") setTimeout(() => ditado.iniciar(), 250);
    });
  }, [ditado, microfone]);

  const textoEtapa = useCallback(() => {
    const como = microfone ? "Diga a sua resposta. Para ouvir de novo, diga repetir." : "Toque na resposta na tela. Para ouvir de novo, toque em Repetir.";
    const silencio = microfone ? "Para eu entender bem, fique num lugar tranquilo e silencioso e, se tiver, use fone de ouvido com microfone. " : "";
    if (etapa.tipo === "revisao")
      return `Você respondeu às ${etapa.total} perguntas. ${microfone ? "Para enviar, diga enviar. Para revisar, diga voltar." : "Para enviar, toque em Enviar respostas."}`;
    if (etapa.tipo === "atende") return `${etapa.texto} As opções são: ${lista}. ${como}`;
    const inicio = etapa.primeiro ? `${etapa.instrucao} ${silencio}${como} ` : "";
    return `${inicio}Pergunta ${etapa.numero} de ${etapa.total}. ${etapa.item.texto} As opções são: ${lista}.`;
  }, [etapa, lista, microfone]);

  const chave = etapa.tipo === "item" ? etapa.item.id : etapa.tipo;
  useEffect(() => {                                     // cada pergunta nova: cala na hora e lê depois de uma pausa curta
    pendente.current = null; setOuvido(""); setEstado("lendo"); estadoRef.current = "lendo";
    calar(); ditado.parar();
    const t = setTimeout(() => dizer(textoEtapa(), microfone ? "ouvindo" : "pronto"), 450);
    return () => clearTimeout(t);
  }, [chave]);                                          // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => { calar(); ditado.parar(); }, []);   // eslint-disable-line

  const repetir = () => dizer(textoEtapa(), microfone ? "ouvindo" : "pronto");

  const confirmar = (o) => {
    pendente.current = o;
    dizer(`Você respondeu: ${o.rotulo}. Está certo? Diga sim ou não.`, "confirmando");
  };

  handler.current = (frase) => {
    if (!frase || !frase.trim()) return;
    if (estadoRef.current === "lendo") return;           // falas durante a leitura são ignoradas
    setOuvido(frase);
    const cmd = comando(frase);
    if (cmd === "repetir") return repetir();
    if (cmd === "voltar") {
      if (aoVoltar() === false) return dizer("Esta já é a primeira pergunta. Para ouvir de novo, diga repetir.");
      return;
    }
    if (cmd === "parar") { ditado.parar(); falar("Leitura em voz alta desligada. Você pode responder na tela."); return aoDesligar(); }

    if (etapa.tipo === "revisao") {
      if (estadoRef.current === "confirmando_envio") {
        const sn = simOuNao(frase);
        if (sn === "sim") { ditado.parar(); falar("Enviando suas respostas."); return aoEnviar(); }
        if (sn === "nao") return dizer("Tudo bem, não enviei. Para revisar, diga voltar. Para enviar, diga enviar.");
        return dizer("Diga sim para enviar, ou não para esperar.", "confirmando_envio");
      }
      if (cmd === "enviar") return dizer("Posso enviar suas respostas ao seu profissional? Diga sim ou não.", "confirmando_envio");
      return dizer("Para enviar, diga enviar. Para revisar, diga voltar.");
    }

    if (cmd === "enviar") {
      const faltam = etapa.tipo === "item" ? etapa.total - etapa.numero + 1 : null;
      return dizer(`Ainda ${faltam === 1 ? "falta esta pergunta" : `faltam ${faltam ?? "algumas"} perguntas`} antes de enviar. ` +
        (etapa.tipo === "item" ? `Pergunta ${etapa.numero}: ${etapa.item.texto} As opções são: ${lista}.` : ""));
    }

    // pergunta "você atende pessoas?": a resposta é sim ou não
    const entender = (f) => {
      if (etapa.tipo === "atende") {
        const sn = simOuNao(f);
        return sn ? { tipo: "opcao", opcao: opcoes[sn === "sim" ? 0 : 1] } : { tipo: "nada" };
      }
      return entenderResposta(f, opcoes);
    };

    if (estadoRef.current === "confirmando" && pendente.current) {
      const r = etapa.tipo === "item" ? entender(frase) : { tipo: "nada" };
      if (r.tipo === "opcao" && r.opcao !== pendente.current) return confirmar(r.opcao);   // "não, às vezes"
      const sn = simOuNao(frase);
      if (sn === "sim") { const o = pendente.current; pendente.current = null; ditado.parar(); setEstado("lendo"); return aoResponder(o.valor); }
      if (sn === "nao") { pendente.current = null; return dizer(`Tudo bem. As opções são: ${lista}. Qual é a sua resposta?`); }
      return dizer(`Diga sim para confirmar ${pendente.current.rotulo}, ou não para escolher de novo.`, "confirmando");
    }

    const r = entender(frase);
    if (r.tipo === "opcao") { naoEntendi.current = 0; return confirmar(r.opcao); }
    if (r.tipo === "ambigua" && r.candidatas.length > 1)
      return dizer(`Ouvi mais de uma resposta: ${listaFalada(r.candidatas)}. Qual delas?`);
    if (r.tipo === "ambigua") return dizer(`Não tenho certeza se entendi. As opções são: ${lista}. Qual delas?`);
    naoEntendi.current += 1;
    if (naoEntendi.current >= 2) {
      naoEntendi.current = 0;
      return dizer(`Ainda não entendi. Se houver barulho por perto, tente um lugar mais silencioso, use fone de ouvido com microfone se tiver, ou fale perto do aparelho. Você também pode tocar na resposta na tela. As opções são: ${lista}.`);
    }
    return dizer(`Não entendi. As opções são: ${lista}. Você também pode dizer repetir.`);
  };

  // Para testes automáticos (e para quem usa outro ditado): uma frase "ouvida" pode chegar por evento.
  useEffect(() => {
    const ouvir = (e) => handler.current(String(e.detail || ""));
    window.addEventListener("perai:ouvido", ouvir);
    return () => window.removeEventListener("perai:ouvido", ouvir);
  }, []);

  const situacao = {
    lendo: "Lendo em voz alta…",
    ouvindo: "Ouvindo. Pode responder.",
    confirmando: pendente.current ? `Você respondeu: ${pendente.current.rotulo}. Está certo? Diga sim ou não.` : "",
    confirmando_envio: "Posso enviar suas respostas? Diga sim ou não.",
    pronto: "Toque na sua resposta abaixo.",
  }[estado];

  return (
    <div className="modo-voz" role="region" aria-label="Leitura em voz alta">
      <p className="modo-voz-situacao">
        <Icone nome={estado === "ouvindo" || estado.startsWith("confirmando") ? "microfone" : "som"} />
        <span>{situacao}</span>
        {estado === "ouvindo" && <span className="ondas" aria-hidden="true"><i /><i /><i /></span>}
      </p>
      {ouvido && <p className="modo-voz-ouvido">Ouvi: “{ouvido}”</p>}
      {ditado.erro && <p className="erro-campo"><Icone nome="atencao" /><span>{ditado.erro} Você pode responder tocando na tela.</span></p>}
      <div className="modo-voz-botoes">
        <button type="button" className="botao" onClick={repetir}><Icone nome="repetir" />Repetir</button>
        <button type="button" className="botao discreto" onClick={() => { calar(); ditado.parar(); aoDesligar(); }}>Parar a leitura</button>
      </div>
    </div>
  );
}
