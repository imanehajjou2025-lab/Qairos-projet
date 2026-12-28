import { Check } from 'lucide-react';
import type { ReactNode } from 'react';

/* Blocs communs des fiches de détail : même lecture dans tous les modules. */

export function DetailHero({
  icon,
  badges,
  actions,
}: {
  icon: ReactNode;
  badges?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-center gap-3">
      <span className="flex size-14 items-center justify-center rounded-2xl bg-[linear-gradient(135deg,#173B70,#159A91)] text-white shadow-lg [&>svg]:size-7">
        {icon}
      </span>
      <div className="flex flex-wrap items-center gap-2">{badges}</div>
      <div className="ml-auto flex flex-wrap gap-2">{actions}</div>
    </div>
  );
}

/** Indicateur à quatre crans ; `ratio` entre 0 et 1. */
export function Gauge({ label, text, ratio }: { label: string; text: ReactNode; ratio: number }) {
  const filled = Math.ceil(Math.min(Math.max(ratio, 0), 1) * 4);
  return (
    <div className="rounded-2xl border border-line bg-surface p-3 shadow-[var(--shadow-card)]">
      <p className="text-[10px] font-bold tracking-wider text-fg-subtle uppercase">{label}</p>
      <p className="mt-0.5 text-xl font-bold text-fg">{text}</p>
      <div className="mt-2 flex gap-1" aria-hidden>
        {[0, 1, 2, 3].map((i) => (
          <span
            key={i}
            className={`h-1.5 flex-1 rounded-full ${i < filled ? 'bg-[linear-gradient(90deg,#173B70,#159A91)] dark:bg-accent' : 'bg-surface-3'}`}
          />
        ))}
      </div>
    </div>
  );
}

export const Gauges = ({ children }: { children: ReactNode }) => (
  <div className="grid grid-cols-3 gap-2">{children}</div>
);

/** Bandeau mis en avant : un chiffre dans un anneau, un titre et son explication. */
export function Spotlight({
  ratio,
  value,
  kicker,
  title,
  color = 'var(--qairos-accent)',
  children,
}: {
  ratio: number;
  value: ReactNode;
  kicker: string;
  title: ReactNode;
  color?: string;
  children?: ReactNode;
}) {
  return (
    <div
      className="flex items-center gap-4 rounded-2xl border p-4"
      style={{
        borderColor: `color-mix(in srgb, ${color} 45%, transparent)`,
        background: `color-mix(in srgb, ${color} 9%, var(--qairos-surface))`,
      }}
    >
      <div
        className="flex size-20 shrink-0 items-center justify-center rounded-full"
        style={{ background: `conic-gradient(${color} ${ratio * 100}%, var(--qairos-line) 0)` }}
      >
        <span className="flex size-15 items-center justify-center rounded-full bg-surface text-lg font-bold text-fg">
          {value}
        </span>
      </div>
      <div className="min-w-0">
        <p className="text-[10px] font-bold tracking-wider text-fg-subtle uppercase">{kicker}</p>
        <p className="text-lg font-bold text-fg">{title}</p>
        <div className="text-xs text-fg-muted">{children}</div>
      </div>
    </div>
  );
}

export const InfoGrid = ({ items }: { items: (readonly [string, ReactNode])[] }) => (
  <dl className="grid gap-2 sm:grid-cols-2">
    {items.map(([label, value]) => (
      <div key={label} className="min-w-0 rounded-xl bg-surface-2 px-3 py-2">
        <dt className="text-[10px] font-bold tracking-wider text-fg-subtle uppercase">{label}</dt>
        <dd className="truncate font-semibold text-fg">{value || '—'}</dd>
      </div>
    ))}
  </dl>
);

export const Section = ({
  title,
  icon,
  action,
  children,
}: {
  title: string;
  icon?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
}) => (
  <section>
    <div className="mb-2 flex items-center justify-between gap-2">
      <h3 className="flex items-center gap-2 text-sm font-bold text-fg">
        {icon && <span className="text-accent [&>svg]:size-4">{icon}</span>}
        {title}
      </h3>
      {action}
    </div>
    {children}
  </section>
);

export const Empty = ({ icon, children }: { icon: ReactNode; children: ReactNode }) => (
  <div className="flex flex-col items-center gap-2 rounded-2xl border border-dashed border-line-strong px-4 py-6 text-center text-fg-muted">
    <span className="text-accent [&>svg]:size-6">{icon}</span>
    {children}
  </div>
);

export const Items = ({ children }: { children: ReactNode }) => <ul className="space-y-1.5">{children}</ul>;

export const Item = ({ children }: { children: ReactNode }) => (
  <li className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-surface px-3 py-2 transition hover:border-accent/60">
    {children}
  </li>
);

/** Frise verticale : [titre, précision]. */
export const Timeline = ({
  events,
  empty,
}: {
  events: (readonly [ReactNode, ReactNode])[];
  empty: string;
}) => (
  <ol className="space-y-4 border-l-2 border-line pl-4">
    {events.map(([title, hint], i) => (
      <li key={i} className="relative">
        <span className="absolute top-1 -left-[22px] size-2.5 rounded-full bg-accent" aria-hidden />
        <p className="font-semibold text-fg">{title}</p>
        <p className="text-xs text-fg-muted">{hint}</p>
      </li>
    ))}
    {events.length === 0 && <li className="text-fg-muted">{empty}</li>}
  </ol>
);

/** Parcours en étapes ; `current` est l'index de l'étape en cours (= longueur si tout est fait). */
export const Steps = ({ labels, current }: { labels: string[]; current: number }) => (
  <ol className="flex">
    {labels.map((label, i) => (
      <li key={label} className="relative flex flex-1 flex-col items-center gap-1 text-center">
        {i > 0 && (
          <span
            className={`absolute top-[13px] right-[calc(50%+1.25rem)] h-0.5 w-[calc(100%-2.5rem)] rounded-full ${i <= current ? 'bg-accent' : 'bg-line-strong'}`}
            aria-hidden
          />
        )}
        <span
          className={`relative flex size-7 items-center justify-center rounded-full text-xs font-bold ${
            i < current
              ? 'bg-accent text-white'
              : i === current
                ? 'border-2 border-accent bg-surface text-fg'
                : 'border border-line-strong bg-surface text-fg-subtle'
          }`}
        >
          {i < current ? <Check className="size-4" strokeWidth={3} aria-hidden /> : i + 1}
        </span>
        <span className={`text-[11px] ${i === current ? 'font-bold text-fg' : 'text-fg-muted'}`}>
          {label}
        </span>
      </li>
    ))}
  </ol>
);
