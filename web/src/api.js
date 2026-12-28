// Comunicação com a API (cookies httpOnly) e com o tempo real (WebSocket com reconexão).
export class ErroApi extends Error {
  constructor(status, mensagem, campos = null) { super(mensagem); this.status = status; this.campos = campos; }
}

export async function api(caminho, { metodo = "GET", corpo } = {}) {
  const r = await fetch(caminho, {
    method: metodo, credentials: "include",
    headers: corpo ? { "Content-Type": "application/json" } : undefined,
    body: corpo ? JSON.stringify(corpo) : undefined,
  });
  const tipo = r.headers.get("content-type") || "";
  const dados = tipo.includes("json") ? await r.json() : await r.text();
  if (!r.ok) {
    let msg = typeof dados === "object" && dados ? dados.detail : dados;
    const campos = typeof dados === "object" && dados && dados.campos ? dados.campos : null;
    if (Array.isArray(msg)) msg = campos ? Object.values(campos).join(" ") : "Confira os dados e tente de novo.";
    throw new ErroApi(r.status, msg || "Algo deu errado. Tente de novo.", campos);
  }
  return dados;
}

// Conecta ao canal e reconecta sozinho (1 s, 2 s, 4 s... até 15 s). aoReconectar: para buscar o estado de novo.
export function conectar(caminho, aoEvento, aoReconectar) {
  let ws, tentativas = 0, fechado = false, pulso;
  const abrir = () => {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}${caminho}`);
    ws.onopen = () => {
      if (tentativas > 0 && aoReconectar) aoReconectar();
      tentativas = 0;
      pulso = setInterval(() => ws.readyState === 1 && ws.send("ping"), 25000);
    };
    ws.onmessage = (e) => {
      try { const ev = JSON.parse(e.data); if (ev.tipo !== "pong") aoEvento(ev); } catch { /* ignora */ }
    };
    ws.onclose = () => {
      clearInterval(pulso);
      if (fechado) return;
      tentativas += 1;
      setTimeout(abrir, Math.min(15000, 1000 * 2 ** (tentativas - 1)));
    };
  };
  abrir();
  return () => { fechado = true; clearInterval(pulso); ws && ws.close(); };
}

export function quando(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return d.toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
}
