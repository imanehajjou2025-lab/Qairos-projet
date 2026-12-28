import {
  Clock3,
  ScrollText,
  ShieldAlert,
  ShieldCheck,
  Boxes,
  FileBarChart,
  Radar,
  Wrench,
  ClipboardCheck,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis, Cell } from 'recharts';
import { KpiCard } from '../../components/blocks/KpiCard';
import { Async } from '../../components/ui/Async';
import { BAND_LABEL, bandKey, type BandKey } from '../../components/ui/Badge';
import { Card, CardHeader } from '../../components/ui/Card';
import { Constellation, Hero, SectionTitle, SolidTile } from '../../components/blocks/DashboardArt';
import { RobotGreeter } from '../../components/ui/RobotGreeter';
import { Button } from '../../components/ui/Button';
import {
  CryptoDonut,
  Priorities,
  RiskHeatmap,
  Ring,
  TopExposed,
} from '../../components/blocks/DashboardCharts';
import { useApi } from '../../hooks/useApi';
import type { Assessment, CryptoAsset, Dashboard, Risk } from '../../types/api';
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
  const crypto = useApi<CryptoAsset[]>('/crypto/assets?limit=500');
  const risks = useApi<Risk[]>('/risks');
  const exposure = useApi<Assessment[]>('/quantum/assessments?limit=500');
  const inventory = crypto.data ?? [];
  const protectedCount = inventory.filter((c) => c.pqc_status === 'hybrid' || c.pqc_status === 'pqc').length;
  const concerned = protectedCount + inventory.filter((c) => c.pqc_status === 'vulnerable').length;
  const readiness = concerned ? protectedCount / concerned : null;
  return (
    <div className="dashboard pb-24">
      {can('ai.use') && (
        <div style={{ zoom: 0.65 }}>
          <RobotGreeter />
        </div>
      )}
      <Hero
        name={user?.full_name.split(' ')[0] ?? ''}
        actions={
          <>
            {can('collection.run') && (
              <Link to="/crypto">
                <Button variant="primary" icon={<Radar className="size-4" />}>
                  Lancer un scan
                </Button>
              </Link>
            )}
            <Link to="/reporting">
              <Button variant="secondary" icon={<FileBarChart className="size-4" />}>
                Voir le rapport
              </Button>
            </Link>
          </>
        }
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
          const frameworks =
            (
              s.compliance as unknown as
                | {
                    frameworks?: {
                      code: string;
                      name: string;
                      compliance_rate: number | null;
                      coverage_rate: number | null;
                    }[];
                  }
                | undefined
            )?.frameworks ?? [];
          return (
            <div className="space-y-6">
              <div className="grid gap-4 lg:grid-cols-[1.1fr_1fr]">
                <section className="relative flex h-full flex-col justify-center overflow-hidden rounded-3xl bg-[linear-gradient(140deg,#0E2547,#173B70_55%,#0F6F73)] p-4 text-white shadow-lg dark:bg-[linear-gradient(140deg,#081426,#10294F_55%,#0C4F53)]">
                  <Constellation className="right-0 bottom-0 h-4/5 w-3/4 text-[#8ff0e6] opacity-30" />
                  <p className="relative text-[11px] font-semibold tracking-[0.18em] text-[#8ff0e6] uppercase">
                    Préparation post-quantique
                  </p>
                  <div className="relative mt-4 flex flex-wrap items-center justify-center gap-6 [--qairos-fg:#fff] [--qairos-line:rgb(255_255_255/0.18)]">
                    <Ring value={readiness} size={132} label="Préparation post-quantique" />
                    <div className="max-w-64 text-center sm:text-left">
                      <p className="text-2xl font-bold">
                        {readiness === null
                          ? 'Commencez par un scan'
                          : readiness >= 0.8
                            ? 'Vous êtes bien engagés'
                            : readiness >= 0.4
                              ? 'La transition est lancée'
                              : 'Il est temps d’agir'}
                      </p>
                      <p className="mt-2 text-sm text-white/80">
                        {protectedCount} élément(s) hybride(s) ou post-quantique(s) sur {concerned}{' '}
                        concerné(s) par la menace quantique.
                      </p>
                    </div>
                  </div>
                </section>
                <Priorities
                  items={[
                    {
                      n: num(qt?.late_assets),
                      text: 'actif(s) en retard de migration',
                      to: '/quantum',
                      tone: 'critical',
                    },
                    {
                      n: num(fnd?.open_kev),
                      text: 'faille(s) exploitée(s) activement',
                      to: '/q-threat',
                      tone: 'critical',
                    },
                    { n: num(rem?.overdue), text: 'correction(s) en retard', to: '/q-control', tone: 'high' },
                    { n: num(rk?.open), text: 'risque(s) ouvert(s) à traiter', to: '/risks', tone: 'high' },
                    {
                      n: num(rem?.awaiting_validation),
                      text: 'correction(s) à valider',
                      to: '/q-control',
                      tone: 'medium',
                    },
                    {
                      n: num(aud?.open_findings),
                      text: 'constat(s) d’audit ouvert(s)',
                      to: '/audits',
                      tone: 'medium',
                    },
                    {
                      n: num(led?.pending_entries),
                      text: 'preuve(s) à sceller',
                      to: '/ledger',
                      tone: 'medium',
                    },
                  ]}
                />
              </div>
              <SectionTitle hint="Les chiffres qui comptent aujourd’hui">Vue d’ensemble</SectionTitle>
              <div className="fx-stagger flex flex-wrap gap-4">
                {inv && (
                  <SolidTile
                    label="Actifs suivis"
                    value={num(inv.assets)}
                    hint={`${num(inv.internet_exposed)} exposés à Internet · ${num(inv.critical_assets)} critiques`}
                    icon={<Boxes />}
                    color="blue"
                    to="/assets"
                  />
                )}
                {qt && (
                  <SolidTile
                    label="Vulnérables au quantique"
                    value={num(qt.vulnerable_assets)}
                    hint={`${num(qt.late_assets)} en retard · ${num(qt.assessed_assets)} évalué(s)`}
                    icon={<Clock3 />}
                    color={num(qt.vulnerable_assets) ? 'red' : 'teal'}
                    to="/quantum"
                  />
                )}
                {rk && (
                  <SolidTile
                    label="Risques ouverts"
                    value={num(rk.open)}
                    hint={`niveau max ${num(rk.max_level)} · ${num(rk.accepted)} acceptés`}
                    icon={<ShieldAlert />}
                    color={num(rk.max_level) >= 15 ? 'red' : 'navy'}
                    to="/risks"
                  />
                )}
                {led && (
                  <SolidTile
                    label="Blocs scellés (ML-DSA)"
                    value={num(led.blocks)}
                    hint={`${num(led.pending_entries)} preuve(s) en attente`}
                    icon={<ScrollText />}
                    color="green"
                    to="/ledger"
                  />
                )}
              </div>
              <div className="fx-stagger flex flex-wrap gap-4 *:min-w-56 *:flex-1">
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
              </div>
              <SectionTitle hint="Où vous en êtes face aux menaces">Exposition et risques</SectionTitle>
              <div className="grid gap-4 lg:grid-cols-3">
                {crypto.data && <CryptoDonut rows={crypto.data} />}
                {risks.data && <RiskHeatmap rows={risks.data} />}
                {exposure.data && <TopExposed rows={exposure.data} />}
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
              {frameworks.length > 0 && (
                <SectionTitle hint="Lois marocaines et référentiels internationaux">Conformité</SectionTitle>
              )}
              {frameworks.length > 0 && (
                <Card className="relative overflow-hidden">
                  <span
                    className="pointer-events-none absolute -right-8 -bottom-10 text-accent opacity-10"
                    aria-hidden
                  >
                    <ShieldCheck className="size-56" />
                  </span>
                  <ul className="flex flex-wrap justify-center gap-x-6 gap-y-5 px-5 py-5 *:w-44">
                    {frameworks.map((f) => (
                      <li key={f.code} className="flex flex-col items-center text-center text-sm">
                        <Ring value={f.compliance_rate} size={112} label={f.name} />
                        <span className="mt-2 font-semibold text-fg" title={f.name}>
                          {f.name.split(' — ')[0]}
                        </span>
                        <span className="line-clamp-2 text-xs text-fg-subtle">{f.name.split(' — ')[1]}</span>
                        <span className="text-xs text-fg-muted">
                          couverture{' '}
                          {f.coverage_rate === null ? '—' : `${Math.round(f.coverage_rate * 100)} %`}
                        </span>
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
