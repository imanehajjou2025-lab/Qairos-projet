/** Illustrations et blocs décoratifs du tableau de bord : dessins originaux (SVG) et symbole QAIROS. */
import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import icon from '../../assets/logo/icon.png';

/** Constellation discrète : points et liaisons, identique à chaque affichage. */
export function Constellation({ className = '' }: { className?: string }) {
  const pts: [number, number][] = [
    [20, 40],
    [90, 12],
    [150, 70],
    [225, 30],
    [290, 95],
    [360, 45],
    [60, 130],
    [130, 165],
    [210, 120],
    [275, 180],
    [350, 135],
    [390, 200],
  ];
  const links: [number, number][] = [
    [0, 1],
    [1, 2],
    [2, 3],
    [3, 4],
    [4, 5],
    [0, 6],
    [6, 7],
    [7, 2],
    [7, 8],
    [8, 3],
    [8, 9],
    [9, 4],
    [9, 10],
    [10, 5],
    [10, 11],
  ];
  return (
    <svg
      className={`pointer-events-none absolute ${className}`}
      viewBox="0 0 400 220"
      preserveAspectRatio="xMidYMid slice"
      aria-hidden
    >
      {links.map(([a, b]) => (
        <line
          key={`${a}-${b}`}
          x1={pts[a]?.[0]}
          y1={pts[a]?.[1]}
          x2={pts[b]?.[0]}
          y2={pts[b]?.[1]}
          stroke="currentColor"
          strokeOpacity="0.35"
          strokeWidth="1"
        />
      ))}
      {pts.map(([x, y], i) => (
        <circle
          key={`${x}-${y}`}
          cx={x}
          cy={y}
          r={i % 3 === 0 ? 4 : 2.5}
          fill="currentColor"
          className={i % 2 ? 'animate-pulse-dot' : ''}
        />
      ))}
    </svg>
  );
}

/** Le symbole QAIROS au centre d’orbites animées. */
function Orbit() {
  return (
    <div className="relative hidden size-56 shrink-0 items-center justify-center md:flex" aria-hidden>
      <svg className="absolute inset-0 size-full text-[#8ff0e6]" viewBox="0 0 200 200">
        <circle cx="100" cy="100" r="96" fill="none" stroke="currentColor" strokeOpacity="0.25" />
        <circle
          cx="100"
          cy="100"
          r="78"
          fill="none"
          stroke="currentColor"
          strokeOpacity="0.45"
          strokeDasharray="3 7"
        />
        <g className="orbit-slow">
          <circle cx="100" cy="4" r="5" fill="currentColor" />
          <circle cx="178" cy="100" r="3" fill="#93C5FD" />
        </g>
        <g className="orbit-fast">
          <circle cx="100" cy="178" r="4" fill="#fff" />
        </g>
      </svg>
      <div className="flex size-36 items-center justify-center rounded-full bg-canvas shadow-[0_0_50px_-6px_rgb(94_234_212/0.9)]">
        <img src={icon} alt="" className="size-28" />
      </div>
    </div>
  );
}

export function Hero({ name, actions }: { name: string; actions: ReactNode }) {
  const today = new Date().toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' });
  return (
    <header className="relative mb-6 overflow-hidden rounded-[2rem] bg-[linear-gradient(115deg,#0E2547_0%,#173B70_45%,#127A78_100%)] p-6 text-white shadow-[0_24px_50px_-28px_rgb(23_59_112/0.9)] sm:p-8 dark:bg-[linear-gradient(115deg,#081426_0%,#10294F_50%,#0C5A5C_100%)]">
      <Constellation className="inset-0 size-full text-[#8ff0e6] opacity-40" />
      <div
        className="fx-float pointer-events-none absolute -top-24 right-40 size-72 rounded-full bg-[#2cbdb2]/35 blur-3xl"
        aria-hidden
      />
      <div className="relative flex items-center justify-between gap-6">
        <div className="min-w-0">
          <p className="text-xs font-semibold tracking-[0.2em] text-[#8ff0e6] uppercase">{today}</p>
          <h1 className="mt-2 text-3xl font-bold tracking-tight sm:text-4xl">Bonjour {name}</h1>
          <p className="mt-2 max-w-xl text-sm text-white/85 sm:text-base">
            Votre posture cyber et quantique en un coup d’œil : voyez, décidez, agissez.
          </p>
          <div className="header-actions mt-5 flex flex-wrap items-center gap-2.5">{actions}</div>
        </div>
        <Orbit />
      </div>
    </header>
  );
}

export function SectionTitle({ children, hint }: { children: ReactNode; hint: string }) {
  return (
    <div className="flex items-center gap-3 pt-2">
      <span className="bg-signature h-8 w-1.5 rounded-full" aria-hidden />
      <div>
        <h2 className="text-lg font-bold text-fg">{children}</h2>
        <p className="text-xs text-fg-muted">{hint}</p>
      </div>
      <span className="ml-2 h-px flex-1 bg-[linear-gradient(90deg,var(--qairos-line-strong),transparent)]" />
    </div>
  );
}

const SOLID = {
  blue: 'bg-[linear-gradient(135deg,#1D4E96,#2F77C2)]',
  teal: 'bg-[linear-gradient(135deg,#0F6F73,#1FA59A)]',
  navy: 'bg-[linear-gradient(135deg,#14254F,#37507F)]',
  red: 'bg-[linear-gradient(135deg,#9F2F3C,#D9584F)]',
  green: 'bg-[linear-gradient(135deg,#1F6B4A,#2E9E6B)]',
};

/** Grande tuile pleine : un chiffre clé, avec son icône en filigrane. */
export function SolidTile({
  label,
  value,
  hint,
  icon: tileIcon,
  color,
  to,
}: {
  label: string;
  value: number | string;
  hint: string;
  icon: ReactNode;
  color: keyof typeof SOLID;
  to: string;
}) {
  return (
    <Link
      to={to}
      className={`group relative min-w-56 flex-1 overflow-hidden rounded-3xl p-5 text-white shadow-lg transition duration-300 hover:-translate-y-1.5 hover:shadow-2xl ${SOLID[color]}`}
    >
      <span
        className="pointer-events-none absolute -right-5 -bottom-6 opacity-20 transition duration-500 group-hover:scale-110 group-hover:-rotate-6 [&_svg]:size-32"
        aria-hidden
      >
        {tileIcon}
      </span>
      <span
        className="pointer-events-none absolute -top-10 -left-8 size-28 rounded-full bg-white/15 blur-2xl"
        aria-hidden
      />
      <p className="relative text-[11px] font-semibold tracking-[0.12em] text-white/80 uppercase">{label}</p>
      <p className="fx-pop relative mt-1 origin-left text-5xl font-bold tracking-tight">{value}</p>
      <p className="relative mt-1 text-xs text-white/85">{hint}</p>
    </Link>
  );
}
