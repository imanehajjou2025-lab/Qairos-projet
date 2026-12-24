import type { ReactNode } from 'react';

export type Tone =
  | 'primary'
  | 'accent'
  | 'success'
  | 'warning'
  | 'danger'
  | 'neutral'
  | 'critical'
  | 'high'
  | 'medium'
  | 'low'
  | 'info';

// Badges « doux » : fond teinté + bordure + texte de la même couleur (identiques à ARGYX).
const TONES: Record<Tone, string> = {
  primary: 'text-primary-strong bg-primary/12 border-primary/45',
  accent: 'text-accent bg-accent/10 border-accent/45',
  success: 'text-success bg-success/10 border-success/45',
  warning: 'text-warning bg-warning/10 border-warning/45',
  danger: 'text-danger bg-danger/10 border-danger/50',
  neutral: 'text-fg-muted bg-surface-2 border-line-strong',
  critical: 'text-sev-critical bg-sev-critical/10 border-sev-critical/50',
  high: 'text-sev-high bg-sev-high/10 border-sev-high/45',
  medium: 'text-sev-medium bg-sev-medium/10 border-sev-medium/45',
  low: 'text-sev-low bg-sev-low/10 border-sev-low/45',
  info: 'text-sev-info bg-sev-info/10 border-sev-info/45',
};

export function Badge({
  tone = 'neutral',
  children,
  dot = false,
  title,
}: {
  tone?: Tone;
  children: ReactNode;
  dot?: boolean;
  title?: string;
}) {
  return (
    <span
      title={title}
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold whitespace-nowrap ${TONES[tone]} ${tone === 'critical' && dot ? 'fx-badge-alert shadow-[0_0_12px_-4px_var(--color-sev-critical)]' : ''}`}
    >
      {dot && <span className="size-1.5 rounded-full bg-current" aria-hidden />}
      {children}
    </span>
  );
}

/**
 * Niveau de risque / priorité. Le Core renvoie des libellés français (faible, moyen, élevé, critique) pour les
 * risques et un entier 1 à 4 pour les vulnérabilités : `bandKey` normalise tout en critical|high|medium|low.
 */
export type BandKey = 'critical' | 'high' | 'medium' | 'low';
export function bandKey(raw: string | number | null | undefined): BandKey | null {
  const v = String(raw ?? '')
    .trim()
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '');
  if (['critique', 'critical', '4'].includes(v)) return 'critical';
  if (['eleve', 'high', '3'].includes(v)) return 'high';
  if (['moyen', 'medium', '2'].includes(v)) return 'medium';
  if (['faible', 'low', '1'].includes(v)) return 'low';
  return null;
}
export const BAND_LABEL: Record<BandKey, string> = {
  critical: 'Critique',
  high: 'Élevé',
  medium: 'Moyen',
  low: 'Faible',
};
export function BandBadge({ band }: { band: string | number | null | undefined }) {
  const k = bandKey(band);
  return k ? (
    <Badge tone={k} dot>
      {BAND_LABEL[k]}
    </Badge>
  ) : (
    <Badge tone="neutral">{band == null ? '—' : String(band)}</Badge>
  );
}

/** Statut post-quantique d'une cryptographie. */
const PQC: Record<string, [string, Tone]> = {
  vulnerable: ['Vulnérable', 'critical'],
  hybrid: ['Hybride', 'info'],
  pqc: ['PQC', 'success'],
  not_applicable: ['Non applicable', 'neutral'],
};
export function PqcBadge({ status }: { status: string }) {
  const [label, tone] = PQC[status] ?? [status, 'neutral' as Tone];
  return (
    <Badge tone={tone} dot>
      {label}
    </Badge>
  );
}

/** Marqueur des fonctions non terminées : jamais de données simulées. */
export function SoonBadge({ label = 'Bientôt disponible' }: { label?: string }) {
  return <Badge tone="neutral">{label}</Badge>;
}
