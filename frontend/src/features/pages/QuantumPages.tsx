import { FormButton, type FieldSpec } from '../../components/blocks/FormDialog';
import { Button } from '../../components/ui/Button';
import { useToast } from '../../components/ui/Toast';
import { api, downloadFile, waitTask } from '../../services/api';
import { useAuth } from '../auth/AuthContext';
import { useState } from 'react';
import {
  Atom,
  Clock3,
  KeyRound,
  AlarmClock,
  CalendarClock,
  ShieldCheck,
  PenLine,
  TriangleAlert,
} from 'lucide-react';
import { DataTable, type Column } from '../../components/blocks/DataTable';
import { DetailHero, Gauge, Gauges, InfoGrid, Spotlight } from '../../components/blocks/Detail';
import { Drawer } from '../../components/blocks/Drawer';
import { Async } from '../../components/ui/Async';
import { Badge, PqcBadge } from '../../components/ui/Badge';
import { Card } from '../../components/ui/Card';
import { PageHeader } from '../../components/ui/PageHeader';
import { ProgressBar } from '../../components/ui/States';
import { useApi } from '../../hooks/useApi';
import { formatDate } from '../../services/format';
import type { Assessment, CryptoAsset } from '../../types/api';

interface Parameters {
  z_cdf: Record<string, number>;
  threshold: number;
  runs: number;
  seed: number;
}
interface Scope {
  id: string;
  name: string;
  active: boolean;
}

const pct = (p: number) => `${(p * 100).toFixed(1).replace('.', ',')} %`;

function nextDeadline(rows: Assessment[]) {
  const next = rows
    .filter((r) => r.vulnerable && !r.late && r.deadline_date)
    .sort((a, b) => (a.deadline_date ?? '').localeCompare(b.deadline_date ?? ''))[0];
  return next?.deadline_date
    ? { date: new Date(next.deadline_date).toLocaleDateString('fr-FR'), name: next.asset_name ?? '' }
    : undefined;
}

function Deadline({ a }: { a: Assessment }) {
  if (!a.vulnerable) return <span className="font-semibold text-success">Plus vulnérable</span>;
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
  const state = useApi<Assessment[]>('/quantum/assessments?include_resolved=true&limit=500');
  const [sel, setSel] = useState<Assessment | null>(null);
  const { can } = useAuth();
  const toast = useToast();
  const params = useApi<Parameters>('/quantum/parameters');
  const [busy, setBusy] = useState(false);
  async function assess() {
    setBusy(true);
    try {
      const task = await api.post<{ id: string }>('/quantum/assess');
      await waitTask(task.id);
      await state.reload();
      toast.show('success', 'Évaluation terminée.');
    } catch (e) {
      toast.show('error', e instanceof Error ? e.message : String(e));
    }
    setBusy(false);
  }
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
        description="Sachez quand agir : votre date limite de migration post-quantique, actif par actif."
        live
        actions={
          <>
            {can('quantum.manage') && params.data && (
              <FormButton
                title="Hypothèses de calcul"
                variant="secondary"
                intro="Probabilité cumulée d’un ordinateur quantique capable (Z), seuil et tirages. L’ancienne version est conservée."
                fields={[
                  ...Object.entries(params.data.z_cdf).map(([years, p]): FieldSpec => ({
                    name: `z_${years}`,
                    label: `P(Z ≤ ${years} ans)`,
                    type: 'number',
                    min: 0,
                    max: 1,
                    step: 0.01,
                    required: true,
                    initial: p,
                  })),
                  {
                    name: 'threshold',
                    label: 'Seuil d’exposition acceptable',
                    type: 'number',
                    min: 0,
                    max: 1,
                    step: 0.01,
                    required: true,
                    initial: params.data.threshold,
                  },
                  {
                    name: 'runs',
                    label: 'Tirages Monte Carlo',
                    type: 'number',
                    min: 1000,
                    max: 200000,
                    required: true,
                    initial: params.data.runs,
                  },
                  {
                    name: 'seed',
                    label: 'Graine',
                    type: 'number',
                    min: 0,
                    required: true,
                    initial: params.data.seed,
                  },
                  {
                    name: 'justification',
                    label: 'Justification',
                    type: 'textarea',
                    required: true,
                    minLength: 5,
                  },
                ]}
                submit={(b) => {
                  const body = b as Record<string, number | string>;
                  const z_cdf = Object.fromEntries(
                    Object.keys(body)
                      .filter((k) => k.startsWith('z_'))
                      .map((k) => [k.slice(2), body[k]]),
                  );
                  const { threshold, runs, seed, justification } = body;
                  return api.put('/quantum/parameters', { z_cdf, threshold, runs, seed, justification });
                }}
                success="Hypothèses enregistrées : relancez l’évaluation."
                onDone={() => params.reload()}
              >
                Hypothèses
              </FormButton>
            )}
            {can('collection.run') && (
              <Button variant="primary" loading={busy} onClick={() => void assess()}>
                Lancer l’évaluation
              </Button>
            )}
          </>
        }
      />
      <Async state={state}>
        {(rows) => {
          return (
            <div className="space-y-6">
              <Card>
                <DataTable
                  rows={rows}
                  columns={columns}
                  label="Évaluations quantiques"
                  insights={(all) => [
                    {
                      label: 'Migrations en retard',
                      value: all.filter((a) => a.late).length,
                      hint: 'date limite dépassée',
                      icon: <AlarmClock />,
                      ratio: all.filter((a) => a.late).length / all.length,
                      tone: all.some((a) => a.late) ? 'warn' : 'good',
                    },
                    {
                      label: 'Prochaine échéance',
                      value: nextDeadline(all)?.date ?? '—',
                      hint: nextDeadline(all)?.name ?? 'aucune migration à planifier',
                      icon: <CalendarClock />,
                    },
                    {
                      label: 'Exposition moyenne',
                      value: `${Math.round((all.reduce((t, a) => t + a.p_exposure, 0) / all.length) * 100)} %`,
                      hint: 'probabilité de déchiffrement',
                      icon: <Atom />,
                      ratio: all.reduce((t, a) => t + a.p_exposure, 0) / all.length,
                    },
                    {
                      label: 'Hors de portée',
                      value: all.filter((a) => !a.vulnerable).length,
                      hint: `sur ${all.length} actif(s) évalué(s)`,
                      icon: <ShieldCheck />,
                      ratio: all.filter((a) => !a.vulnerable).length / all.length,
                      tone: 'good',
                    },
                  ]}
                  facets={[
                    {
                      label: 'État',
                      value: (a) => a.state,
                      text: (v) =>
                        ({
                          late: 'En retard',
                          urgent: 'Urgent',
                          planned: 'À planifier',
                          not_applicable: 'Non vulnérable',
                        })[v] ?? v,
                    },
                  ]}
                  getId={(a) => a.asset_id}
                  searchText={(a) => `${a.asset_name ?? ''} ${a.state}`}
                  onRowClick={setSel}
                  selectedId={sel?.asset_id}
                  searchPlaceholder="Rechercher un actif…"
                  empty="Aucune évaluation : utilisez « Lancer l’évaluation »."
                />
              </Card>
              <Drawer
                open={!!sel}
                onClose={() => setSel(null)}
                title={sel?.asset_name ?? 'Actif'}
                subtitle={sel ? <Deadline a={sel} /> : undefined}
              >
                {sel && (
                  <div className="space-y-5 text-sm">
                    <DetailHero
                      icon={<Atom aria-hidden />}
                      badges={<Deadline a={sel} />}
                      actions={
                        can('inventory.write') && (
                          <FormButton
                            title="Durée de migration (Y)"
                            variant="secondary"
                            fields={[
                              {
                                name: 'years',
                                label: 'Années nécessaires',
                                type: 'number',
                                min: 0,
                                max: 30,
                                step: 0.5,
                                required: true,
                                initial: sel.y_years,
                              },
                              { name: 'note', label: 'Note', type: 'textarea' },
                            ]}
                            submit={(b) => api.put(`/quantum/migration-estimates/${sel.asset_id}`, b)}
                            success="Estimation enregistrée : relancez l’évaluation."
                          >
                            Estimer Y
                          </FormButton>
                        )
                      }
                    />
                    <Spotlight
                      ratio={sel.p_exposure}
                      value={pct(sel.p_exposure)}
                      color={
                        sel.late
                          ? 'var(--qairos-sev-critical)'
                          : sel.vulnerable
                            ? 'var(--qairos-sev-high)'
                            : 'var(--qairos-sev-low)'
                      }
                      kicker="Probabilité d’exposition"
                      title={
                        sel.late
                          ? 'Migration en retard'
                          : sel.vulnerable
                            ? 'Migration à anticiper'
                            : 'Non vulnérable au quantique'
                      }
                    >
                      Calculé le {formatDate(sel.computed_at)}
                    </Spotlight>
                    <Gauges>
                      <Gauge
                        label="X · confidentialité"
                        ratio={sel.x_years / 25}
                        text={`${sel.x_years} ans`}
                      />
                      <Gauge label="Y · migration" ratio={sel.y_years / 8} text={`${sel.y_years} ans`} />
                      <Gauge
                        label="Priorité"
                        ratio={sel.priority_score / 6}
                        text={sel.priority_score.toFixed(2)}
                      />
                    </Gauges>
                    <InfoGrid
                      items={[
                        [
                          'Date limite',
                          sel.deadline_date ? new Date(sel.deadline_date).toLocaleDateString('fr-FR') : null,
                        ],
                        ['Origine de Y', sel.y_source === 'manual' ? 'Saisie manuelle' : 'Valeur par défaut'],
                      ]}
                    />
                    <p className="rounded-xl border border-line bg-surface-2 p-3 text-xs text-fg-muted">
                      Exposé si (d + Y) + X &gt; Z, où Z (années avant un ordinateur quantique capable) est
                      tiré d’une distribution paramétrable. Les hypothèses sont modifiables et le calcul est
                      reproductible (graine fixée).
                    </p>
                  </div>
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
  const scopes = useApi<Scope[]>('/scopes');
  const { can } = useAuth();
  const toast = useToast();
  const scopeOptions = (scopes.data ?? [])
    .filter((x) => x.active)
    .map((x) => ({ value: x.id, label: x.name }));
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
        description="Révélez la cryptographie cachée de vos systèmes et repérez ce que le quantique menacera."
        live
        actions={
          <>
            {can('scopes.manage') && (
              <FormButton
                title="Nouveau périmètre autorisé"
                variant="secondary"
                intro="Aucun scan n’est possible hors d’un périmètre déclaré."
                fields={[
                  { name: 'name', label: 'Nom', required: true },
                  {
                    name: 'targets',
                    label: 'Cibles (une par ligne : IP, réseau ou nom)',
                    type: 'lines',
                    required: true,
                  },
                  { name: 'exclusions', label: 'Exclusions (une par ligne)', type: 'lines' },
                ]}
                submit={(b) => api.post('/scopes', b)}
                onDone={() => scopes.reload()}
              >
                Périmètre
              </FormButton>
            )}
            {can('collection.run') && (
              <>
                <Button
                  variant="secondary"
                  onClick={() =>
                    void downloadFile('/crypto/cbom', 'cbom.json').catch((e: Error) =>
                      toast.show('error', e.message),
                    )
                  }
                >
                  CBOM
                </Button>
                <FormButton
                  title="Scanner la cryptographie"
                  fields={[
                    {
                      name: 'scope_id',
                      label: 'Périmètre',
                      type: 'select',
                      required: true,
                      options: scopeOptions,
                    },
                  ]}
                  submit={async (b) => {
                    const task = await api.post<{ task_id: string }>('/crypto/scan', b);
                    await waitTask(task.task_id);
                  }}
                  success="Scan terminé."
                  confirmLabel="Scanner"
                  onDone={() => state.reload()}
                >
                  Scanner
                </FormButton>
              </>
            )}
          </>
        }
      />
      <Async state={state}>
        {(rows) => (
          <div className="space-y-6">
            <Card>
              <DataTable
                rows={rows}
                columns={columns}
                label="Cryptographie"
                insights={(all) => [
                  {
                    label: 'Cassable demain',
                    value: all.filter((k) => k.quantum_vulnerable).length,
                    hint: 'algorithmes vulnérables au quantique',
                    icon: <Atom />,
                    ratio: all.filter((k) => k.quantum_vulnerable).length / all.length,
                    tone: all.some((k) => k.quantum_vulnerable) ? 'warn' : 'good',
                  },
                  {
                    label: 'Déjà post-quantiques',
                    value: all.filter((k) => k.pqc_status === 'hybrid' || k.pqc_status === 'pqc').length,
                    hint: 'hybrides ou PQC',
                    icon: <ShieldCheck />,
                    ratio:
                      all.filter((k) => k.pqc_status === 'hybrid' || k.pqc_status === 'pqc').length /
                      all.length,
                    tone: 'good',
                  },
                  {
                    label: 'Signatures à migrer',
                    value: all.filter((k) => k.usage === 'signature' && k.quantum_vulnerable).length,
                    hint: 'certificats et clés d’hôte',
                    icon: <PenLine />,
                    ratio:
                      all.filter((k) => k.usage === 'signature' && k.quantum_vulnerable).length / all.length,
                    tone: 'warn',
                  },
                  {
                    label: 'Faiblesses classiques',
                    value: all.filter((k) => !!k.classical_weakness).length,
                    hint: 'à corriger sans attendre',
                    icon: <TriangleAlert />,
                    ratio: all.filter((k) => !!k.classical_weakness).length / all.length,
                    tone: 'bad',
                  },
                ]}
                facets={[
                  {
                    label: 'Résistance',
                    value: (c) =>
                      c.quantum_vulnerable
                        ? 'Vulnérable'
                        : c.pqc_status === 'hybrid'
                          ? 'Hybride'
                          : c.pqc_status === 'pqc'
                            ? 'Post-quantique'
                            : 'Symétrique',
                  },
                  {
                    label: 'Usage',
                    value: (c) => c.usage,
                    text: (v) =>
                      ({
                        key_exchange: 'Échange de clés',
                        signature: 'Signature',
                        encryption: 'Chiffrement',
                        hash: 'Empreinte',
                      })[v] ?? v,
                  },
                  { label: 'Protocole', value: (c) => c.protocol, text: (v) => v.toUpperCase() },
                  { label: 'Cible', value: (c) => c.target },
                ]}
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
