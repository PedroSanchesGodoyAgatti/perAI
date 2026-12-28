import { useEffect, useRef, useState } from "react";
import Icone from "../componentes/Icone.jsx";

const CHAVE = "perai:aviso-microfone";
export const pularAvisoMicrofone = () => { try { return sessionStorage.getItem(CHAVE) === "ok"; } catch { return false; } };
export const lembrarAvisoMicrofone = () => { try { sessionStorage.setItem(CHAVE, "ok"); } catch { /* sem armazenamento */ } };

// Aviso antes de usar o microfone. <dialog> nativo com showModal(): o foco fica preso na janela, Esc fecha,
// e o leitor de tela anuncia o título. O microfone só liga no botão "Entendi" (gesto da pessoa, exigido pelo navegador).
export default function AvisoMicrofone({ aberto, aoConfirmar, aoFechar }) {
  const ref = useRef(null);
  const [naoMostrar, setNaoMostrar] = useState(false);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (aberto && !d.open) { d.showModal(); d.querySelector(".janela-botoes .botao")?.focus(); }
    if (!aberto && d.open) d.close();
  }, [aberto]);
  return (
    <dialog ref={ref} className="janela" aria-labelledby="mic-t" aria-describedby="mic-d" onCancel={(e) => { e.preventDefault(); aoFechar(); }}>
      <div className="janela-topo"><Icone nome="microfone" /><h2 id="mic-t">Antes de falar</h2></div>
      <ul id="mic-d" className="janela-lista">
        <li>Procure um lugar <b>tranquilo e silencioso</b>.</li>
        <li>Se tiver, use <b>fone de ouvido com microfone</b>: ele capta melhor a sua voz e deixa o barulho de fora.</li>
        <li>Sem fone, fale <b>perto do aparelho</b>, com calma.</li>
        <li>Com barulho por perto, algumas palavras podem sair trocadas. <b>Confira o texto</b> antes de enviar.</li>
      </ul>
      <label className="janela-marcar"><input type="checkbox" checked={naoMostrar} onChange={(e) => setNaoMostrar(e.target.checked)} />Não mostrar de novo</label>
      <div className="janela-botoes">
        <button type="button" className="botao" onClick={() => aoConfirmar(naoMostrar)}><Icone nome="microfone" />Entendi, começar a falar</button>
        <button type="button" className="botao secundario" onClick={aoFechar}>Voltar</button>
      </div>
    </dialog>
  );
}

