import { useCallback, useEffect, useRef, useState } from "react";

// Ditado por voz: o áudio vai para o próprio servidor da clínica (Vosk, local), em PCM 16 bits a 16 kHz.
// Enquanto a pessoa fala, aparece o texto parcial; cada frase fechada entra na caixa de texto, que continua editável.
export default function useDitado(token, aoFrase) {
  const [gravando, setGravando] = useState(false);
  const [parcial, setParcial] = useState("");
  const [erro, setErro] = useState("");
  const rec = useRef(null);

  const parar = useCallback(() => {
    const r = rec.current;
    if (!r) return;
    rec.current = null;
    try { r.ws.readyState === 1 && r.ws.send("fim"); } catch { /* */ }
    setTimeout(() => { try { r.ws.close(); } catch { /* */ } }, 800);
    r.proc.disconnect(); r.fonte.disconnect(); r.ctx.close();
    r.stream.getTracks().forEach((t) => t.stop());
    setGravando(false); setParcial("");
  }, []);

  const iniciar = useCallback(async () => {
    setErro("");
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); }
    catch { setErro("Não foi possível usar o microfone. Confira a permissão do navegador ou escreva o texto."); return; }
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws/voz/${token}`);
    ws.binaryType = "arraybuffer";
    ws.onmessage = (e) => {
      const d = JSON.parse(e.data);
      if (d.parcial !== undefined) setParcial(d.parcial);
      if (d.final) { aoFrase(d.final); setParcial(""); }
    };
    ws.onclose = (e) => { if (e.code === 4404) setErro("O ditado por voz não está disponível nesta instalação."); };
    const ctx = new AudioContext();
    const fonte = ctx.createMediaStreamSource(stream);
    const proc = ctx.createScriptProcessor(4096, 1, 1);
    const razao = ctx.sampleRate / 16000;
    proc.onaudioprocess = (ev) => {
      if (ws.readyState !== 1) return;
      const ent = ev.inputBuffer.getChannelData(0);
      const n = Math.floor(ent.length / razao);
      const saida = new Int16Array(n);
      for (let k = 0; k < n; k++) {
        const s = Math.max(-1, Math.min(1, ent[Math.floor(k * razao)]));
        saida[k] = s < 0 ? s * 0x8000 : s * 0x7fff;
      }
      ws.send(saida.buffer);
    };
    fonte.connect(proc); proc.connect(ctx.destination);
    rec.current = { ws, ctx, fonte, proc, stream };
    setGravando(true);
  }, [token, aoFrase]);

  useEffect(() => parar, [parar]);
  return { gravando, parcial, erro, iniciar, parar };
}
