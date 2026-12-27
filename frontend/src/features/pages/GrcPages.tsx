import {
  BadgeCheck,
  ClipboardCheck,
  Link2,
  Plus,
  ShieldAlert,
  TrendingUp,
  Flame,
  Gavel,
  ShieldCheck,
  Activity,
  CalendarClock,
  Unlink,
} from 'lucide-react';
import { useState } from 'react';
import { Insights } from '../../components/blocks/Insights';
import {
  DetailHero,
  Empty,
  Gauge,
  Gauges,
  Item,
  Items,
  Section,
  Spotlight,
  Steps,
} from '../../components/blocks/Detail';
import { Drawer } from '../../components/blocks/Drawer';
import { FormButton, options, range, type FieldSpec } from '../../components/blocks/FormDialog';
import { Button } from '../../components/ui/Button';
import { Select } from '../../components/ui/Form';
import { useToast } from '../../components/ui/Toast';
import { api } from '../../services/api';
import { useAuth } from '../auth/AuthContext';
import { DataTable, type Column } from '../../components/blocks/DataTable';
import { Async } from '../../components/ui/Async';
import { Badge, BandBadge, type Tone } from '../../components/ui/Badge';
import { Card, CardHeader } from '../../components/ui/Card';
import { PageHeader } from '../../components/ui/PageHeader';
import { ProgressBar } from '../../components/ui/States';
import { useApi } from '../../hooks/useApi';
import { formatDate } from '../../services/format';
import type { Mission, Risk } from '../../types/api';

const RISK_STATUS: Record<string, [string, Tone]> = {
  open: ['Ouvert', 'warning'],
  treated: ['Traité', 'accent'],
  accepted: ['Accepté', 'neutral'],
  closed: ['Clos', 'success'],
};

const SCALE = range(1, 5);
const TREATMENTS = options([
  ['mitigate', 'Réduire'],
  ['accept', 'Accepter'],
  ['transfer', 'Transférer'],
  ['avoid', 'Éviter'],
]);
const riskFields = (r?: Risk): FieldSpec[] => [
  { name: 'title', label: 'Intitulé', required: true, minLength: 3, initial: r?.title },
  { name: 'description', label: 'Description', type: 'textarea', initial: r?.description },
  {
    name: 'likelihood',
    label: 'Vraisemblance (1 à 5)',
    type: 'select',
    max: 5,
    required: true,
    options: SCALE,
    initial: r?.likelihood,
  },
  {
    name: 'impact',
    label: 'Impact (1 à 5)',
    type: 'select',
    max: 5,
    required: true,
    options: SCALE,
    initial: r?.impact,
  },
  {
    name: 'residual_likelihood',
    label: 'Vraisemblance résiduelle',
    type: 'select',
    max: 5,
    options: SCALE,
    initial: r?.residual_likelihood,
  },
  {
    name: 'residual_impact',
    label: 'Impact résiduel',
    type: 'select',
    max: 5,
    options: SCALE,
    initial: r?.residual_impact,
  },
  { name: 'treatment', label: 'Traitement', type: 'select', options: TREATMENTS, initial: r?.treatment },
  { name: 'review_date', label: 'Date de revue', type: 'date', initial: r?.review_date },
];

function RiskDetail({ risk, done }: { risk: Risk; done: () => Promise<void> }) {
  const { can } = useAuth();
  const toast = useToast();
  const links = useApi<Record<string, string | null>[]>(`/risks/${risk.id}/links`);
  const projection = useApi<{
    quantum_related: boolean;
    series: { year: number; projected_level: number }[];
  }>(`/risks/${risk.id}/projection`);
  const assets = useApi<{ id: string; name: string }[]>('/assets?limit=500');
  const services = useApi<{ id: string; name: string }[]>('/services');
  const controls = useApi<{ id: string; code: string; name: string }[]>('/controls');
  const names = new Map<string, string>([
    ...(assets.data ?? []).map((a): [string, string] => [a.id, `Actif : ${a.name}`]),
    ...(services.data ?? []).map((a): [string, string] => [a.id, `Service : ${a.name}`]),
    ...(controls.data ?? []).map((a): [string, string] => [a.id, `Contrôle : ${a.code} ${a.name}`]),
  ]);
  const [pick, setPick] = useState('');
  const fail = (e: Error) => toast.show('error', e.message);
  const series = projection.data?.series ?? [];
  const max = Math.max(1, ...series.map((p) => p.projected_level));
  return (
    <div className="space-y-5 text-sm">
      <DetailHero
        icon={<ShieldAlert aria-hidden />}
        badges={
          <>
            <Badge tone={RISK_STATUS[risk.status]?.[1] ?? 'neutral'}>
              {RISK_STATUS[risk.status]?.[0] ?? risk.status}
            </Badge>
            {risk.source === 'ai' && <Badge tone="primary">Brouillon IA</Badge>}
          </>
        }
        actions={
          <>
            {can('risk.write') && (
              <FormButton
                title="Modifier le risque"
                variant="secondary"
                fields={riskFields(risk)}
                submit={(b) => api.patch(`/risks/${risk.id}`, b)}
                onDone={done}
              >
                Modifier
              </FormButton>
            )}
            {can('risk.accept') && risk.status === 'open' && (
              <FormButton
                title="Accepter le risque"
                variant="secondary"
                intro="Décision humaine, tracée au journal."
                fields={[
                  { name: 'note', label: 'Justification', type: 'textarea', required: true, minLength: 5 },
                ]}
                submit={(b) => api.post(`/risks/${risk.id}/accept`, b)}
                success="Risque accepté."
                confirmLabel="Accepter"
                onDone={done}
              >
                Accepter
              </FormButton>
            )}
          </>
        }
      />
      <Spotlight
        ratio={risk.level / 25}
        value={risk.level}
        color={
          risk.level >= 15
            ? 'var(--qairos-sev-critical)'
            : risk.level >= 8
              ? 'var(--qairos-sev-high)'
              : 'var(--qairos-sev-low)'
        }
        kicker="Niveau de risque sur 25"
        title={`Risque ${risk.band}`}
      >
        {risk.description ?? 'Aucune description.'}
      </Spotlight>
      <Gauges>
        <Gauge label="Vraisemblance" ratio={risk.likelihood / 5} text={`${risk.likelihood} / 5`} />
        <Gauge label="Impact" ratio={risk.impact / 5} text={`${risk.impact} / 5`} />
        <Gauge
          label="Résiduel"
          ratio={(risk.residual_level ?? 0) / 25}
          text={risk.residual_level ?? 'Non évalué'}
        />
      </Gauges>
      <Section title="Éléments liés" icon={<Link2 />}>
        <Items>
          {(links.data ?? []).map((l) => {
            const target = l.asset_id ?? l.service_id ?? l.control_id ?? l.finding_id ?? '';
            return (
              <Item key={String(l.id)}>
                <span className="font-semibold text-fg">
                  {names.get(target) ?? `Vulnérabilité ${target.slice(0, 8)}`}
                </span>
                {can('risk.write') && (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() =>
                      void api.del(`/risks/${risk.id}/links/${l.id}`).then(() => links.reload(), fail)
                    }
                  >
                    Retirer
                  </Button>
                )}
              </Item>
            );
          })}
        </Items>
        {links.data?.length === 0 && (
          <Empty icon={<Link2 />}>Aucun lien : reliez un actif ou un contrôle.</Empty>
        )}
        {can('risk.write') && (
          <div className="mt-2 flex gap-2">
            <Select aria-label="Élément à lier" value={pick} onChange={(e) => setPick(e.target.value)}>
              <option value="">Choisir un élément…</option>
              {(assets.data ?? []).map((a) => (
                <option key={a.id} value={`asset_id:${a.id}`}>
                  Actif : {a.name}
                </option>
              ))}
              {(services.data ?? []).map((a) => (
                <option key={a.id} value={`service_id:${a.id}`}>
                  Service : {a.name}
                </option>
              ))}
              {(controls.data ?? []).map((a) => (
                <option key={a.id} value={`control_id:${a.id}`}>
                  Contrôle : {a.code} {a.name}
                </option>
              ))}
            </Select>
            <Button
              variant="primary"
              disabled={!pick}
              onClick={() => {
                const [key, id] = pick.split(':');
                setPick('');
                void api
                  .post(`/risks/${risk.id}/links`, { [key as string]: id })
                  .then(() => Promise.all([links.reload(), projection.reload()]), fail);
              }}
            >
              Lier
            </Button>
          </div>
        )}
      </Section>
      <Section title="Risque projeté sur 10 ans" icon={<TrendingUp />}>
        {projection.data && !projection.data.quantum_related ? (
          <p className="text-fg-muted">Aucun actif vulnérable au quantique lié : pas d’effet quantique.</p>
        ) : (
          <div className="mt-2 flex h-28 items-end gap-1">
            {series.map((p) => (
              <div
                key={p.year}
                className="flex flex-1 flex-col items-center gap-1"
                title={`${p.projected_level}`}
              >
                <div
                  className="w-full rounded-t-md bg-[linear-gradient(180deg,#159A91,#173B70)]"
                  style={{ height: `${(p.projected_level / max) * 90}px` }}
                />
                <span className="text-[10px] text-fg-subtle">{p.year}</span>
              </div>
            ))}
          </div>
        )}
      </Section>
    </div>
  );
}

export function RisksPage() {
  const state = useApi<Risk[]>('/risks');
  const { can } = useAuth();
  const [open, setOpen] = useState<string | null>(null);
  const selected = state.data?.find((r) => r.id === open);
  const columns: Column<Risk>[] = [
    {
      key: 'title',
      header: 'Risque',
      sort: (a, b) => a.title.localeCompare(b.title),
      render: (r) => <span className="font-semibold text-fg">{r.title}</span>,
    },
    {
      key: 'level',
      header: 'Niveau',
      sort: (a, b) => a.level - b.level,
      render: (r) => (
        <div className="flex items-center gap-2">
          <BandBadge band={r.band} />
          <span className="text-xs text-fg-subtle">
            {r.likelihood}×{r.impact} = {r.level}
          </span>
        </div>
      ),
    },
    {
      key: 'res',
      header: 'Résiduel',
      sort: (a, b) => (a.residual_level ?? 0) - (b.residual_level ?? 0),
      render: (r) =>
        r.residual_level == null ? (
          <span className="text-fg-subtle">—</span>
        ) : (
          <div className="flex items-center gap-2">
            <BandBadge band={r.residual_band} />
            <span className="text-xs text-fg-subtle">{r.residual_level}</span>
          </div>
        ),
    },
    {
      key: 'status',
      header: 'Statut',
      sort: (a, b) => a.status.localeCompare(b.status),
      render: (r) => {
        const [l, t] = RISK_STATUS[r.status] ?? [r.status, 'neutral' as Tone];
        return (
          <Badge tone={t} dot>
            {l}
          </Badge>
        );
      },
    },
    {
      key: 'src',
      header: 'Origine',
      render: (r) => (r.source === 'ai' ? <Badge tone="primary">Brouillon IA</Badge> : 'Humain'),
    },
    {
      key: 'rev',
      header: 'Revue',
      sort: (a, b) => (a.review_date ?? '').localeCompare(b.review_date ?? ''),
      render: (r) => (r.review_date ? new Date(r.review_date).toLocaleDateString('fr-FR') : '—'),
    },
  ];
  return (
    <>
      <PageHeader
        icon={<ShieldAlert className="size-7" />}
        title="Gestion des risques"
        description="Concentrez vos efforts sur les risques qui comptent, et gardez la main sur chaque décision."
        live
        actions={
          can('risk.write') && (
            <FormButton
              title="Nouveau risque"
              icon={<Plus className="size-4" />}
              fields={riskFields()}
              submit={(b) => api.post('/risks', b)}
              onDone={() => state.reload()}
            >
              Nouveau risque
            </FormButton>
          )
        }
      />
      <Async state={state}>
        {(rows) => (
          <div className="space-y-6">
            <Card>
              <DataTable
                rows={rows}
                columns={columns}
                label="Risques"
                insights={(all) => [
                  {
                    label: 'Hors appétence',
                    value: all.filter((r) => r.status === 'open' && r.level >= 15).length,
                    hint: 'niveau 15 ou plus, encore ouverts',
                    icon: <Flame />,
                    ratio: all.filter((r) => r.status === 'open' && r.level >= 15).length / all.length,
                    tone: 'bad',
                  },
                  {
                    label: 'Décisions attendues',
                    value: all.filter((r) => r.status === 'open').length,
                    hint: 'risques à traiter ou accepter',
                    icon: <Gavel />,
                    ratio: all.filter((r) => r.status === 'open').length / all.length,
                    tone: 'warn',
                  },
                  {
                    label: 'Sous contrôle',
                    value: all.filter((r) => r.status !== 'open').length,
                    hint: 'traités, acceptés ou clos',
                    icon: <ShieldCheck />,
                    ratio: all.filter((r) => r.status !== 'open').length / all.length,
                    tone: 'good',
                  },
                  {
                    label: 'Exposition moyenne',
                    value: (all.reduce((t, r) => t + r.level, 0) / all.length).toFixed(1).replace('.', ','),
                    hint: 'niveau moyen sur 25',
                    icon: <Activity />,
                    ratio: all.reduce((t, r) => t + r.level, 0) / all.length / 25,
                  },
                ]}
                facets={[
                  { label: 'Niveau', value: (r) => r.band },
                  { label: 'Statut', value: (r) => r.status, text: (v) => RISK_STATUS[v]?.[0] ?? v },
                ]}
                onRowClick={(r) => setOpen(r.id)}
                selectedId={open}
                getId={(r) => r.id}
                searchText={(r) => `${r.title} ${r.status} ${r.band}`}
                searchPlaceholder="Rechercher un risque…"
                empty="Aucun risque enregistré."
              />
            </Card>
          </div>
        )}
      </Async>
      <Drawer open={!!selected} title={selected?.title} onClose={() => setOpen(null)} width="max-w-xl">
        {selected && <RiskDetail key={selected.id} risk={selected} done={state.reload} />}
      </Drawer>
    </>
  );
}

interface FrameworkSummary {
  framework_id: string;
  code: string;
  name: string;
  version: string | null;
  requirements_total: number;
  not_applicable: number;
  applicable: number;
  unverified_sources: number;
  counts: {
    compliant: number;
    partial: number;
    non_compliant: number;
    not_assessed: number;
    not_covered: number;
  };
  compliance_rate: number | null;
  coverage_rate: number | null;
}
const pctOf = (v: number | null) => (v === null ? '—' : `${Math.round(v * 100)} %`);

const ASSESSMENT = options([
  ['compliant', 'Conforme'],
  ['partial', 'Partiel'],
  ['non_compliant', 'Non conforme'],
  ['not_assessed', 'Non évalué'],
]);
interface Control {
  id: string;
  code: string;
  name: string;
  status: string;
}
interface Requirement {
  id: string;
  ref: string;
  title: string;
  source_verified: boolean;
}

function Requirements({ framework, done }: { framework: FrameworkSummary; done: () => Promise<void> }) {
  const { can } = useAuth();
  const reqs = useApi<Requirement[]>(`/frameworks/${framework.framework_id}/requirements`);
  const controls = useApi<Control[]>('/controls');
  const [query, setQuery] = useState('');
  const q = query.toLowerCase();
  const shown = (reqs.data ?? []).filter((r) => `${r.ref} ${r.title}`.toLowerCase().includes(q));
  return (
    <div className="space-y-3 text-sm">
      <Spotlight
        ratio={framework.compliance_rate ?? 0}
        value={framework.compliance_rate === null ? '—' : `${Math.round(framework.compliance_rate * 100)} %`}
        kicker={`${framework.code}${framework.version ? ` · ${framework.version}` : ''}`}
        title="Niveau de conformité"
      >
        {framework.counts.compliant} conforme(s), {framework.counts.partial} partielle(s),{' '}
        {framework.counts.non_compliant} non conforme(s)
      </Spotlight>
      <Gauges>
        <Gauge label="Exigences" ratio={1} text={framework.requirements_total} />
        <Gauge
          label="Couverture"
          ratio={framework.coverage_rate ?? 0}
          text={framework.coverage_rate === null ? '—' : `${Math.round(framework.coverage_rate * 100)} %`}
        />
        <Gauge
          label="Sans contrôle"
          ratio={framework.counts.not_covered / (framework.requirements_total || 1)}
          text={framework.counts.not_covered}
        />
      </Gauges>
      <input
        aria-label="Rechercher une exigence"
        placeholder="Rechercher une exigence…"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        className="h-9 w-full rounded-[var(--radius-control)] border border-line bg-canvas/60 px-3 text-sm text-fg"
      />
      <ul className="space-y-2">
        {shown.slice(0, 40).map((r) => (
          <li key={r.id} className="space-y-2 rounded-xl border border-line bg-surface px-3 py-2">
            <p className="text-fg">
              <span className="font-mono text-xs text-fg-subtle">{r.ref}</span> {r.title}
              {!r.source_verified && <Badge tone="warning">à vérifier</Badge>}
            </p>
            {can('compliance.write') && (
              <div className="flex flex-wrap gap-2">
                <FormButton
                  title={`Couvrir ${r.ref} par un contrôle`}
                  variant="secondary"
                  size="sm"
                  fields={[
                    {
                      name: 'control_id',
                      label: 'Contrôle',
                      type: 'select',
                      required: true,
                      options: (controls.data ?? []).map((c) => ({
                        value: c.id,
                        label: `${c.code} — ${c.name}`,
                      })),
                    },
                  ]}
                  submit={(b) =>
                    api.post('/mappings', { ...(b as Record<string, unknown>), requirement_id: r.id })
                  }
                  onDone={done}
                >
                  Lier un contrôle
                </FormButton>
                <FormButton
                  title={`Applicabilité de ${r.ref}`}
                  variant="ghost"
                  size="sm"
                  fields={[
                    {
                      name: 'applicable',
                      label: 'Applicable à l’organisation',
                      type: 'checkbox',
                      initial: true,
                    },
                    { name: 'justification', label: 'Justification', type: 'textarea' },
                  ]}
                  submit={(b) => api.put(`/requirements/${r.id}/applicability`, b)}
                  onDone={done}
                >
                  Applicabilité
                </FormButton>
              </div>
            )}
          </li>
        ))}
      </ul>
      {shown.length > 40 && (
        <p className="text-fg-subtle">{shown.length - 40} autre(s) : affinez la recherche.</p>
      )}
    </div>
  );
}

function Controls({ done }: { done: () => Promise<void> }) {
  const { can } = useAuth();
  const controls = useApi<Control[]>('/controls');
  const reload = async () => {
    await controls.reload();
    await done();
  };
  return (
    <Card className="mt-6">
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
        <h2 className="font-semibold text-fg">Contrôles de l’organisation</h2>
        {can('compliance.write') && (
          <FormButton
            title="Nouveau contrôle"
            fields={[
              { name: 'code', label: 'Code', required: true },
              { name: 'name', label: 'Intitulé', required: true, minLength: 3 },
              { name: 'description', label: 'Description', type: 'textarea' },
            ]}
            submit={(b) => api.post('/controls', b)}
            onDone={reload}
          >
            Nouveau contrôle
          </FormButton>
        )}
      </div>
      <ul className="divide-y divide-line px-4 pb-3 text-sm">
        {(controls.data ?? []).map((c) => (
          <li key={c.id} className="flex flex-wrap items-center gap-3 py-2">
            <span className="font-mono text-xs text-fg-subtle">{c.code}</span>
            <span className="text-fg">{c.name}</span>
            <span className="ml-auto text-fg-muted">
              {ASSESSMENT.find((a) => a.value === c.status)?.label ?? c.status}
            </span>
            {can('compliance.write') && (
              <FormButton
                title={`Évaluer ${c.code}`}
                variant="secondary"
                size="sm"
                fields={[
                  {
                    name: 'status',
                    label: 'Résultat',
                    type: 'select',
                    required: true,
                    options: ASSESSMENT,
                    initial: c.status,
                  },
                  { name: 'notes', label: 'Notes', type: 'textarea' },
                ]}
                submit={(b) => api.put(`/controls/${c.id}/assessment`, b)}
                onDone={reload}
              >
                Évaluer
              </FormButton>
            )}
          </li>
        ))}
        {controls.data?.length === 0 && <li className="py-3 text-fg-muted">Aucun contrôle.</li>}
      </ul>
    </Card>
  );
}

const average = (values: (number | null)[]) =>
  values.reduce<number>((t, v) => t + (v ?? 0), 0) / (values.length || 1);
const sum = (values: number[]) => values.reduce((t, v) => t + v, 0);

const complianceInsights = (rows: FrameworkSummary[]) => {
  const total = sum(rows.map((f) => f.requirements_total)) || 1;
  const uncovered = sum(rows.map((f) => f.counts.not_covered));
  const gaps = sum(rows.map((f) => f.counts.non_compliant + f.counts.partial));
  return [
    {
      label: 'Conformité moyenne',
      value: `${Math.round(average(rows.map((f) => f.compliance_rate)) * 100)} %`,
      hint: `sur ${rows.length} référentiel(s)`,
      icon: <BadgeCheck />,
      ratio: average(rows.map((f) => f.compliance_rate)),
      tone: 'good' as const,
    },
    {
      label: 'Écarts à combler',
      value: gaps,
      hint: 'exigences partielles ou non conformes',
      icon: <Flame />,
      ratio: gaps / total,
      tone: 'bad' as const,
    },
    {
      label: 'Sans contrôle',
      value: uncovered,
      hint: `sur ${total} exigences`,
      icon: <Unlink />,
      ratio: uncovered / total,
      tone: 'warn' as const,
    },
  ];
};

export function CompliancePage() {
  const state = useApi<FrameworkSummary[]>('/compliance/summary');
  const [open, setOpen] = useState<string | null>(null);
  const selected = state.data?.find((f) => f.framework_id === open);
  return (
    <>
      <PageHeader
        icon={<BadgeCheck className="size-7" />}
        title="Conformité"
        description="ISO 27001, NIST CSF, lois 05-20 et 09-08 : voyez vos écarts avant l’auditeur."
        live
      />
      <Async state={state}>
        {(rows) =>
          rows.length === 0 ? (
            <Card>
              <p className="px-6 py-12 text-center text-sm text-fg-muted">
                Aucun référentiel importé pour cette organisation.
              </p>
            </Card>
          ) : (
            <div className="grid gap-4 lg:grid-cols-2">
              <div className="lg:col-span-2">
                <Insights items={complianceInsights(rows)} />
              </div>
              {rows.map((f) => (
                <Card key={f.framework_id}>
                  <CardHeader
                    title={f.name}
                    subtitle={`${f.code}${f.version ? ` · ${f.version}` : ''} · ${f.applicable} exigence(s) applicable(s) sur ${f.requirements_total}`}
                    actions={
                      f.unverified_sources > 0 ? (
                        <Badge tone="warning" title="Intitulés non encore confrontés au texte officiel">
                          {f.unverified_sources} source(s) non vérifiée(s)
                        </Badge>
                      ) : (
                        <Badge tone="success" dot>
                          Sources vérifiées
                        </Badge>
                      )
                    }
                  />
                  <div className="space-y-4 px-5 py-4">
                    <Button size="sm" onClick={() => setOpen(f.framework_id)}>
                      Voir les exigences
                    </Button>
                    <div>
                      <div className="mb-1 flex justify-between text-xs">
                        <span className="text-fg-muted">Conformité</span>
                        <span className="font-semibold text-fg">{pctOf(f.compliance_rate)}</span>
                      </div>
                      <ProgressBar value={(f.compliance_rate ?? 0) * 100} tone="success" />
                    </div>
                    <div>
                      <div className="mb-1 flex justify-between text-xs">
                        <span className="text-fg-muted">Couverture par des contrôles</span>
                        <span className="font-semibold text-fg">{pctOf(f.coverage_rate)}</span>
                      </div>
                      <ProgressBar value={(f.coverage_rate ?? 0) * 100} />
                    </div>
                    <div className="flex flex-wrap gap-2 pt-1">
                      <Badge tone="success" dot>
                        {f.counts.compliant} conformes
                      </Badge>
                      <Badge tone="warning" dot>
                        {f.counts.partial} partielles
                      </Badge>
                      <Badge tone="critical" dot>
                        {f.counts.non_compliant} non conformes
                      </Badge>
                      <Badge tone="neutral">{f.counts.not_assessed} non évaluées</Badge>
                      <Badge tone="neutral">{f.counts.not_covered} sans contrôle</Badge>
                    </div>
                  </div>
                </Card>
              ))}
            </div>
          )
        }
      </Async>
      <Controls done={state.reload} />
      <Drawer open={!!selected} title={selected?.name} onClose={() => setOpen(null)} width="max-w-2xl">
        {selected && <Requirements key={selected.framework_id} framework={selected} done={state.reload} />}
      </Drawer>
    </>
  );
}

const MISSION_STATUS: Record<string, [string, Tone]> = {
  draft: ['À démarrer', 'neutral'],
  in_progress: ['En cours', 'accent'],
  completed: ['Terminée', 'success'],
  closed: ['Clôturée', 'success'],
  cancelled: ['Annulée', 'neutral'],
};
const RESULTS = options([
  ['pending', 'En attente'],
  ['pass', 'Réussi'],
  ['fail', 'Échec'],
  ['na', 'Non applicable'],
]);
const SEVERITY = options([
  ['low', 'Faible'],
  ['medium', 'Moyenne'],
  ['high', 'Élevée'],
  ['critical', 'Critique'],
]);

function MissionDetail({ mission, done }: { mission: Mission; done: () => Promise<void> }) {
  const { can } = useAuth();
  const toast = useToast();
  const base = `/audits/${mission.id}`;
  const tests = useApi<{ id: string; criterion: string; result: string }[]>(`${base}/tests`);
  const findings = useApi<{ id: string; title: string; severity: string }[]>(`${base}/findings`);
  const editable = can('audit.write') && mission.status === 'in_progress';
  const rated = (tests.data ?? []).filter((t) => t.result !== 'pending').length;
  const move = (step: 'start' | 'complete') =>
    void api.post(`${base}/${step}`).then(done, (e: Error) => toast.show('error', e.message));
  return (
    <div className="space-y-5 text-sm">
      <DetailHero
        icon={<ClipboardCheck aria-hidden />}
        badges={
          <>
            <Badge tone={MISSION_STATUS[mission.status]?.[1] ?? 'neutral'}>
              {MISSION_STATUS[mission.status]?.[0] ?? mission.status}
            </Badge>
            <Badge tone="accent">{mission.campaign}</Badge>
          </>
        }
        actions={
          <>
            {can('audit.write') && mission.status === 'draft' && (
              <Button variant="primary" onClick={() => move('start')}>
                Démarrer la mission
              </Button>
            )}
            {editable && (
              <Button variant="secondary" onClick={() => move('complete')}>
                Terminer la mission
              </Button>
            )}
          </>
        }
      />
      <Steps
        labels={['À démarrer', 'En cours', 'Terminée']}
        current={mission.status === 'draft' ? 0 : mission.status === 'in_progress' ? 1 : 3}
      />
      <Gauges>
        <Gauge label="Tests" ratio={(tests.data?.length ?? 0) / 4} text={tests.data?.length ?? '—'} />
        <Gauge
          label="Tests notés"
          ratio={rated / (tests.data?.length || 1)}
          text={`${rated} / ${tests.data?.length ?? 0}`}
        />
        <Gauge
          label="Constats"
          ratio={(findings.data?.length ?? 0) / 4}
          text={findings.data?.length ?? '—'}
        />
      </Gauges>
      <div>
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-fg">Tests</h3>
          {editable && (
            <FormButton
              title="Nouveau test"
              size="sm"
              variant="secondary"
              fields={[
                { name: 'criterion', label: 'Critère', type: 'textarea', required: true, minLength: 3 },
              ]}
              submit={(b) => api.post(`${base}/tests`, b)}
              onDone={() => tests.reload()}
            >
              Ajouter
            </FormButton>
          )}
        </div>
        <ul className="mt-2 space-y-1.5">
          {(tests.data ?? []).map((t) => (
            <li
              key={t.id}
              className="flex items-center gap-3 rounded-xl border border-line bg-surface px-3 py-2"
            >
              <span className="flex-1 text-fg">{t.criterion}</span>
              <span className="text-fg-muted">{RESULTS.find((r) => r.value === t.result)?.label}</span>
              {editable && (
                <FormButton
                  title="Résultat du test"
                  size="sm"
                  variant="ghost"
                  fields={[
                    {
                      name: 'result',
                      label: 'Résultat',
                      type: 'select',
                      required: true,
                      options: RESULTS,
                      initial: t.result,
                    },
                    { name: 'notes', label: 'Notes', type: 'textarea' },
                  ]}
                  submit={(b) => api.patch(`${base}/tests/${t.id}`, b)}
                  onDone={() => tests.reload()}
                >
                  Noter
                </FormButton>
              )}
            </li>
          ))}
          {tests.data?.length === 0 && <li className="py-1.5 text-fg-muted">Aucun test.</li>}
        </ul>
      </div>
      <div>
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-fg">Constats</h3>
          {editable && (
            <FormButton
              title="Nouveau constat"
              size="sm"
              variant="secondary"
              fields={[
                { name: 'title', label: 'Intitulé', required: true, minLength: 3 },
                { name: 'severity', label: 'Gravité', type: 'select', required: true, options: SEVERITY },
                { name: 'description', label: 'Description', type: 'textarea' },
              ]}
              submit={(b) => api.post(`${base}/findings`, b)}
              onDone={() => findings.reload()}
            >
              Ajouter
            </FormButton>
          )}
        </div>
        <ul className="mt-2 space-y-1.5">
          {(findings.data ?? []).map((f) => (
            <li
              key={f.id}
              className="flex items-center gap-3 rounded-xl border border-line bg-surface px-3 py-2"
            >
              <span className="flex-1 text-fg">{f.title}</span>
              <span className="text-fg-muted">{SEVERITY.find((v) => v.value === f.severity)?.label}</span>
              {can('audit.write') && (
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() =>
                    void api.post(`${base}/findings/${f.id}/remediation`).then(
                      () => toast.show('success', 'Action corrective créée.'),
                      (e: Error) => toast.show('error', e.message),
                    )
                  }
                >
                  Créer l’action
                </Button>
              )}
            </li>
          ))}
          {findings.data?.length === 0 && <li className="py-1.5 text-fg-muted">Aucun constat.</li>}
        </ul>
      </div>
    </div>
  );
}

export function AuditsPage() {
  const state = useApi<Mission[]>('/audits');
  const { can } = useAuth();
  const [open, setOpen] = useState<string | null>(null);
  const selected = state.data?.find((m) => m.id === open);
  const columns: Column<Mission>[] = [
    {
      key: 'name',
      header: 'Mission',
      sort: (a, b) => a.name.localeCompare(b.name),
      render: (m) => <span className="font-semibold text-fg">{m.name}</span>,
    },
    {
      key: 'tpl',
      header: 'Modèle',
      render: (m) =>
        m.template === 'pqc_readiness' ? (
          <Badge tone="primary">Préparation PQC</Badge>
        ) : (
          <Badge tone="neutral">Standard</Badge>
        ),
    },
    { key: 'camp', header: 'Campagne', render: (m) => m.campaign },
    {
      key: 'st',
      header: 'Statut',
      sort: (a, b) => a.status.localeCompare(b.status),
      render: (m) => {
        const [l, t] = MISSION_STATUS[m.status] ?? [m.status, 'neutral' as Tone];
        return (
          <Badge tone={t} dot>
            {l}
          </Badge>
        );
      },
    },
    { key: 'done', header: 'Terminée le', render: (m) => formatDate(m.completed_at) },
  ];
  return (
    <>
      <PageHeader
        icon={<ClipboardCheck className="size-7" />}
        title="Audits"
        description="Menez des audits fluides : missions, tests et constats réunis au même endroit."
        live
        actions={
          can('audit.write') && (
            <FormButton
              title="Nouvelle mission d’audit"
              icon={<Plus className="size-4" />}
              fields={[
                { name: 'name', label: 'Nom', required: true, minLength: 3 },
                {
                  name: 'template',
                  label: 'Modèle',
                  type: 'select',
                  required: true,
                  initial: 'standard',
                  options: options([
                    ['standard', 'Standard'],
                    ['pqc_readiness', 'Préparation PQC'],
                  ]),
                },
                { name: 'campaign', label: 'Campagne', required: true, initial: 'initial' },
                { name: 'scope_note', label: 'Périmètre audité', type: 'textarea' },
              ]}
              submit={(b) => api.post('/audits', b)}
              onDone={() => state.reload()}
            >
              Nouvelle mission
            </FormButton>
          )
        }
      />
      <Async state={state}>
        {(rows) => (
          <Card>
            <DataTable
              rows={rows}
              columns={columns}
              label="Missions d’audit"
              insights={(all) => [
                {
                  label: 'Missions en cours',
                  value: all.filter((m) => m.status === 'in_progress').length,
                  hint: 'sur le terrain',
                  icon: <ClipboardCheck />,
                  ratio: all.filter((m) => m.status === 'in_progress').length / all.length,
                },
                {
                  label: 'À lancer',
                  value: all.filter((m) => m.status === 'draft').length,
                  hint: 'missions préparées',
                  icon: <CalendarClock />,
                  ratio: all.filter((m) => m.status === 'draft').length / all.length,
                  tone: 'warn',
                },
                {
                  label: 'Taux d’achèvement',
                  value: `${Math.round((all.filter((m) => m.status === 'completed' || m.status === 'closed').length / all.length) * 100)} %`,
                  hint: 'missions terminées',
                  icon: <ShieldCheck />,
                  ratio:
                    all.filter((m) => m.status === 'completed' || m.status === 'closed').length / all.length,
                  tone: 'good',
                },
              ]}
              facets={[
                { label: 'Statut', value: (m) => m.status, text: (v) => MISSION_STATUS[v]?.[0] ?? v },
                { label: 'Campagne', value: (m) => m.campaign },
              ]}
              onRowClick={(m) => setOpen(m.id)}
              selectedId={open}
              getId={(m) => m.id}
              searchText={(m) => `${m.name} ${m.campaign} ${m.status}`}
              searchPlaceholder="Rechercher une mission…"
              empty="Aucune mission d’audit."
            />
          </Card>
        )}
      </Async>
      <Drawer open={!!selected} title={selected?.name} onClose={() => setOpen(null)} width="max-w-2xl">
        {selected && <MissionDetail key={selected.id} mission={selected} done={state.reload} />}
      </Drawer>
    </>
  );
}
