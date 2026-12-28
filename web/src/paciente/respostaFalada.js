// Modo voz: entende a resposta FALADA a um item do questionário, só com regras fixas (sem IA).
//
// Princípios (aplicação padronizada de instrumento validado):
// - nunca adivinha: se a fala for ambígua ("quase sempre", "às vezes ou frequentemente"), pergunta de novo;
// - só aceita as opções do item que está na tela (BAT, CBI e OLBI têm opções diferentes);
// - comandos ("repetir", "voltar", "parar") valem a qualquer momento.

export function normalizar(t) {
  return ` ${(t || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9 ]+/g, " ").replace(/\s+/g, " ").trim()} `;
}

// Outras formas de dizer cada opção. A chave é o rótulo normalizado; o próprio rótulo sempre vale.
const SINONIMOS = {
  "nunca": ["nunca", "jamais"],
  "nunca ou quase nunca": ["nunca", "quase nunca", "jamais"],
  "raramente": ["raramente", "raras vezes", "rara vez"],
  "as vezes": ["as vezes", "de vez em quando", "algumas vezes", "vez ou outra"],
  "frequentemente": ["frequentemente", "com frequencia", "muitas vezes", "frequente", "volta e meia"],
  "sempre": ["sempre", "o tempo todo", "toda vez", "todas as vezes"],
  "em grau muito baixo": ["muito baixo", "grau muito baixo"],
  "em grau baixo": ["baixo", "grau baixo"],
  "em certo grau": ["certo grau", "mais ou menos", "medio"],
  "em grau alto": ["alto", "grau alto"],
  "em grau muito alto": ["muito alto", "grau muito alto"],
  "concordo totalmente": ["concordo totalmente", "concordo plenamente", "concordo muito"],
  "concordo": ["concordo"],
  "discordo": ["discordo"],
  "discordo totalmente": ["discordo totalmente", "discordo plenamente", "discordo muito"],
};
const NUMEROS = [["um", "uma", "1", "primeira", "primeiro"], ["dois", "duas", "2", "segunda", "segundo"],
  ["tres", "3", "terceira", "terceiro"], ["quatro", "4", "quarta", "quarto"], ["cinco", "5", "quinta", "quinto"]];

// Palavras que mudam o sentido: com elas, uma opção "achada" deixa de ser certeza.
const RESSALVAS = [" quase ", " nao sei ", " depende ", " talvez ", " mais ou menos "];

const COMANDOS = [
  ["repetir", /\b(repet\w*|de novo|outra vez|nao entendi|como (e|era)|o que)\b/],
  ["voltar", /\b(voltar|volte|volta (uma|pra|para|a pergunta)|anterior)\b/],   // "volta e meia" é resposta, não comando
  ["parar", /\b(parar|pare|para de|chega|pausar|pausa|sair)\b/],
  ["enviar", /\b(envia\w*|mandar|manda|finalizar|terminar)\b/],
];
const SIM = /\b(sim|isso|certo|correto|confirmo|exato|pode|isso mesmo|ta certo|esta certo|claro)\b/;
const NAO = /\b(nao|errado|errei|negativo)\b/;

export function comando(fala) {
  const t = normalizar(fala);
  for (const [nome, re] of COMANDOS) if (re.test(t)) return nome;
  return null;
}

export function simOuNao(fala) {
  const t = normalizar(fala);
  const s = SIM.test(t), n = NAO.test(t);
  if (s && !n) return "sim";
  if (n && !s) return "nao";
  return null;
}

// opcoes: [{valor, rotulo}, ...] do item atual. Devolve {tipo: "opcao", opcao} | {tipo: "ambigua", candidatas} | {tipo: "nada"}.
export function entenderResposta(fala, opcoes) {
  const t = normalizar(fala);
  if (!t.trim()) return { tipo: "nada" };
  // cada opção: o trecho MAIS LONGO dela que aparece na fala ("muito alto" vence "alto"; "concordo totalmente" vence "concordo")
  const achadas = [];
  opcoes.forEach((o, i) => {
    const rot = normalizar(o.rotulo).trim();
    const formas = [rot, ...(SINONIMOS[rot] || []), ...(opcoes.length <= 5 ? NUMEROS[i].map((n) => (n.length > 1 ? n : n)) : [])];
    let maior = null;
    for (const f of formas) {
      const k = t.indexOf(` ${f} `);
      if (k >= 0 && (!maior || f.length > maior.forma.length)) maior = { forma: f, ini: k + 1, fim: k + 1 + f.length };
    }
    if (maior) achadas.push({ opcao: o, ...maior });
  });
  // descarta achados contidos em outro maior ("alto" dentro de "muito alto", "concordo" dentro de "concordo totalmente")
  const validas = achadas.filter((a) => !achadas.some((b) => b !== a && b.ini <= a.ini && b.fim >= a.fim && b.forma.length > a.forma.length));
  const distintas = [...new Map(validas.map((a) => [a.opcao.valor + "|" + a.opcao.rotulo, a])).values()];
  if (distintas.length === 0) return { tipo: "nada" };
  if (distintas.length > 1) return { tipo: "ambigua", candidatas: distintas.map((a) => a.opcao) };
  const unica = distintas[0];
  // "quase sempre", "acho que às vezes, não sei": tem ressalva fora da própria opção → confirmar não basta, perguntar de novo
  const resto = (t.slice(0, unica.ini) + " " + t.slice(unica.fim)).replace(/\s+/g, " ");
  if (RESSALVAS.some((r) => ` ${resto} `.includes(r))) return { tipo: "ambigua", candidatas: [unica.opcao] };
  return { tipo: "opcao", opcao: unica.opcao };
}

// Texto falado das opções: "Nunca, raramente, às vezes, frequentemente ou sempre."
export function listaFalada(opcoes) {
  const r = opcoes.map((o) => o.rotulo.toLowerCase());
  return r.length > 1 ? `${r.slice(0, -1).join(", ")} ou ${r[r.length - 1]}` : r[0] || "";
}
