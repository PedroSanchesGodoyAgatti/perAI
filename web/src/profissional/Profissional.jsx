import { useCallback, useEffect, useState } from "react";
import { api, conectar, quando } from "../api.js";
import { Aviso, Marca, Preferencias, SeloDocs, SeloEstado, TituloFocado, Toast } from "../componentes/Comuns.jsx";
import Icone from "../componentes/Icone.jsx";
import Mascote from "../componentes/Mascote.jsx";
import { navegar } from "../nav.js";
import Atendimento from "./Atendimento.jsx";

export default function Profissional({ caminho }) {
  const [sit, setSit] = useState(null);
  const carregar = useCallback(() => api("/api/auth/situacao").then(setSit).catch(() => setSit({ tem_conta: true })), []);
  useEffect(() => { carregar(); }, [carregar]);
  if (!sit) return <p role="status" style={{ padding: "2rem" }}>Carregando…</p>;
  if (!sit.profissional) return <Entrar temConta={sit.tem_conta} podeCadastrar={sit.pode_cadastrar} aoEntrar={carregar} />;
  return <Painel eu={sit.profissional} caminho={caminho} aoSair={carregar} />;
}

const ROTULOS = { nome: "Nome completo", crp: "CRP", email: "E-mail", senha: "Senha" };

const TITULOS = new Set(["dr.", "dra.", "dr", "dra", "prof.", "profa.", "prof", "profa", "psic.", "psic"]);
function problemaNoNome(nome) {
  const partes = nome.trim().split(/\s+/).filter(Boolean);
  if (/\d/.test(nome)) return "O nome não pode ter números.";
  if (!partes.every((p) => /^\p{L}+(?:['’-]\p{L}+)*\.?$/u.test(p))) return "Use só letras no nome (acentos, hífen e apóstrofo podem).";
  if (partes.filter((p) => !TITULOS.has(p.toLowerCase()) && p.replace(/\.$/, "").length >= 2).length < 2) return "Escreva nome e sobrenome, por exemplo Ana Souza.";
  return "";
}

// Nome com maiúsculas no lugar certo (igual a auth.formatar_nome no servidor). Aplicado ao sair do campo.
const PARTICULAS = new Set(["da", "de", "do", "das", "dos", "e", "di", "du", "van", "von", "del", "della"]);
function formatarNome(nome) {
  const partes = nome.trim().split(/\s+/).filter(Boolean);
  return partes.map((p, i) => (i > 0 && i < partes.length - 1 && PARTICULAS.has(p.toLowerCase())) ? p.toLowerCase()
    : p.toLowerCase().replace(/(^|['’-])(\p{L})/gu, (_, a, b) => a + b.toUpperCase())).join(" ");
}
const formatarCrp = (v) => { const m = v.trim().match(/^(?:crp)?\s*(\d{2})\s*\/?\s*(\d{3,6})$/i); return m ? `${m[1]}/${m[2]}` : v; };

// Mesmas regras do servidor (api/main.py, PrimeiraConta). A tela avisa antes; o servidor confere de novo.
function validar(f, cadastro) {
  const e = {};
  if (cadastro) {
    const msgNome = problemaNoNome(f.nome);
    if (msgNome) e.nome = msgNome;
    if (!/^(?:crp)?\s*\d{2}\s*\/?\s*\d{3,6}$/i.test(f.crp.trim())) e.crp = "Use o formato região/número, por exemplo 06/123456.";
  }
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(f.email.trim())) e.email = "Escreva o e-mail completo, por exemplo nome@clinica.com.br.";
  if (cadastro) {
    if (f.senha.length < 10) e.senha = `A senha tem ${f.senha.length} caractere${f.senha.length === 1 ? "" : "s"}; precisa de pelo menos 10.`;
    else if (!(/\p{L}/u.test(f.senha) && /\d/.test(f.senha))) e.senha = "Use letras e números juntos (por exemplo, uma frase com um número).";
  } else if (!f.senha) e.senha = "Digite a senha.";
  return e;
}

function Campo({ id, rotulo, dica, erro, children }) {
  const desc = [dica && `${id}-dica`, erro && `${id}-erro`].filter(Boolean).join(" ") || undefined;
  return (
    <div className={`campo${erro ? " com-erro" : ""}`}>
      <label htmlFor={id}>{rotulo} {dica && <span className="dica" id={`${id}-dica`}>{dica}</span>}</label>
      {children({ "aria-invalid": erro ? "true" : undefined, "aria-describedby": desc })}
      {erro && <p className="erro-campo" id={`${id}-erro`}><Icone nome="atencao" /><span>{erro}</span></p>}
    </div>
  );
}

function Entrar({ temConta, podeCadastrar, aoEntrar }) {
  const [modo, setModo] = useState(temConta ? "entrar" : "cadastro");
  const cadastro = modo === "cadastro";
  const [f, setF] = useState({ nome: "", email: "", crp: "", senha: "" });
  const [erro, setErro] = useState("");
  const [erros, setErros] = useState({});
  const [verSenha, setVerSenha] = useState(false);
  const [enviando, setEnviando] = useState(false);
  // E-mail: vira minúsculas enquanto se digita (o que aparece na tela é exatamente o que fica guardado).
  const muda = (k) => (e) => {
    const v = k === "email" ? e.target.value.toLowerCase().replace(/\s/g, "") : e.target.value;
    setF({ ...f, [k]: v }); if (erros[k]) setErros({ ...erros, [k]: undefined });
  };
  const trocar = (m) => { setModo(m); setErro(""); setErros({}); };
  const focar = (campos) => { const k = ["nome", "crp", "email", "senha"].find((c) => campos[c]); if (k) setTimeout(() => document.getElementById(k)?.focus(), 0); };
  const enviar = async (e) => {
    e.preventDefault(); setErro("");
    const local = validar(f, cadastro);
    setErros(local);
    if (Object.keys(local).length) { focar(local); return; }
    setEnviando(true);
    try {
      const corpo = cadastro ? { ...f, nome: formatarNome(f.nome), crp: formatarCrp(f.crp) } : { email: f.email, senha: f.senha };
      await api(cadastro ? "/api/auth/cadastro" : "/api/auth/entrar", { metodo: "POST", corpo });
      if (!location.pathname.startsWith("/painel")) navegar("/painel");
      aoEntrar();
    } catch (er) {
      if (er.campos) { setErros(er.campos); focar(er.campos); } else setErro(er.message);
    }
    setEnviando(false);
  };
  const lista = Object.entries(erros).filter(([, v]) => v);
  return (
    <main className="entrar">
      <form className="cartao" onSubmit={enviar} noValidate key={modo}>
        <Marca />
        <TituloFocado>{cadastro ? (temConta ? "Criar conta" : "Criar a conta da profissional") : "Entrar"}</TituloFocado>
        <p className="contador">{cadastro ? (temConta ? "Cada profissional vê só os próprios atendimentos. A senha é guardada só como hash."
          : "Primeiro uso desta instalação. A senha é guardada só como hash.") : "Área da profissional responsável."}</p>
        {erro && <div style={{ marginBottom: "1rem" }}><Aviso tipo="atencao" papel="alert"><p>{erro}</p></Aviso></div>}
        {lista.length > 0 && (
          <div style={{ marginBottom: "1rem" }}>
            <Aviso tipo="atencao" papel="alert" titulo={lista.length === 1 ? "Falta corrigir 1 campo:" : `Falta corrigir ${lista.length} campos:`}>
              <ul className="lista-erros">
                {lista.map(([k, v]) => (
                  <li key={k}><a href={`#${k}`} onClick={(ev) => { ev.preventDefault(); document.getElementById(k)?.focus(); }}>
                    <b>{ROTULOS[k] || k}</b></a>: {v}</li>
                ))}
              </ul>
            </Aviso>
          </div>
        )}
        {cadastro && (
          <>
            <Campo id="nome" rotulo="Nome completo" dica="Nome e sobrenome, como vai aparecer na assinatura." erro={erros.nome}>
              {(a) => <input id="nome" type="text" autoComplete="name" autoCapitalize="words" value={f.nome} onChange={muda("nome")}
                onBlur={() => setF((x) => ({ ...x, nome: formatarNome(x.nome) }))} required {...a} />}
            </Campo>
            <Campo id="crp" rotulo="CRP" dica="Região/número, por exemplo 06/123456. Aparece na assinatura da conclusão." erro={erros.crp}>
              {(a) => <input id="crp" type="text" inputMode="numeric" autoComplete="off" placeholder="06/123456" value={f.crp} onChange={muda("crp")}
                onBlur={() => setF((x) => ({ ...x, crp: formatarCrp(x.crp) }))} required {...a} />}
            </Campo>
          </>
        )}
        <Campo id="email" rotulo="E-mail" dica={cadastro ? "Só letras minúsculas, sem espaços." : undefined} erro={erros.email}>
          {(a) => <input id="email" type="email" autoComplete="username" autoCapitalize="none" spellCheck={false} value={f.email} onChange={muda("email")} required {...a} />}
        </Campo>
        <Campo id="senha" rotulo="Senha" dica={cadastro ? "Pelo menos 10 caracteres, com letras e números." : undefined} erro={erros.senha}>
          {(a) => (
            <div className="senha-linha">
              <input id="senha" type={verSenha ? "text" : "password"} autoComplete={cadastro ? "new-password" : "current-password"}
                autoCapitalize="none" spellCheck={false} value={f.senha} onChange={muda("senha")} required {...a} />
              <button type="button" className="botao secundario ver-senha" aria-pressed={verSenha} aria-controls="senha"
                onClick={() => setVerSenha(!verSenha)}>{verSenha ? "Ocultar" : "Mostrar"}</button>
            </div>
          )}
        </Campo>
        <button className="botao" type="submit" disabled={enviando} style={{ width: "100%" }}>{enviando ? "Aguarde…" : cadastro ? "Criar conta e entrar" : "Entrar"}</button>
        {temConta && (
          <div className="entrar-troca">
            {cadastro ? (
              <p>Já tem conta? <button type="button" className="botao-link" onClick={() => trocar("entrar")}>Entrar</button></p>
            ) : podeCadastrar ? (
              <p>Ainda não tem conta? <button type="button" className="botao-link" onClick={() => trocar("cadastro")}>Criar conta</button></p>
            ) : (
              <p className="contador">Para criar uma conta, use o computador onde o PerAI está instalado.</p>
            )}
          </div>
        )}
      </form>
    </main>
  );
}

function Painel({ eu, caminho, aoSair }) {
  const [lista, setLista] = useState(null);
  const [toast, setToast] = useState("");
  const [menu, setMenu] = useState(false);
  const [recolhida, setRecolhida] = useState(() => { try { return localStorage.getItem("perai:lateral") === "recolhida"; } catch { return false; } });
  const [prefsAbertas, setPrefsAbertas] = useState(false);
  const alternarLateral = () => setRecolhida((r) => {
    try { localStorage.setItem("perai:lateral", r ? "aberta" : "recolhida"); } catch { /* sem armazenamento: só nesta sessão */ }
    if (!r) setPrefsAbertas(false);
    return !r;
  });
  const [ultimoEvento, setUltimoEvento] = useState(null);
  const arquivadas = caminho.startsWith("/painel/arquivados");
  const carregar = useCallback(() => api(`/api/atendimentos?arquivadas=${arquivadas}`).then(setLista).catch(() => setLista([])), [arquivadas]);
  useEffect(() => { carregar(); }, [carregar]);
  useEffect(() => conectar("/ws/profissional", (ev) => {
    setUltimoEvento(ev);
    carregar();
    if (ev.tipo === "ranking" && ev.estado === "aguardando_escolha") setToast(`${ev.codigo}: sugestões de questionário prontas`);
    if (ev.tipo === "concluida") setToast(`${ev.codigo} concluiu o questionário`);
    if (ev.tipo === "documentos" && ev.docs === "pronto") setToast(`${ev.codigo}: documentos prontos`);
  }, carregar), [carregar]);
  useEffect(() => setMenu(false), [caminho]);

  const sair = async () => { await api("/api/auth/sair", { metodo: "POST" }); navegar("/"); aoSair(); };
  const pendentes = (lista || []).filter((a) => a.estado === "aguardando_escolha").length;
  const alertas = (lista || []).filter((a) => a.alerta_risco && !a.visto);
  const m = caminho.match(/^\/painel\/a\/(\d+)/);
  const link = (href, icone, texto, extra) => (
    <li><a href={href} aria-current={caminho === href || (href === "/painel" && (caminho === "/" || caminho === "/painel")) ? "page" : undefined}
      data-dica={recolhida ? texto : undefined} onClick={(e) => { e.preventDefault(); navegar(href); }}>
      <Icone nome={icone} /><span className="rotulo-menu">{texto}</span>{extra}</a></li>
  );

  return (
    <div className="painel" data-lateral={recolhida ? "recolhida" : "aberta"}>
      <a className="pular" href="#principal">Pular para o conteúdo</a>
      <div className="topo-movel">
        <Marca />
        <button className="botao discreto icone-botao" aria-label="Abrir menu" aria-expanded={menu} aria-controls="lateral" onClick={() => setMenu(true)}><Icone nome="menu" /></button>
      </div>
      <nav id="lateral" className="lateral" aria-label="Menu principal" data-aberta={menu ? "sim" : "nao"}>
        <div className="lateral-topo">
          <Marca />
          {menu && <button className="botao discreto icone-botao" aria-label="Fechar menu" onClick={() => setMenu(false)}><Icone nome="fechar" /></button>}
          <button className="botao discreto icone-botao alternar-lateral" onClick={alternarLateral} aria-expanded={!recolhida} aria-controls="lateral"
            aria-label={recolhida ? "Expandir menu" : "Recolher menu"} data-dica={recolhida ? "Expandir menu" : "Recolher menu"}>
            <Icone nome={recolhida ? "expandir" : "recolher"} /></button>
        </div>
        <ul className="menu">
          {link("/painel", "lista", "Atendimentos", pendentes ? <span className="contagem" aria-label={`${pendentes} aguardando escolha`}>{pendentes}</span> : null)}
          {link("/painel/novo", "mais", "Novo atendimento")}
          {link("/painel/arquivados", "arquivo", "Arquivados")}
        </ul>
        <div className="menu-prefs">
          <button className="botao discreto" aria-expanded={prefsAbertas} aria-controls="prefs-painel" data-dica={recolhida ? "Ajustes" : undefined}
            onClick={() => { if (recolhida) { alternarLateral(); setPrefsAbertas(true); } else setPrefsAbertas(!prefsAbertas); }}>
            <Icone nome="ajustes" /><span className="rotulo-menu">Ajustes</span></button>
          {prefsAbertas && !recolhida && <div id="prefs-painel" style={{ padding: "0.75rem 0.25rem" }}><Preferencias /></div>}
        </div>
        <div className="lateral-rodape">
          <div className="quem"><b style={{ color: "var(--tinta)" }}>{eu.nome}</b><br />{eu.crp ? `CRP ${eu.crp}` : eu.email}</div>
          <button className="botao secundario" onClick={sair} data-dica={recolhida ? "Sair" : undefined}><Icone nome="sair" /><span className="rotulo-menu">Sair</span></button>
        </div>
      </nav>
      <main id="principal" className="principal">
        {alertas.length > 0 && !m && (
          <div className="alerta-risco">
            <Aviso tipo="risco" papel="alert" titulo="Alerta de risco">
              <p>{alertas.map((a) => a.codigo).join(", ")}: o sistema identificou sinais de risco e mostrou ao paciente o CVV (188) e o SAMU (192).</p>
              <p><a href={`/painel/a/${alertas[0].id}`} onClick={(e) => { e.preventDefault(); navegar(`/painel/a/${alertas[0].id}`); }}>Abrir o atendimento</a></p>
            </Aviso>
          </div>
        )}
        {m ? <Atendimento id={Number(m[1])} evento={ultimoEvento} aoMudar={carregar} />
          : caminho.startsWith("/painel/novo") ? <NovoAtendimento />
            : <Lista lista={lista} arquivadas={arquivadas} />}
      </main>
      <Toast texto={toast} aoFechar={() => setToast("")} />
    </div>
  );
}

function Lista({ lista, arquivadas }) {
  return (
    <>
      <div className="cabecalho">
        <div><TituloFocado>{arquivadas ? "Arquivados" : "Atendimentos"}</TituloFocado>
          <p>{arquivadas ? "Atendimentos tirados da lista principal. Os dados continuam guardados." : "Aqui serão listados seus atendimentos."}</p></div>
        {!arquivadas && <a className="botao" href="/painel/novo" onClick={(e) => { e.preventDefault(); navegar("/painel/novo"); }}><Icone nome="mais" />Novo atendimento</a>}
      </div>
      {!lista && <p role="status">Carregando…</p>}
      {lista && !lista.length && (
        <div className="vazio"><Mascote /><p>{arquivadas ? "Nada arquivado." : "Nenhum atendimento ainda. Crie um e envie o link ao paciente."}</p></div>
      )}
      {lista && lista.length > 0 && (
        <ul className="lista-atend">
          {lista.map((a) => (
            <li key={a.id}>
              <a className={`linha-atend${a.alerta_risco ? " alerta" : ""}`} href={`/painel/a/${a.id}`} onClick={(e) => { e.preventDefault(); navegar(`/painel/a/${a.id}`); }}>
                <span><span className="codigo">{a.codigo}</span><br /><span className="quando">Criado em {quando(a.criada_em)}{a.instrumento_nome ? ` · ${a.instrumento_nome}` : ""}
                  {a.progresso ? ` · respondendo ${a.progresso.respondidos} de ${a.progresso.total}` : ""}</span></span>
                <SeloEstado estado={a.estado} />
                <span>{a.estado === "concluida" ? <SeloDocs docs={a.docs} /> : null}</span>
              </a>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function NovoAtendimento() {
  const [codigo, setCodigo] = useState("");
  const [criado, setCriado] = useState(null);
  const [erro, setErro] = useState("");
  const [copiado, setCopiado] = useState(false);
  const criar = async (e) => {
    e.preventDefault(); setErro("");
    try { setCriado(await api("/api/atendimentos", { metodo: "POST", corpo: { codigo: codigo.trim() } })); }
    catch (er) { setErro(er.message); }
  };
  const copiar = async () => {
    try { await navigator.clipboard.writeText(criado.link); setCopiado(true); }
    catch { document.getElementById("link-gerado")?.select(); }
  };
  return (
    <>
      <div className="cabecalho"><div><TituloFocado>Novo atendimento</TituloFocado>
        <p>O paciente recebe um link de uso único. Ele vale por 24 horas e só no primeiro aparelho que o abrir.</p></div></div>
      {!criado ? (
        <form className="cartao" onSubmit={criar} style={{ maxWidth: "34rem" }}>
          {erro && <div style={{ marginBottom: "1rem" }}><Aviso tipo="atencao" papel="alert"><p>{erro}</p></Aviso></div>}
          <div className="campo">
            <label htmlFor="codigo">Código do paciente <span className="dica" id="codigo-dica">Use um código, nunca o nome. Ex.: P-014.</span></label>
            <input id="codigo" type="text" value={codigo} onChange={(e) => setCodigo(e.target.value)} aria-describedby="codigo-dica" maxLength={40} required />
          </div>
          <button className="botao" type="submit" disabled={!codigo.trim()}><Icone nome="link" />Gerar link</button>
        </form>
      ) : (
        <div className="cartao" style={{ maxWidth: "44rem" }}>
          <Aviso tipo="ok" titulo={`Link criado para ${criado.codigo}`}>
            <p>Envie este link ao paciente ou abra no aparelho da clínica. Ele não aparece de novo: se perder, gere outro no atendimento.</p>
          </Aviso>
          <div className="campo" style={{ marginTop: "1rem" }}>
            <label htmlFor="link-gerado">Link do paciente</label>
            <div className="link-caixa">
              <input id="link-gerado" type="text" readOnly value={criado.link} onFocus={(e) => e.target.select()} />
              <button className="botao" onClick={copiar}><Icone nome="copiar" />{copiado ? "Copiado" : "Copiar"}</button>
            </div>
            <span className="dica" role="status">{copiado ? "Link copiado." : `Vale até ${quando(criado.expira_em)}.`}</span>
          </div>
          <div className="acoes">
            <a className="botao secundario" href={`/painel/a/${criado.id}`} onClick={(e) => { e.preventDefault(); navegar(`/painel/a/${criado.id}`); }}>Acompanhar este atendimento</a>
          </div>
        </div>
      )}
    </>
  );
}
