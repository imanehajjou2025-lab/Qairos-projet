import type { ReactNode } from 'react';

/** Carte KPI (style ARGYX adapté à la palette QAIROS) : icône dans un bloc teinté, valeur, libellé, indication. */
const TONES: Record<string, string> = {
  'text-success': 'var(--qairos-success)',
  'text-sev-high': 'var(--qairos-sev-high)',
  'text-sev-critical': 'var(--qairos-sev-critical)',
  'text-sev-info': 'var(--qairos-accent)',
  'text-warning': 'var(--qairos-warning)',
};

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
  const accent = TONES[tone] ?? 'var(--qairos-primary)';
  return (
    <div className="relative overflow-hidden rounded-2xl border border-line bg-surface p-4 shadow-[var(--shadow-card)]">
      <div className="absolute inset-y-0 left-0 w-1" style={{ background: accent }} aria-hidden />
      <div className="relative flex items-center gap-4">
        {icon && (
          <div
            className="flex size-12 shrink-0 items-center justify-center rounded-xl"
            style={{ color: accent, background: `color-mix(in srgb, ${accent} 12%, transparent)` }}
          >
            {icon}
          </div>
        )}
        <div className="min-w-0">
          <p className="text-[11px] leading-tight font-semibold tracking-[0.08em] text-fg-subtle uppercase">
            {label}
          </p>
          <p
            className={`mt-0.5 text-3xl leading-tight font-bold tracking-tight ${TONES[tone] ? '' : 'text-fg'}`}
            style={TONES[tone] ? { color: accent } : undefined}
          >
            {value}
          </p>
          {hint && <p className="mt-0.5 text-xs leading-snug text-fg-muted">{hint}</p>}
        </div>
      </div>
    </div>
  );
}
