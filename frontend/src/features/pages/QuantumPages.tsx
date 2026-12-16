import { useState } from 'react';
import { Clock3, KeyRound } from 'lucide-react';
import { DataTable, type Column } from '../../components/blocks/DataTable';
import { Drawer } from '../../components/blocks/Drawer';
import { KpiCard } from '../../components/blocks/KpiCard';
import { Async } from '../../components/ui/Async';
import { Badge, PqcBadge } from '../../components/ui/Badge';
import { Card } from '../../components/ui/Card';
import { PageHeader } from '../../components/ui/PageHeader';
import { ProgressBar } from '../../components/ui/States';
import { useApi } from '../../hooks/useApi';
import { formatDate } from '../../services/format';
import type { Assessment, CryptoAsset } from '../../types/api';

const pct = (p: number) => `${(p * 100).toFixed(1).replace('.', ',')} %`;

function Deadline({ a }: { a: Assessment }) {
  if (!a.vulnerable) return <span className="text-fg-subtle">Non concerné</span>;
  if (a.late)
    return (
      <Badge tone="critical" dot>
        En retard
      </Badge>
    );
  return (
    <span className="text-fg">
      {a.deadline_date ? new Date(a.deadline_date).toLocaleDateString('fr-FR') : '—'}
      {a.d_star_years != null && (
        <span className="ml-1 text-xs text-fg-subtle">
          ({a.d_star_years.toFixed(1).replace('.', ',')} an(s))
        </span>
      )}
    </span>
  );
}

export function QuantumPage() {
  const state = useApi<Assessment[]>('/quantum/assessments?limit=500');
  const [sel, setSel] = useState<Assessment | null>(null);
  const columns: Column<Assessment>[] = [
    {
      key: 'asset',
      header: 'Actif',
      sort: (a, b) => (a.asset_name ?? '').localeCompare(b.asset_name ?? ''),
      render: (a) => <span className="font-semibold text-fg">{a.asset_name ?? a.asset_id}</span>,
    },
    {
      key: 'p',
      header: 'Probabilité d’exposition',
      sort: (a, b) => a.p_exposure - b.p_exposure,
      render: (a) => (
        <div className="w-40">
          <div className="mb-1 text-xs text-fg-muted">{pct(a.p_exposure)}</div>
          <ProgressBar value={a.p_exposure * 100} tone={a.p_exposure >= 0.5 ? 'danger' : 'accent'} />
        </div>
      ),
    },
    { key: 'dl', header: 'Date limite de migration', render: (a) => <Deadline a={a} /> },
    {
      key: 'x',
      header: 'X (confidentialité)',
      sort: (a, b) => a.x_years - b.x_years,
      render: (a) => `${a.x_years} ans`,
    },
    {
      key: 'y',
      header: 'Y (migration)',
      sort: (a, b) => a.y_years - b.y_years,
      render: (a) => `${a.y_years} ans`,
    },
    {
      key: 'prio',
      header: 'Priorité',
      sort: (a, b) => a.priority_score - b.priority_score,
      render: (a) => a.priority_score.toFixed(2).replace('.', ','),
    },
  ];
  return (
    <>
      <PageHeader
        icon={<Clock3 className="size-7" />}
        title="Horloge quantique"
        description="Pour chaque actif à cryptographie vulnérable : probabilité d’exposition (Mosca + Monte Carlo reproductible) et date limite pour commencer la migration post-quantique."
        live
      />
      <Async state={state}>
        {(rows) => {
          const vuln = rows.filter((r) => r.vulnerable);
          const next = vuln
            .filter((r) => !r.late && r.deadline_date)
            .sort((a, b) => (a.deadline_date ?? '').localeCompare(b.deadline_date ?? ''))[0];
          return (
            <div className="space-y-6">
              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                <KpiCard label="Actifs évalués" value={rows.length} icon={<Clock3 className="size-6" />} />
                <KpiCard
                  label="Vulnérables"
                  value={vuln.length}
                  tone={vuln.length ? 'text-sev-high' : 'text-success'}
                />
                <KpiCard
                  label="En retard"
                  value={vuln.filter((r) => r.late).length}
                  tone={vuln.some((r) => r.late) ? 'text-sev-critical' : 'text-success'}
                  hint="date limite dépassée"
                />
                <KpiCard
                  label="Prochaine échéance"
                  value={next?.deadline_date ? new Date(next.deadline_date).toLocaleDateString('fr-FR') : '—'}
                  hint={next?.asset_name ?? undefined}
                  tone="text-sev-info"
                />
              </div>
              <Card>
                <DataTable
                  rows={rows}
                  columns={columns}
                  label="Évaluations quantiques"
                  getId={(a) => a.asset_id}
                  searchText={(a) => `${a.asset_name ?? ''} ${a.state}`}
                  onRowClick={setSel}
                  selectedId={sel?.asset_id}
                  searchPlaceholder="Rechercher un actif…"
                  empty="Aucune évaluation : lancez une évaluation depuis le Core."
                />
              </Card>
              <Drawer
                open={!!sel}
                onClose={() => setSel(null)}
                title={sel?.asset_name ?? 'Actif'}
                subtitle={sel ? <Deadline a={sel} /> : undefined}
              >
                {sel && (
                  <dl className="grid grid-cols-2 gap-4 text-sm">
                    {(
                      [
                        ['Probabilité d’exposition', pct(sel.p_exposure)],
                        ['Priorité', sel.priority_score.toFixed(2)],
                        ['X — confidentialité', `${sel.x_years} ans`],
                        ['Y — durée de migration', `${sel.y_years} ans (${sel.y_source})`],
                        ['État', sel.state],
                        ['Calculé le', formatDate(sel.computed_at)],
                      ] as const
                    ).map(([k, v]) => (
                      <div key={k}>
                        <dt className="text-xs text-fg-subtle">{k}</dt>
                        <dd className="mt-0.5 font-semibold text-fg">{v}</dd>
                      </div>
                    ))}
                    <p className="col-span-2 rounded-lg border border-line bg-surface-2/60 p-3 text-xs text-fg-muted">
                      Exposé si (d + Y) + X &gt; Z, où Z (années avant un ordinateur quantique capable) est
                      tiré d’une distribution paramétrable. Les hypothèses sont modifiables et le calcul est
                      reproductible (graine fixée).
                    </p>
                  </dl>
                )}
              </Drawer>
            </div>
          );
        }}
      </Async>
    </>
  );
}

export function CryptoPage() {
  const state = useApi<CryptoAsset[]>('/crypto/assets?limit=500');
  const columns: Column<CryptoAsset>[] = [
    {
      key: 'target',
      header: 'Cible',
      sort: (a, b) => a.target.localeCompare(b.target),
      render: (c) => (
        <span className="font-mono text-xs text-fg">
          {c.target}
          {c.port ? `:${c.port}` : ''}
        </span>
      ),
    },
    {
      key: 'proto',
      header: 'Protocole',
      sort: (a, b) => a.protocol.localeCompare(b.protocol),
      render: (c) => c.protocol,
    },
    {
      key: 'algo',
      header: 'Algorithme',
      sort: (a, b) => a.algorithm.localeCompare(b.algorithm),
      render: (c) => (
        <span className="font-semibold text-fg">
          {c.algorithm}
          {c.key_size ? `-${c.key_size}` : ''}
          {c.curve ? ` (${c.curve})` : ''}
        </span>
      ),
    },
    { key: 'usage', header: 'Usage', render: (c) => c.usage },
    {
      key: 'pqc',
      header: 'Statut PQC',
      sort: (a, b) => a.pqc_status.localeCompare(b.pqc_status),
      render: (c) => <PqcBadge status={c.pqc_status} />,
    },
    {
      key: 'weak',
      header: 'Faiblesse classique',
      render: (c) =>
        c.classical_weakness ? (
          <Badge tone="warning">{c.classical_weakness}</Badge>
        ) : (
          <span className="text-fg-subtle">—</span>
        ),
    },
    {
      key: 'seen',
      header: 'Vu le',
      sort: (a, b) => a.last_seen.localeCompare(b.last_seen),
      render: (c) => formatDate(c.last_seen),
    },
  ];
  return (
    <>
      <PageHeader
        icon={<KeyRound className="size-7" />}
        title="Cryptographie (CBOM)"
        description="Inventaire cryptographique issu des scans (sslyze, ssh-audit, analyse de code) : algorithmes, vulnérabilité quantique et statut de migration."
        live
      />
      <Async state={state}>
        {(rows) => (
          <div className="space-y-6">
            <div className="grid gap-4 sm:grid-cols-3">
              <KpiCard
                label="Éléments cryptographiques"
                value={rows.length}
                icon={<KeyRound className="size-6" />}
              />
              <KpiCard
                label="Vulnérables au quantique"
                value={rows.filter((r) => r.quantum_vulnerable).length}
                tone={rows.some((r) => r.quantum_vulnerable) ? 'text-sev-high' : 'text-success'}
              />
              <KpiCard
                label="Hybrides ou PQC"
                value={rows.filter((r) => r.pqc_status === 'hybrid' || r.pqc_status === 'pqc').length}
                tone="text-success"
              />
            </div>
            <Card>
              <DataTable
                rows={rows}
                columns={columns}
                label="Cryptographie"
                getId={(c) => c.id}
                searchText={(c) => `${c.target} ${c.protocol} ${c.algorithm} ${c.pqc_status}`}
                searchPlaceholder="Rechercher un algorithme, une cible…"
                empty="Aucun inventaire cryptographique : lancez un scan."
              />
            </Card>
          </div>
        )}
      </Async>
    </>
  );
}
