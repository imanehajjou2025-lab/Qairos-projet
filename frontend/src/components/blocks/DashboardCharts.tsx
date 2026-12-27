/**
 * Graphiques du tableau de bord. Uniquement des données réelles de l'API ; chaque valeur est aussi écrite
 * (jamais portée par la couleur seule). Un bloc sans accès (403) ou sans données le dit simplement.
 */
import { Link } from 'react-router-dom';
import { ArrowRight, Bot, CheckCircle2, Clock3, FileCheck2, Network } from 'lucide-react';
import { Card, CardHeader } from '../ui/Card';
import { bandKey } from '../ui/Badge';
import type { Assessment, CryptoAsset, Risk } from '../../types/api';

const pct = (v: number) => `${Math.round(v * 100)} %`;
const BAND_VAR: Record<string, string> = {
  critical: 'var(--qairos-sev-critical)',
  high: 'var(--qairos-sev-high)',
  medium: 'var(--qairos-warning)',
  low: '#4F7CB8',
};

/* ------------------------------------------------------------------ anneau */
export function Ring({ value, size = 140, label }: { value: number | null; size?: number; label: string }) {
  const r = 52;
  const c = 2 * Math.PI * r;
  const v = value ?? 0;
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 128 128"
      role="img"
      aria-label={`${label} : ${value === null ? 'non évalué' : pct(v)}`}
    >
      <defs>
        <linearGradient id="ring" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#2F67B3" />
          <stop offset="1" stopColor="#1FB5A8" />
        </linearGradient>
      </defs>
      <circle cx="64" cy="64" r={r} fill="none" stroke="var(--qairos-line)" strokeWidth="12" />
      {v > 0 && (
        <circle
          cx="64"
          cy="64"
          r={r}
          fill="none"
          stroke="url(#ring)"
          strokeWidth="12"
          strokeLinecap="round"
          strokeDasharray={`${c * v} ${c}`}
          transform="rotate(-90 64 64)"
        />
      )}
      <text x="64" y="72" textAnchor="middle" fontSize="24" fontWeight="700" fill="var(--qairos-fg)">
        {value === null ? '—' : pct(v)}
      </text>
    </svg>
  );
}

/* ------------------------------------------------------------------ répartition cryptographique */
const CRYPTO = [
  { key: 'vulnerable', label: 'Vulnérable au quantique', color: 'var(--qairos-sev-critical)' },
  { key: 'hybrid', label: 'Hybride', color: '#159A91' },
  { key: 'pqc', label: 'Post-quantique', color: '#4F7CB8' },
  { key: 'not_applicable', label: 'Non concerné', color: '#A3AEC0' },
] as const;

export function CryptoDonut({ rows }: { rows: CryptoAsset[] }) {
  const counts = CRYPTO.map((s) => ({ ...s, n: rows.filter((r) => r.pqc_status === s.key).length }));
  const total = counts.reduce((a, b) => a + b.n, 0);
  const r = 52;
  const c = 2 * Math.PI * r;
  const shown = counts.filter((s) => s.n);
  const arcs = shown.map((s, i) => ({
    ...s,
    len: (c * s.n) / total,
    offset: (c * shown.slice(0, i).reduce((a, b) => a + b.n, 0)) / total,
  }));
  return (
    <Card>
      <CardHeader title="Votre cryptographie" subtitle="Éléments trouvés par les scans" />
      {total === 0 ? (
        <p className="px-5 py-12 text-center text-sm text-fg-muted">Lancez un scan pour la découvrir.</p>
      ) : (
        <div className="flex flex-wrap items-center justify-center gap-5 px-5 py-5">
          <svg
            width="150"
            height="150"
            viewBox="0 0 128 128"
            role="img"
            aria-label="Répartition cryptographique"
          >
            {arcs.map((s) => (
              <circle
                key={s.key}
                cx="64"
                cy="64"
                r={r}
                fill="none"
                stroke={s.color}
                strokeWidth="16"
                strokeDasharray={`${Math.max(s.len - 2, 1)} ${c}`}
                strokeDashoffset={-s.offset}
                transform="rotate(-90 64 64)"
              >
                <title>{`${s.label} : ${s.n}`}</title>
              </circle>
            ))}
            <text x="64" y="66" textAnchor="middle" fontSize="24" fontWeight="700" fill="var(--qairos-fg)">
              {total}
            </text>
            <text x="64" y="82" textAnchor="middle" fontSize="10" fill="var(--qairos-fg-muted)">
              éléments
            </text>
          </svg>
          <ul className="min-w-40 space-y-2 text-sm">
            {counts.map((s) => (
              <li key={s.key} className="flex items-center gap-2">
                <span className="size-2.5 rounded-full" style={{ background: s.color }} aria-hidden />
                <span className="text-fg-muted">{s.label}</span>
                <span className="ml-auto pl-3 font-semibold text-fg">{s.n}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}

/* ------------------------------------------------------------------ carte de chaleur des risques */
export function RiskHeatmap({ rows }: { rows: Risk[] }) {
  const open = rows.filter((r) => r.status !== 'closed');
  return (
    <Card>
      <CardHeader
        title="Carte des risques"
        subtitle={`${open.length} risque(s) ouvert(s) : probabilité × impact`}
      />
      <div className="px-5 py-4">
        <div className="flex gap-2">
          <span className="self-center text-[11px] text-fg-subtle [writing-mode:vertical-rl] rotate-180">
            Probabilité →
          </span>
          <div className="grid flex-1 grid-cols-5 gap-1">
            {[5, 4, 3, 2, 1].flatMap((l) =>
              [1, 2, 3, 4, 5].map((i) => {
                const here = open.filter((r) => r.likelihood === l && r.impact === i);
                const color = here.length ? BAND_VAR[bandKey(here[0]?.band ?? '') ?? 'low'] : undefined;
                return (
                  <div
                    key={`${l}-${i}`}
                    title={`Probabilité ${l}, impact ${i} : ${here.map((r) => r.title).join(' ; ') || 'aucun risque'}`}
                    className="flex h-9 items-center justify-center rounded-md border border-line text-sm font-bold text-fg transition hover:scale-105"
                    style={
                      color
                        ? { background: `color-mix(in srgb, ${color} 30%, transparent)`, borderColor: color }
                        : { background: 'var(--qairos-surface-2)' }
                    }
                  >
                    {here.length || ''}
                  </div>
                );
              }),
            )}
          </div>
        </div>
        <p className="mt-1.5 text-center text-[11px] text-fg-subtle">Impact →</p>
      </div>
    </Card>
  );
}

/* ------------------------------------------------------------------ actifs les plus exposés */
export function TopExposed({ rows }: { rows: Assessment[] }) {
  const top = [...rows].sort((a, b) => b.priority_score - a.priority_score).slice(0, 5);
  return (
    <Card>
      <CardHeader title="Actifs les plus exposés" subtitle="Probabilité de déchiffrement futur (Q-CLOCK)" />
      {top.length === 0 ? (
        <div className="flex flex-col items-center gap-2 px-5 py-10 text-center text-sm text-fg-muted">
          <CheckCircle2 className="size-8 text-success" aria-hidden />
          Aucun actif exposé dans la dernière évaluation.
        </div>
      ) : (
        <ul className="space-y-3 px-5 py-4">
          {top.map((a) => (
            <li key={a.asset_id} className="text-sm">
              <div className="mb-1 flex justify-between gap-3">
                <span className="truncate font-medium text-fg">{a.asset_name ?? a.asset_id}</span>
                <span className="shrink-0 text-fg-muted">
                  {pct(a.p_exposure)}
                  {a.late && <span className="ml-1.5 font-semibold text-sev-critical">en retard</span>}
                </span>
              </div>
              <div className="h-2 rounded-full bg-surface-2">
                <div
                  className="h-2 rounded-full bg-[linear-gradient(90deg,#D9743A,#D94B50)]"
                  style={{ width: `${Math.max(a.p_exposure * 100, 2)}%` }}
                />
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

/* ------------------------------------------------------------------ priorités */
export interface Todo {
  n: number;
  text: string;
  to: string;
  tone: 'critical' | 'high' | 'medium';
}

const SHORTCUTS = [
  { to: '/quantum', label: 'Horloge', icon: Clock3 },
  { to: '/map', label: 'Cartographie', icon: Network },
  { to: '/assistant', label: 'Assistant IA', icon: Bot },
  { to: '/evidence', label: 'Preuves', icon: FileCheck2 },
];

export function Priorities({ items }: { items: Todo[] }) {
  const list = items.filter((i) => i.n > 0);
  return (
    <Card className="flex h-full flex-col">
      <CardHeader title="Vos priorités" subtitle="Là où agir maintenant" />
      {list.length === 0 ? (
        <div className="flex flex-col items-center gap-2 px-5 py-10 text-center text-sm text-fg-muted">
          <CheckCircle2 className="size-8 text-success" aria-hidden />
          Tout est à jour. Beau travail.
        </div>
      ) : (
        <ul className="space-y-2 px-4 py-4">
          {list.slice(0, 4).map((i) => (
            <li key={i.text}>
              <Link
                to={i.to}
                className="group flex items-center gap-3 rounded-xl border border-line bg-surface-2/60 px-3 py-2.5 text-sm transition hover:-translate-y-0.5 hover:border-accent"
              >
                <span
                  className="flex h-8 min-w-8 items-center justify-center rounded-lg px-1.5 font-bold text-fg"
                  style={{ background: `color-mix(in srgb, ${BAND_VAR[i.tone]} 25%, transparent)` }}
                >
                  {i.n}
                </span>
                <span className="flex-1 text-fg">{i.text}</span>
                <ArrowRight
                  className="size-4 text-fg-subtle transition group-hover:translate-x-1"
                  aria-hidden
                />
              </Link>
            </li>
          ))}
        </ul>
      )}
      <nav aria-label="Raccourcis" className="mt-auto grid grid-cols-4 gap-2 border-t border-line px-4 py-3">
        {SHORTCUTS.map(({ to, label, icon: Icon }) => (
          <Link
            key={to}
            to={to}
            className="group flex flex-col items-center gap-1.5 rounded-xl p-2 text-center text-[11px] font-medium text-fg-muted transition hover:-translate-y-1 hover:text-fg"
          >
            <span className="flex size-10 items-center justify-center rounded-2xl bg-[linear-gradient(135deg,#173B70,#159A91)] text-white shadow-md transition group-hover:scale-110">
              <Icon className="size-5" aria-hidden />
            </span>
            {label}
          </Link>
        ))}
      </nav>
    </Card>
  );
}
