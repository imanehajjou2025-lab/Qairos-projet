import {
  Clock3,
  Gauge,
  ScrollText,
  ShieldAlert,
  ShieldCheck,
  Boxes,
  Wrench,
  ClipboardCheck,
} from 'lucide-react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis, Cell } from 'recharts';
import { KpiCard } from '../../components/blocks/KpiCard';
import { Async } from '../../components/ui/Async';
import { BAND_LABEL, Badge, bandKey, type BandKey } from '../../components/ui/Badge';
import { Card, CardHeader } from '../../components/ui/Card';
import { PageHeader } from '../../components/ui/PageHeader';
import { RobotGreeter } from '../../components/ui/RobotGreeter';
import { ProgressBar } from '../../components/ui/States';
import { useApi } from '../../hooks/useApi';
import { formatDate } from '../../services/format';
import { ROLE_LABEL, type Dashboard } from '../../types/api';
import { useAuth } from '../auth/AuthContext';

type Sec = Record<string, unknown>;
const num = (v: unknown) => (typeof v === 'number' ? v : 0);
const BAND_COLOR: Record<string, string> = {
  critical: '#D94B50',
  high: '#D9743A',
  medium: '#D99A32',
  low: '#4F7CB8',
};
const tip = {
  background: 'var(--qairos-surface-2)',
  border: '1px solid var(--qairos-line-strong)',
  borderRadius: 8,
  fontSize: 12,
};

function BandChart({ title, data }: { title: string; data: Record<string, number> }) {
  // Normalise les libellés du Core (français ou 1-4), regroupe et ordonne du plus grave au moins grave.
  const sum: Partial<Record<BandKey, number>> = {};
  for (const [raw, n] of Object.entries(data)) {
    const k = bandKey(raw);
    if (k) sum[k] = (sum[k] ?? 0) + n;
  }
  const rows = (['critical', 'high', 'medium', 'low'] as const)
    .filter((k) => sum[k])
    .map((k) => ({ band: k, label: BAND_LABEL[k], n: sum[k] ?? 0 }));
  return (
    <Card>
      <CardHeader title={title} />
      <div className="h-56 px-3 py-4">
        {rows.length === 0 ? (
          <p className="py-16 text-center text-sm text-fg-muted">Aucune donnée.</p>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={rows}>
              <defs>
                {rows.map((r) => (
                  <linearGradient key={r.band} id={`bar-${r.band}`} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0" stopColor={BAND_COLOR[r.band] ?? '#718096'} />
                    <stop offset="1" stopColor={BAND_COLOR[r.band] ?? '#718096'} stopOpacity={0.35} />
                  </linearGradient>
                ))}
              </defs>
              <CartesianGrid stroke="var(--qairos-line)" vertical={false} />
              <XAxis dataKey="label" tick={{ fill: 'var(--qairos-fg-muted)', fontSize: 12 }} />
              <YAxis allowDecimals={false} tick={{ fill: 'var(--qairos-fg-muted)', fontSize: 12 }} />
              <Tooltip contentStyle={tip} cursor={{ fill: 'rgb(23 59 112 / 0.06)' }} />
              <Bar dataKey="n" name="Nombre" radius={[6, 6, 0, 0]}>
                {rows.map((r) => (
                  <Cell key={r.band} fill={`url(#bar-${r.band})`} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        )}
      </div>
    </Card>
  );
}

export function DashboardPage() {
  const { user, can } = useAuth();
  const role = user?.role ?? 'analyst';
  const state = useApi<Dashboard>(`/dashboard/${role}`, { pollMs: 60000 });
  return (
    <div className="sm:pb-64">
      {can('ai.use') && <RobotGreeter />}
      <PageHeader
        icon={<Gauge className="size-7" />}
        title="Tableau de bord"
        description={`Vue ${ROLE_LABEL[role]} de ${user?.organization.name ?? ''} — agrégée par le Core, uniquement sur votre organisation.`}
        live
        badges={state.data && <Badge tone="neutral">Généré le {formatDate(state.data.generated_at)}</Badge>}
      />
      <Async state={state}>
        {(d) => {
          const s = d.sections as Record<string, Sec | undefined>;
          const inv = s.inventory,
            fnd = s.findings,
            qt = s.quantum,
            rk = s.risks,
            rem = s.remediations,
            led = s.ledger,
            aud = s.audits;
          return (
            <div className="space-y-6">
              <div className="fx-stagger grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                {inv && (
                  <KpiCard
                    label="Actifs"
                    value={num(inv.assets)}
                    hint={`${num(inv.internet_exposed)} exposés à Internet · ${num(inv.critical_assets)} critiques`}
                    icon={<Boxes className="size-6" />}
                  />
                )}
                {qt && (
                  <KpiCard
                    label="Actifs vulnérables (quantique)"
                    value={num(qt.vulnerable_assets)}
                    hint={`${num(qt.assessed_assets)} évalué(s)`}
                    icon={<Clock3 className="size-6" />}
                    tone={num(qt.vulnerable_assets) ? 'text-sev-high' : 'text-success'}
                  />
                )}
                {qt && (
                  <KpiCard
                    label="En retard de migration"
                    value={num(qt.late_assets)}
                    hint="date limite PQC dépassée"
                    icon={<ShieldAlert className="size-6" />}
                    tone={num(qt.late_assets) ? 'text-sev-critical' : 'text-success'}
                  />
                )}
                {rk && (
                  <KpiCard
                    label="Risques ouverts"
                    value={num(rk.open)}
                    hint={`niveau max ${num(rk.max_level)} · ${num(rk.accepted)} acceptés`}
                    icon={<ShieldAlert className="size-6" />}
                    tone={num(rk.max_level) >= 15 ? 'text-sev-critical' : 'text-fg'}
                  />
                )}
                {fnd && (
                  <KpiCard
                    label="Vulnérabilités ouvertes"
                    value={num(fnd.open)}
                    hint={`${num(fnd.open_kev)} exploitées activement (KEV)`}
                    icon={<ShieldAlert className="size-6" />}
                    tone={num(fnd.open_kev) ? 'text-sev-critical' : 'text-fg'}
                  />
                )}
                {rem && (
                  <KpiCard
                    label="Remédiations"
                    value={num(rem.total)}
                    hint={`${num(rem.overdue)} en retard · ${num(rem.awaiting_validation)} à valider`}
                    icon={<Wrench className="size-6" />}
                    tone={num(rem.overdue) ? 'text-warning' : 'text-fg'}
                  />
                )}
                {aud && (
                  <KpiCard
                    label="Constats d’audit ouverts"
                    value={num(aud.open_findings)}
                    icon={<ClipboardCheck className="size-6" />}
                  />
                )}
                {led && (
                  <KpiCard
                    label="Blocs scellés (ML-DSA)"
                    value={num(led.blocks)}
                    hint={`${num(led.pending_entries)} preuve(s) en attente`}
                    icon={<ScrollText className="size-6" />}
                    tone="text-success"
                  />
                )}
              </div>
              <div className="grid gap-4 lg:grid-cols-2">
                {rk && (
                  <BandChart
                    title="Risques ouverts par niveau"
                    data={(rk.by_band as Record<string, number>) ?? {}}
                  />
                )}
                {fnd && (
                  <BandChart
                    title="Vulnérabilités ouvertes par sévérité"
                    data={(fnd.by_band as Record<string, number>) ?? {}}
                  />
                )}
              </div>
              {Array.isArray(s.compliance) && (
                <Card>
                  <CardHeader
                    title="Conformité par référentiel"
                    actions={<ShieldCheck className="size-4 text-fg-subtle" />}
                  />
                  <ul className="divide-y divide-line">
                    {(
                      s.compliance as unknown as {
                        code: string;
                        name: string;
                        compliance_rate: number | null;
                        coverage_rate: number | null;
                      }[]
                    ).map((f) => (
                      <li key={f.code} className="space-y-2 px-5 py-3 text-sm">
                        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
                          <span className="font-medium text-fg">{f.name}</span>
                          <span className="text-fg-muted">
                            conformité{' '}
                            {f.compliance_rate === null ? '—' : `${Math.round(f.compliance_rate * 100)} %`} ·
                            couverture{' '}
                            {f.coverage_rate === null ? '—' : `${Math.round(f.coverage_rate * 100)} %`}
                          </span>
                        </div>
                        <ProgressBar value={Math.round((f.compliance_rate ?? 0) * 100)} />
                      </li>
                    ))}
                  </ul>
                </Card>
              )}
            </div>
          );
        }}
      </Async>
    </div>
  );
}
