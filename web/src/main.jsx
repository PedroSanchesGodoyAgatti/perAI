import "@fontsource/atkinson-hyperlegible/400.css";
import "@fontsource/atkinson-hyperlegible/700.css";
import "@fontsource/lexend/400.css";
import "@fontsource/lexend/500.css";
import "@fontsource/lexend/600.css";
import "./estilos.css";
import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { aplicarPrefs, lerPrefs } from "./prefs.js";
import Paciente from "./paciente/Paciente.jsx";
import Profissional from "./profissional/Profissional.jsx";

aplicarPrefs(lerPrefs());

function App() {
  const [caminho, setCaminho] = useState(location.pathname);
  useEffect(() => {
    const mudou = () => setCaminho(location.pathname);
    addEventListener("popstate", mudou);
    return () => removeEventListener("popstate", mudou);
  }, []);
  const m = caminho.match(/^\/p\/([\w-]+)/);
  if (m) return <Paciente token={m[1]} />;
  return <Profissional caminho={caminho} />;
}

createRoot(document.getElementById("raiz")).render(<App />);
