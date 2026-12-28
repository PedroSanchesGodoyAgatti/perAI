// Preferências de leitura de cada aparelho (tema, tamanho do texto e contraste). Só conveniência: se o navegador
// bloquear o armazenamento, a página funciona igual com os valores padrão.
const CHAVE = "perai:prefs";
const PADRAO = { tema: "sistema", escala: 1, contraste: "normal" };

export function lerPrefs() {
  try { return { ...PADRAO, ...JSON.parse(localStorage.getItem(CHAVE) || "{}") }; } catch { return { ...PADRAO }; }
}

export function aplicarPrefs(p) {
  const raiz = document.documentElement;
  if (p.tema === "sistema") raiz.removeAttribute("data-tema"); else raiz.setAttribute("data-tema", p.tema);
  raiz.setAttribute("data-contraste", p.contraste);
  raiz.style.setProperty("--escala", String(p.escala));
  raiz.toggleAttribute("data-letra-grande", p.escala >= 1.25);      // no celular, o topo fica só com ícones
  try { localStorage.setItem(CHAVE, JSON.stringify(p)); } catch { /* sem armazenamento */ }
  ATUAL = p;
  window.dispatchEvent(new CustomEvent("perai:prefs", { detail: p }));
}

let ATUAL = null;
export const ESCALAS = [1, 1.125, 1.25, 1.5];

// Muda as preferências de fora do painel Ajustes (o guia faz isso). O painel acompanha pelo evento "perai:prefs".
export function mudarPrefs(fn) {
  const antes = ATUAL || lerPrefs();
  aplicarPrefs({ ...antes, ...fn(antes) });
  return antes;
}
