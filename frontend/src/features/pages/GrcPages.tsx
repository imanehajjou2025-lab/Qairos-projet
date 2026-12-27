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
  ShieldQuestion,
  ShieldX,
  Sparkles,
  SlidersHorizontal,
} from 'lucide-react';
import { useState } from 'react';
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
import { ComplianceSeals, type FrameworkSummary } from '../../components/blocks/ComplianceSeals';
import { Drawer } from '../../components/blocks/Drawer';
import { FormButton, options, range, type FieldSpec } from '../../components/blocks/FormDialog';
import { Button } from '../../components/ui/Button';
import { Select } from '../../components/ui/Form';
import { useToast } from '../../components/ui/Toast';
import { api, ApiError } from '../../services/api';
import { useAuth } from '../auth/AuthContext';
import { DataTable, type Column } from '../../components/blocks/DataTable';
import { Async } from '../../components/ui/Async';
import { Badge, BandBadge, type Tone } from '../../components/ui/Badge';
import { Card } from '../../components/ui/Card';
import { PageHeader } from '../../components/ui/PageHeader';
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
            {risk.source === 'ai' && <Badge tone="primary">QAIROS IA</Badge>}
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
                intro="Votre arbitrage, signé et tracé au journal."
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
      render: (r) => (r.source === 'ai' ? <Badge tone="primary">QAIROS IA</Badge> : 'Expert métier'),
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
  const toast = useToast();
  const reqs = useApi<Requirement[]>(`/frameworks/${framework.framework_id}/requirements`);
  const controls = useApi<Control[]>('/controls');
  const mappings = useApi<{ control_id: string; requirement_id: string }[]>('/mappings');
  const [query, setQuery] = useState('');
  const [view, setView] = useState<'todo' | 'done' | 'all'>('todo');
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [target, setTarget] = useState('');
  const [busy, setBusy] = useState(false);

  const all = [...(reqs.data ?? [])].sort((a, b) => a.ref.localeCompare(b.ref, 'fr', { numeric: true }));
  const links = new Map<string, Control[]>();
  for (const m of mappings.data ?? []) {
    const control = controls.data?.find((x) => x.id === m.control_id);
    if (control) links.set(m.requirement_id, [...(links.get(m.requirement_id) ?? []), control]);
  }
  const protectedOnes = all.filter((r) => links.has(r.id));
  const tabs = [
    ['todo', 'À protéger', all.length - protectedOnes.length],
    ['done', 'Protégées', protectedOnes.length],
    ['all', 'Toutes', all.length],
  ] as const;
  const q = query.trim().toLowerCase();
  const shown = all.filter(
    (r) =>
      (view === 'all' || links.has(r.id) === (view === 'done')) &&
      (!q || `${r.ref} ${r.title}`.toLowerCase().includes(q)),
  );
  const editable = can('compliance.write');
  const open = shown.filter((r) => !links.has(r.id));
  const toggle = (id: string) =>
    setPicked((set) => {
      const next = new Set(set);
      if (!next.delete(id)) next.add(id);
      return next;
    });

  const protect = async () => {
    setBusy(true);
    let linked = 0;
    try {
      for (const requirement_id of picked) {
        await api.post('/mappings', { control_id: target, requirement_id });
        linked += 1;
      }
      setPicked(new Set());
      toast.show('success', `${linked} exigence(s) protégée(s).`);
    } catch (e) {
      toast.show('error', e instanceof ApiError ? e.detail : String(e));
    } finally {
      await mappings.reload();
      await done();
      setBusy(false);
    }
  };

  return (
    <div className="space-y-3 text-sm">
      <div>
        <div className="mb-1 flex justify-between text-xs text-fg-muted">
          <span>Exigences protégées</span>
          <strong className="text-fg">
            {protectedOnes.length} / {all.length}
          </strong>
        </div>
        <span className="block h-2 overflow-hidden rounded-full bg-surface-3">
          <span
            className="block h-full rounded-full bg-[image:var(--qairos-action)] transition-all"
            style={{ width: `${(protectedOnes.length / (all.length || 1)) * 100}%` }}
          />
        </span>
      </div>
      <div className="flex gap-1 rounded-full bg-surface-2 p-1" role="group" aria-label="Filtre">
        {tabs.map(([id, label, count]) => (
          <button
            key={id}
            type="button"
            aria-pressed={view === id}
            onClick={() => setView(id)}
            className={`flex-1 rounded-full py-1.5 text-xs font-bold transition ${view === id ? 'bg-surface text-fg shadow' : 'text-fg-muted hover:text-fg'}`}
          >
            {label} · {count}
          </button>
        ))}
      </div>
      <input
        aria-label="Rechercher une exigence"
        placeholder="Rechercher un numéro ou un mot…"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        className="h-10 w-full rounded-full border border-line bg-canvas/60 px-4 text-sm text-fg"
      />
      {editable && open.length > 0 && (
        <label className="flex items-center gap-2 px-3 text-xs font-semibold text-fg-muted">
          <input
            type="checkbox"
            checked={open.every((r) => picked.has(r.id))}
            onChange={(e) => setPicked(new Set(e.target.checked ? open.map((r) => r.id) : []))}
          />
          Tout cocher ({open.length})
        </label>
      )}
      <ul className="space-y-1.5">
        {shown.map((r) => {
          const held = links.get(r.id);
          return (
            <li key={r.id} className="flex items-stretch gap-1">
              <label
                className={`flex min-w-0 flex-1 items-start gap-3 rounded-2xl border px-3 py-2.5 transition ${picked.has(r.id) ? 'border-accent bg-accent/10' : 'border-line bg-surface'} ${editable && !held ? 'cursor-pointer hover:border-accent/60' : ''}`}
              >
                {held ? (
                  <ShieldCheck className="mt-0.5 size-4 shrink-0 text-success" aria-label="Protégée" />
                ) : (
                  editable && (
                    <input
                      type="checkbox"
                      className="mt-1 shrink-0"
                      checked={picked.has(r.id)}
                      onChange={() => toggle(r.id)}
                    />
                  )
                )}
                <span className="min-w-0 flex-1">
                  <span className="text-fg">
                    <strong className="mr-2 font-mono text-xs text-accent">{r.ref}</strong>
                    {r.title}
                  </span>
                  {held && (
                    <span className="mt-1 flex flex-wrap gap-1">
                      {held.map((x) => (
                        <span
                          key={x.id}
                          className="rounded-full bg-success/15 px-2 py-0.5 text-[11px] font-semibold text-fg"
                        >
                          {x.code} · {x.name}
                        </span>
                      ))}
                    </span>
                  )}
                  {!r.source_verified && <Badge tone="warning">à vérifier</Badge>}
                </span>
              </label>
              {editable && (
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
                  submit={(body) => api.put(`/requirements/${r.id}/applicability`, body)}
                  onDone={done}
                >
                  <SlidersHorizontal className="size-4" aria-label={`Applicabilité de ${r.ref}`} />
                </FormButton>
              )}
            </li>
          );
        })}
        {reqs.data && shown.length === 0 && (
          <li className="py-6 text-center text-fg-muted">
            {view === 'done' && !q
              ? 'Rien n’est encore protégé : commencez par « À protéger ».'
              : 'Aucune exigence trouvée.'}
          </li>
        )}
      </ul>
      {picked.size > 0 && (
        <div className="sticky bottom-0 -mx-1 flex flex-wrap items-center gap-2 rounded-2xl bg-[linear-gradient(115deg,#14254f,#127a78)] p-3 text-white shadow-xl">
          <strong className="text-sm">{picked.size} choisie(s)</strong>
          {controls.data?.length ? (
            <>
              <Select
                aria-label="Rempart qui les protège"
                value={target}
                onChange={(e) => setTarget(e.target.value)}
                className="min-w-40 flex-1"
              >
                <option value="">Choisir un rempart…</option>
                {controls.data.map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.code} — {x.name}
                  </option>
                ))}
              </Select>
              <Button variant="primary" loading={busy} disabled={!target} onClick={() => void protect()}>
                Protéger
              </Button>
            </>
          ) : (
            <span className="text-xs">Créez d’abord un rempart dans l’onglet « Remparts ».</span>
          )}
        </div>
      )}
    </div>
  );
}

const RAMPART: Record<string, [string, typeof ShieldCheck]> = {
  compliant: ['var(--qairos-success)', ShieldCheck],
  partial: ['#D99A32', ShieldAlert],
  non_compliant: ['#D94B50', ShieldX],
};

/** Mesures courantes proposées en un clic : elles ne sont créées que si on les choisit. */
const IDEAS = [
  ['SEC-ACC', 'Authentification forte des accès sensibles'],
  ['SEC-SAV', 'Sauvegardes chiffrées et restauration testée'],
  ['SEC-TLS', 'Chiffrement des flux avec TLS à jour'],
  ['SEC-VUL', 'Correction des vulnérabilités dans les délais'],
  ['SEC-LOG', 'Journalisation et surveillance des événements'],
  ['SEC-PQC', 'Inventaire cryptographique et migration post-quantique'],
] as const;

function Controls({ done }: { done: () => Promise<void> }) {
  const { can } = useAuth();
  const toast = useToast();
  const controls = useApi<Control[]>('/controls');
  const mappings = useApi<{ control_id: string }[]>('/mappings');
  const reload = async () => {
    await Promise.all([controls.reload(), mappings.reload()]);
    await done();
  };
  const list = controls.data ?? [];
  const covered = (id: string) => (mappings.data ?? []).filter((m) => m.control_id === id).length;
  const adopt = async (code: string, name: string) => {
    try {
      await api.post('/controls', { code, name });
      toast.show('success', `Rempart ${code} ajouté.`);
      await reload();
    } catch (e) {
      toast.show('error', e instanceof ApiError ? e.detail : String(e));
    }
  };
  const ideas = IDEAS.filter(([code, name]) => !list.some((x) => x.code === code || x.name === name));
  return (
    <div className="space-y-4">
      <ul className="fx-stagger grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {list.map((control) => {
          const [color, Icon] = RAMPART[control.status] ?? ['#8A99B0', ShieldQuestion];
          const count = covered(control.id);
          return (
            <li
              key={control.id}
              className="relative flex flex-col gap-3 overflow-hidden rounded-3xl border border-line bg-surface p-4 shadow-[var(--shadow-card)]"
            >
              <Icon
                className="pointer-events-none absolute -top-4 -right-4 size-28 opacity-10"
                style={{ color }}
                aria-hidden
              />
              <span className="flex items-center gap-3">
                <span
                  className="flex size-11 items-center justify-center rounded-2xl"
                  style={{ background: `color-mix(in srgb, ${color} 18%, transparent)`, color }}
                >
                  <Icon className="size-6" aria-hidden />
                </span>
                <span>
                  <span className="block font-mono text-[11px] text-fg-subtle">{control.code}</span>
                  <span className="text-xs font-bold" style={{ color }}>
                    {ASSESSMENT.find((x) => x.value === control.status)?.label ?? 'À évaluer'}
                  </span>
                </span>
              </span>
              <span className="font-semibold text-fg">{control.name}</span>
              <span className="mt-auto flex items-center justify-between gap-2 text-xs text-fg-muted">
                {count ? `Protège ${count} exigence(s)` : 'Pas encore relié à une exigence'}
                {can('compliance.write') && (
                  <FormButton
                    title={`Évaluer ${control.code}`}
                    variant="secondary"
                    size="sm"
                    fields={[
                      {
                        name: 'status',
                        label: 'Résultat',
                        type: 'select',
                        required: true,
                        options: ASSESSMENT,
                        initial: control.status,
                      },
                      { name: 'notes', label: 'Notes', type: 'textarea' },
                    ]}
                    submit={(b) => api.put(`/controls/${control.id}/assessment`, b)}
                    onDone={reload}
                  >
                    Évaluer
                  </FormButton>
                )}
              </span>
            </li>
          );
        })}
        {can('compliance.write') && (
          <li className="flex min-h-40 flex-col items-center justify-center gap-2 rounded-3xl border-2 border-dashed border-line-strong p-4 text-center">
            <span className="text-sm text-fg-muted">Une protection en place chez vous ?</span>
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
              Ajouter un rempart
            </FormButton>
          </li>
        )}
      </ul>
      {can('compliance.write') && ideas.length > 0 && (
        <section className="rounded-3xl bg-[linear-gradient(115deg,#14254f,#173b70_55%,#127a78)] p-4 text-white">
          <h2 className="flex items-center gap-2 text-sm font-bold">
            <Sparkles className="size-4 text-[#8ff0e6]" aria-hidden />
            Remparts suggérés, à adopter en un clic
          </h2>
          <div className="mt-3 flex flex-wrap gap-2">
            {ideas.map(([code, name]) => (
              <button
                key={code}
                type="button"
                onClick={() => void adopt(code, name)}
                className="rounded-full border border-white/25 bg-white/10 px-3 py-1.5 text-xs font-semibold transition hover:bg-white/25"
              >
                + {name}
              </button>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

export function CompliancePage() {
  const state = useApi<FrameworkSummary[]>('/compliance/summary');
  const [open, setOpen] = useState<string | null>(null);
  const [view, setView] = useState<'shields' | 'controls'>('shields');
  const selected = state.data?.find((f) => f.framework_id === open);
  return (
    <>
      <PageHeader
        compact
        icon={<BadgeCheck className="size-7" />}
        title="Conformité"
        description="Vos lois et vos normes, en sceaux à décrocher : devancez l’auditeur."
        live
        actions={
          <>
            {(
              [
                ['shields', 'Diplôme'],
                ['controls', 'Remparts'],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                aria-pressed={view === id}
                onClick={() => setView(id)}
                className={`rounded-full px-4 py-2 text-sm font-semibold transition ${view === id ? 'bg-white! text-[#14254f]!' : 'border border-white/30 text-white hover:bg-white/15'}`}
              >
                {label}
              </button>
            ))}
          </>
        }
      />
      {view === 'controls' ? (
        <div className="min-h-0 lg:flex-1 lg:overflow-y-auto">
          <Controls done={state.reload} />
        </div>
      ) : (
        <div className="fill-screen">
          <Async state={state}>
            {(rows) =>
              rows.length === 0 ? (
                <Card>
                  <p className="px-6 py-12 text-center text-sm text-fg-muted">
                    Aucun référentiel importé pour cette organisation.
                  </p>
                </Card>
              ) : (
                <ComplianceSeals rows={rows} open={setOpen} />
              )
            }
          </Async>
        </div>
      )}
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
