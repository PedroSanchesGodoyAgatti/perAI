// Mascote provisório do assistente (sem animal e sem pessoa): um balão de conversa com rosto de tela.
// Estados: neutro, ouvindo (ondas), pensando (pontos), aguardando (relógio). É decorativo: o estado também vai em texto.
export default function Mascote({ estado = "neutro", className = "mascote" }) {
  return (
    <svg className={className} viewBox="0 0 120 120" aria-hidden="true" focusable="false">
      <defs>
        <linearGradient id="corpo" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="var(--primaria)" stopOpacity="0.95" />
          <stop offset="1" stopColor="var(--primaria-forte)" />
        </linearGradient>
      </defs>
      <ellipse cx="60" cy="112" rx="30" ry="4" fill="var(--linha)" />
      <path d="M22 20h76a14 14 0 0 1 14 14v40a14 14 0 0 1-14 14H52l-20 16 4-16H22A14 14 0 0 1 8 74V34a14 14 0 0 1 14-14z" fill="url(#corpo)" />
      <rect x="22" y="32" width="76" height="42" rx="12" fill="var(--superficie)" />
      {estado === "pensando" ? (
        <g fill="var(--primaria)">
          <circle cx="44" cy="53" r="5"><animate attributeName="opacity" values="1;.3;1" dur="1.2s" repeatCount="indefinite" /></circle>
          <circle cx="60" cy="53" r="5"><animate attributeName="opacity" values="1;.3;1" dur="1.2s" begin=".2s" repeatCount="indefinite" /></circle>
          <circle cx="76" cy="53" r="5"><animate attributeName="opacity" values="1;.3;1" dur="1.2s" begin=".4s" repeatCount="indefinite" /></circle>
        </g>
      ) : (
        <g stroke="var(--primaria)" strokeWidth="4" strokeLinecap="round" fill="none">
          <path d="M42 50q5-6 10 0M68 50q5-6 10 0" />
          <path d={estado === "aguardando" ? "M50 64h20" : "M48 61q12 9 24 0"} />
        </g>
      )}
      {estado === "ouvindo" && (
        <g stroke="var(--atencao)" strokeWidth="4" strokeLinecap="round" fill="none">
          <path d="M104 44q6 10 0 20M110 38q10 16 0 32" />
        </g>
      )}
      {estado === "aguardando" && (
        <g transform="translate(92 8)">
          <circle cx="12" cy="12" r="12" fill="var(--atencao-fundo)" stroke="var(--atencao)" strokeWidth="3" />
          <path d="M12 6v6l4 3" stroke="var(--atencao)" strokeWidth="3" strokeLinecap="round" fill="none" />
        </g>
      )}
    </svg>
  );
}
