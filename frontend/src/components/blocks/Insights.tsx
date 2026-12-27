import type { ReactNode } from 'react';

export interface Insight {
  label: string;
  value: ReactNode;
  hint: string;
  icon: ReactNode;
  /** Part représentée, entre 0 et 1 : dessine une jauge. */
  ratio?: number;
  tone?: 'accent' | 'good' | 'warn' | 'bad';
}

// Mêmes fonds que les tuiles du tableau de bord ; les tuiles neutres alternent trois bleus.
const NEUTRAL = [
  'bg-[linear-gradient(135deg,#1D4E96,#2F77C2)]',
  'bg-[linear-gradient(135deg,#0F6F73,#1FA59A)]',
  'bg-[linear-gradient(135deg,#14254F,#37507F)]',
];
const TONED = {
  good: 'bg-[linear-gradient(135deg,#1F6B4A,#2E9E6B)]',
  warn: 'bg-[linear-gradient(135deg,#9A5412,#D08326)]',
  bad: 'bg-[linear-gradient(135deg,#9F2F3C,#D9584F)]',
};

/** Indicateurs propres à un module. */
export function Insights({ items }: { items: Insight[] }) {
  return (
    <ul className="grid grid-cols-[repeat(auto-fit,minmax(13rem,1fr))] gap-4">
      {items.map((i, index) => (
        <li
          key={i.label}
          className={`group relative overflow-hidden rounded-3xl p-4 text-white shadow-lg transition duration-300 hover:-translate-y-1 hover:shadow-2xl ${
            !i.tone || i.tone === 'accent' ? NEUTRAL[index % NEUTRAL.length] : TONED[i.tone]
          }`}
        >
          <span
            className="pointer-events-none absolute -right-4 -bottom-5 opacity-20 transition duration-500 group-hover:scale-110 group-hover:-rotate-6 [&_svg]:size-24"
            aria-hidden
          >
            {i.icon}
          </span>
          <span
            className="pointer-events-none absolute -top-10 -left-8 size-28 rounded-full bg-white/15 blur-2xl"
            aria-hidden
          />
          <p className="relative truncate text-[11px] font-semibold tracking-[0.1em] text-white/85 uppercase">
            {i.label}
          </p>
          <p className="fx-pop relative mt-1 origin-left truncate text-3xl font-bold tracking-tight">
            {i.value}
          </p>
          {i.ratio !== undefined && (
            <div className="relative mt-2 h-1.5 rounded-full bg-white/25" aria-hidden>
              <div
                className="h-1.5 rounded-full bg-white"
                style={{ width: `${Math.min(i.ratio, 1) * 100}%` }}
              />
            </div>
          )}
          <p className="relative mt-1.5 truncate text-xs text-white/85">{i.hint}</p>
        </li>
      ))}
    </ul>
  );
}
