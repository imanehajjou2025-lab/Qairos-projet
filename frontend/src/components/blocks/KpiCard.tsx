import type { ReactNode } from 'react';

/** Carte KPI (style ARGYX adapté à la palette QAIROS) : icône lumineuse, halo teinté. */
const TONES: Record<string, string> = {
  'text-success': 'var(--qairos-success)',
  'text-sev-high': 'var(--qairos-sev-high)',
  'text-sev-critical': 'var(--qairos-sev-critical)',
  'text-sev-info': 'var(--qairos-accent)',
  'text-warning': 'var(--qairos-warning)',
};

const mix = (color: string, pct: number) => `color-mix(in srgb, ${color} ${pct}%, transparent)`;

export function KpiCard({
  label,
  value,
  hint,
  icon,
  tone = 'text-fg',
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  icon?: ReactNode;
  tone?: string;
}) {
  const toned = TONES[tone];
  const accent = toned ?? 'var(--qairos-accent)';
  return (
    <div
      className="group relative overflow-hidden rounded-2xl border p-4 transition duration-300 hover:-translate-y-1"
      style={{
        borderColor: mix(accent, 40),
        background: `linear-gradient(135deg, ${mix(accent, 10)} 0%, var(--qairos-surface) 55%, ${mix('var(--qairos-primary)', 8)} 100%), var(--qairos-surface)`,
        boxShadow: `0 14px 30px -22px ${accent}`,
      }}
    >
      <div
        className="pointer-events-none absolute inset-x-6 top-0 h-px"
        style={{ background: `linear-gradient(90deg, transparent, ${accent}, transparent)` }}
        aria-hidden
      />
      <div
        className="pointer-events-none absolute -top-12 -left-8 size-28 rounded-full opacity-70 blur-2xl transition duration-300 group-hover:scale-125 group-hover:opacity-100"
        style={{ background: mix(accent, 22) }}
        aria-hidden
      />
      <div className="relative flex items-center gap-4">
        {icon && (
          <div
            className="flex size-13 shrink-0 items-center justify-center rounded-2xl border transition duration-300 group-hover:scale-110 group-hover:-rotate-6"
            style={{
              color: accent,
              borderColor: mix(accent, 55),
              background: mix(accent, 12),
              boxShadow: `inset 0 0 16px ${mix(accent, 25)}, 0 0 16px -6px ${accent}`,
            }}
          >
            {icon}
          </div>
        )}
        <div className="min-w-0">
          <p className="text-[11px] leading-tight font-semibold tracking-[0.08em] text-fg-subtle uppercase">
            {label}
          </p>
          <p
            className={`fx-pop mt-0.5 origin-left text-3xl leading-tight font-bold tracking-tight ${toned ? '' : 'text-fg'}`}
            style={toned ? { color: accent, textShadow: `0 0 18px ${mix(accent, 45)}` } : undefined}
          >
            {value}
          </p>
          {hint && <p className="mt-0.5 text-xs leading-snug text-fg-muted">{hint}</p>}
        </div>
      </div>
    </div>
  );
}
