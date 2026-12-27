import { FormButton, options } from '../../components/blocks/FormDialog';
import { Swords, Target, DoorOpen, EyeOff } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { DataTable, type Column } from '../../components/blocks/DataTable';
import { Drawer } from '../../components/blocks/Drawer';
import { Tabs } from '../../components/blocks/Tabs';
import { Async } from '../../components/ui/Async';
import { Badge, BandBadge, BAND_LABEL, bandKey } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Card, CardHeader } from '../../components/ui/Card';
import { Field, Input, Select } from '../../components/ui/Form';
import { PageHeader } from '../../components/ui/PageHeader';
import { useToast } from '../../components/ui/Toast';
import { useApi } from '../../hooks/useApi';
import { api, ApiError } from '../../services/api';
import { formatDate } from '../../services/format';
import type { Asset } from '../../types/api';
import { useAuth } from '../auth/AuthContext';

interface Finding {
  id: string;
  asset_id: string | null;
  target: string | null;
  cve_id: string;
  product: string;
  version: string | null;
  applicability: string;
  status: string;
  cvss_score: number | null;
  epss: number | null;
  in_kev: boolean;
  priority_score: number;
  priority_band: number;
  last_seen: string;
}

interface Exposed {
  observation_id: string;
  asset_name: string | null;
  target: string;
  port: number | null;
  protocol: string | null;
  service: string | null;
  product: string | null;
  version: string | null;
  declared: boolean;
  last_seen: string;
}

interface Flaw {
  cve: string;
  top: Finding;
  items: Finding[];
}

/** Une ligne par faille : les occurrences (paquets, actifs) sont regroupées, la plus urgente en tête. */
function group(rows: Finding[]): Flaw[] {
  const map = new Map<string, Finding[]>();
  for (const f of [...rows].sort(
    (a, b) => b.priority_score - a.priority_score || (b.cvss_score ?? 0) - (a.cvss_score ?? 0),
  ))
    map.set(f.cve_id, [...(map.get(f.cve_id) ?? []), f]);
  return [...map].map(([cve, items]) => ({ cve, top: items[0] as Finding, items }));
}

const APPLICABILITY: Record<string, string> = {
  detected: 'Détectée',
  applicable: 'Applicable',
  uncertain: 'Incertaine',
  not_applicable: 'Non applicable',
};
const message = (e: unknown) => (e instanceof ApiError ? e.detail : String(e));
const pct = (v: number) => `${Math.round(v * 100)} %`;

function Findings({ assetName }: { assetName: (id: string | null) => string | null }) {
  const state = useApi<Finding[]>('/findings?limit=500');
  const { can } = useAuth();
  const toast = useToast();
  const evaluate = async () => {
    try {
      const r = await api.post<{ total: number }>('/findings/evaluate');
      toast.show('success', `Priorités recalculées : ${r.total} vulnérabilité(s).`);
      await state.reload();
    } catch (e) {
      toast.show('error', message(e));
    }
  };
  const [open, setOpen] = useState<string | null>(null);
  const where = (f: Finding) => assetName(f.asset_id) ?? f.target ?? '—';
  const columns: Column<Flaw>[] = [
    {
      key: 'cve',
      header: 'Faille',
      sort: (a, b) => a.cve.localeCompare(b.cve),
      render: (g) => <span className="font-semibold whitespace-nowrap text-fg">{g.cve}</span>,
    },
    {
      key: 'prio',
      header: 'Priorité',
      sort: (a, b) => a.top.priority_score - b.top.priority_score,
      render: (g) => <BandBadge band={g.top.priority_band} />,
    },
    {
      key: 'cvss',
      header: 'Gravité (CVSS)',
      sort: (a, b) => (a.top.cvss_score ?? 0) - (b.top.cvss_score ?? 0),
      render: (g) => (
        <div className="flex items-center gap-2">
          <span className="block h-1.5 w-20 overflow-hidden rounded-full bg-surface-3">
            <span
              className={`block h-full rounded-full ${(g.top.cvss_score ?? 0) >= 9 ? 'bg-sev-critical' : (g.top.cvss_score ?? 0) >= 7 ? 'bg-warning' : 'bg-accent'}`}
              style={{ width: `${(g.top.cvss_score ?? 0) * 10}%` }}
            />
          </span>
          <span className="text-xs font-semibold text-fg">{g.top.cvss_score ?? '—'}</span>
        </div>
      ),
    },
    {
      key: 'epss',
      header: 'Probabilité d’attaque (EPSS)',
      sort: (a, b) => (a.top.epss ?? 0) - (b.top.epss ?? 0),
      render: (g) => (
        <span className="text-xs text-fg-muted">
          {g.top.epss == null ? '—' : pct(g.top.epss)}
          {g.top.in_kev && <Badge tone="critical">Exploitée (KEV)</Badge>}
        </span>
      ),
    },
    {
      key: 'where',
      header: 'Touche',
      sort: (a, b) => a.items.length - b.items.length,
      render: (g) => (
        <div>
          <span className="text-fg">{[...new Set(g.items.map(where))].join(', ')}</span>
          <span className="block text-xs text-fg-muted">{g.items.length} paquet(s)</span>
        </div>
      ),
    },
  ];
  return (
    <Async state={state}>
      {(rows) => {
        const flaws = group(rows);
        const current = flaws.find((g) => g.cve === open);
        return (
          <>
            {flaws.length > 0 && (
              <section className="mb-4 grid gap-3 md:grid-cols-3" aria-label="À corriger d’abord">
                {flaws.slice(0, 3).map((g, i) => (
                  <button
                    key={g.cve}
                    type="button"
                    onClick={() => setOpen(g.cve)}
                    className="relative overflow-hidden rounded-3xl bg-[linear-gradient(130deg,#14254f,#173b70_60%,#127a78)] p-4 text-left text-white transition hover:-translate-y-1 hover:shadow-xl"
                  >
                    <span className="absolute -top-3 right-3 text-7xl font-black text-white/10" aria-hidden>
                      {i + 1}
                    </span>
                    <span className="text-[10px] font-bold tracking-[0.18em] text-[#8ff0e6] uppercase">
                      À corriger {i === 0 ? 'en premier' : 'ensuite'}
                    </span>
                    <span className="mt-1 block text-lg font-bold">{g.cve}</span>
                    <span className="block truncate text-xs text-white/75">
                      {g.top.product} · {where(g.top)}
                    </span>
                    <span className="mt-2 flex gap-2 text-xs font-semibold">
                      <span className="rounded-full bg-white/15 px-2.5 py-0.5">
                        CVSS {g.top.cvss_score ?? '—'}
                      </span>
                      <span className="rounded-full bg-white/15 px-2.5 py-0.5">
                        EPSS {g.top.epss == null ? '—' : pct(g.top.epss)}
                      </span>
                    </span>
                  </button>
                ))}
              </section>
            )}
            <Card>
              <DataTable
                rows={flaws}
                columns={columns}
                label="Vulnérabilités"
                facets={[
                  {
                    label: 'Priorité',
                    value: (g) => `${g.top.priority_band}`,
                    text: (v) => BAND_LABEL[bandKey(v) ?? 'low'],
                  },
                  {
                    label: 'Exploitation',
                    value: (g) => (g.top.in_kev ? 'Exploitée (KEV)' : 'Non signalée'),
                  },
                  { label: 'Actif', value: (g) => where(g.top) },
                ]}
                getId={(g) => g.cve}
                onRowClick={(g) => setOpen(g.cve)}
                toolbar={
                  can('collection.run') && (
                    <Button size="sm" onClick={() => void evaluate()}>
                      Recalculer les priorités
                    </Button>
                  )
                }
                searchText={(g) => `${g.cve} ${g.items.map((f) => `${f.product} ${where(f)}`).join(' ')}`}
                empty="Aucune vulnérabilité : importez un rapport (Trivy, Nmap…) depuis « Imports et tâches »."
              />
            </Card>
            <Drawer
              open={!!current}
              onClose={() => setOpen(null)}
              title={current?.cve ?? ''}
              subtitle={current ? `${current.items.length} paquet(s) touché(s)` : undefined}
              width="max-w-2xl"
            >
              <ul className="space-y-2 text-sm">
                {current?.items.map((f) => (
                  <li
                    key={f.id}
                    className="flex flex-wrap items-center gap-3 rounded-2xl border border-line px-4 py-3"
                  >
                    <div className="min-w-0 flex-1">
                      <p className="font-semibold text-fg">
                        {f.product} <span className="font-mono text-xs text-fg-muted">{f.version}</span>
                      </p>
                      <p className="text-xs text-fg-muted">
                        {where(f)} · {APPLICABILITY[f.applicability] ?? f.applicability} · vue le{' '}
                        {formatDate(f.last_seen)}
                      </p>
                    </div>
                    {can('observations.review') && (
                      <FormButton
                        title={`Décision sur ${f.cve_id}`}
                        variant="secondary"
                        size="sm"
                        intro="Votre arbitrage, tracé et conservé à chaque recalcul."
                        fields={[
                          {
                            name: 'verification',
                            label: 'Vérification',
                            type: 'select',
                            options: options([
                              ['unverified', 'Non vérifiée'],
                              ['confirmed', 'Confirmée'],
                              ['rejected', 'Rejetée'],
                            ]),
                          },
                          {
                            name: 'status',
                            label: 'Statut',
                            type: 'select',
                            initial: f.status,
                            options: options([
                              ['open', 'Ouverte'],
                              ['false_positive', 'Faux positif'],
                              ['accepted', 'Acceptée'],
                            ]),
                          },
                          { name: 'note', label: 'Justification', type: 'textarea' },
                        ]}
                        submit={(body) => api.patch(`/findings/${f.id}`, body)}
                        onDone={() => state.reload()}
                      >
                        Décider
                      </FormButton>
                    )}
                  </li>
                ))}
              </ul>
            </Drawer>
          </>
        );
      }}
    </Async>
  );
}

function Surface() {
  const state = useApi<Exposed[]>('/exposure/services');
  const columns: Column<Exposed>[] = [
    {
      key: 'target',
      header: 'Cible',
      sort: (a, b) => a.target.localeCompare(b.target),
      render: (s) => <span className="font-semibold text-fg">{s.target}</span>,
    },
    {
      key: 'port',
      header: 'Port',
      sort: (a, b) => (a.port ?? 0) - (b.port ?? 0),
      render: (s) => (s.port ? `${s.port}/${s.protocol ?? 'tcp'}` : '—'),
    },
    {
      key: 'svc',
      header: 'Service',
      render: (s) => [s.service, s.product, s.version].filter(Boolean).join(' ') || '—',
    },
    { key: 'asset', header: 'Actif', render: (s) => s.asset_name ?? '—' },
    {
      key: 'declared',
      header: 'Inventaire',
      render: (s) =>
        s.declared ? <Badge tone="success">Déclaré</Badge> : <Badge tone="warning">Non déclaré</Badge>,
    },
    { key: 'seen', header: 'Vu le', render: (s) => formatDate(s.last_seen) },
  ];
  return (
    <Async state={state}>
      {(rows) => (
        <Card>
          <DataTable
            rows={rows}
            columns={columns}
            label="Surface d’attaque"
            insights={(all) => [
              { label: 'Portes ouvertes', value: all.length, hint: 'services observés', icon: <DoorOpen /> },
              {
                label: 'Non déclarés',
                value: all.filter((v) => !v.declared).length,
                hint: 'hors inventaire',
                icon: <EyeOff />,
                ratio: all.filter((v) => !v.declared).length / all.length,
                tone: all.some((v) => !v.declared) ? 'warn' : 'good',
              },
              {
                label: 'Actifs concernés',
                value: new Set(all.map((v) => v.asset_name).filter(Boolean)).size,
                hint: 'qui écoutent sur le réseau',
                icon: <Target />,
              },
            ]}
            facets={[
              { label: 'Actif', value: (s) => s.asset_name },
              { label: 'Protocole', value: (s) => s.protocol },
              { label: 'Déclaration', value: (s) => (s.declared ? 'Déclaré' : 'Non déclaré') },
            ]}
            getId={(s) => s.observation_id}
            searchText={(s) => `${s.target} ${s.service ?? ''} ${s.product ?? ''} ${s.asset_name ?? ''}`}
            empty="Aucun service exposé observé."
          />
        </Card>
      )}
    </Async>
  );
}

function AssetSelect({
  id,
  value,
  onChange,
  assets,
}: {
  id: string;
  value: string;
  onChange: (v: string) => void;
  assets: Asset[];
}) {
  return (
    <Select id={id} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">Choisir un actif…</option>
      {assets.map((a) => (
        <option key={a.id} value={a.id}>
          {a.name}
        </option>
      ))}
    </Select>
  );
}

function Paths({ assets }: { assets: Asset[] }) {
  const [source, setSource] = useState('');
  const [target, setTarget] = useState('');
  const [query, setQuery] = useState<string | null>(null);
  const state = useApi<{ paths: { id: string; name: string }[][] }>(query);
  return (
    <Card>
      <CardHeader
        title="Chemins entre deux actifs"
        subtitle="Calculés à partir des dépendances et flux déclarés : ils montrent ce qui est relié, pas une exploitation prouvée."
      />
      <form
        className="grid items-end gap-3 px-5 py-4 sm:grid-cols-[1fr_1fr_auto]"
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          setQuery(`/graph/paths?source_id=${source}&target_id=${target}`);
        }}
      >
        <Field label="Point d’entrée" htmlFor="path-source">
          <AssetSelect id="path-source" value={source} onChange={setSource} assets={assets} />
        </Field>
        <Field label="Cible" htmlFor="path-target">
          <AssetSelect id="path-target" value={target} onChange={setTarget} assets={assets} />
        </Field>
        <Button type="submit" variant="primary" disabled={!source || !target || source === target}>
          Chercher
        </Button>
      </form>
      {query && (
        <div className="border-t border-line px-5 py-4 text-sm">
          {state.error ? (
            <p className="text-danger">{state.error.detail}</p>
          ) : state.loading || !state.data ? (
            <p className="text-fg-muted">Recherche…</p>
          ) : state.data.paths.length === 0 ? (
            <p className="text-fg-muted">Aucun chemin déclaré entre ces deux actifs.</p>
          ) : (
            <ol className="space-y-2">
              {state.data.paths.map((p, i) => (
                <li key={i} className="flex flex-wrap items-center gap-2">
                  {p.map((n, j) => (
                    <span key={n.id} className="flex items-center gap-2">
                      {j > 0 && <span className="text-fg-subtle">→</span>}
                      <span className="rounded-lg border border-line bg-surface-2 px-2 py-1">{n.name}</span>
                    </span>
                  ))}
                </li>
              ))}
            </ol>
          )}
        </div>
      )}
    </Card>
  );
}

interface Impact {
  impacted_assets: string[];
  services: {
    service_id: string;
    name: string;
    assets_hit: number;
    assets_total: number;
    fully_cut: boolean;
  }[];
}

function Isolation({ assets }: { assets: Asset[] }) {
  const [asset, setAsset] = useState('');
  const [impact, setImpact] = useState<Impact>();
  const toast = useToast();
  const run = async (e: FormEvent) => {
    e.preventDefault();
    try {
      setImpact(await api.post<Impact>('/graph/what-if', { asset_ids: [asset] }));
    } catch (err) {
      toast.show('error', message(err));
    }
  };
  return (
    <Card>
      <CardHeader title="Et si on isolait un actif ?" subtitle="Simulation : rien n’est modifié." />
      <form className="grid items-end gap-3 px-5 py-4 sm:grid-cols-[1fr_auto]" onSubmit={(e) => void run(e)}>
        <Field label="Actif isolé" htmlFor="iso-asset">
          <AssetSelect
            id="iso-asset"
            value={asset}
            onChange={(v) => {
              setAsset(v);
              setImpact(undefined);
            }}
            assets={assets}
          />
        </Field>
        <Button type="submit" variant="primary" disabled={!asset}>
          Simuler
        </Button>
      </form>
      {impact && (
        <div className="border-t border-line px-5 py-4 text-sm">
          <p className="text-fg-muted">
            {impact.impacted_assets.length} autre(s) actif(s) dépendant(s) impacté(s).
          </p>
          <ul className="mt-2 space-y-1">
            {impact.services.map((s) => (
              <li key={s.service_id} className="flex flex-wrap items-center gap-2">
                <span className="font-medium text-fg">{s.name}</span>
                <span className="text-xs text-fg-subtle">
                  {s.assets_hit}/{s.assets_total} actifs touchés
                </span>
                {s.fully_cut && <Badge tone="critical">Service coupé</Badge>}
              </li>
            ))}
            {impact.services.length === 0 && <li className="text-fg-muted">Aucun service métier touché.</li>}
          </ul>
        </div>
      )}
    </Card>
  );
}

interface Comparison {
  scenarios: { name: string; late_count: number; mean_p_exposure: number; assets: unknown[] }[];
}

function Transition() {
  const [delay, setDelay] = useState('3');
  const [factor, setFactor] = useState('0.6');
  const [result, setResult] = useState<Comparison>();
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const run = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      setResult(
        await api.post<Comparison>('/quantum/what-if', {
          scenarios: [
            { name: 'Migration immédiate' },
            { name: `Migration différée de ${delay} an(s)`, start_delay_years: Number(delay) },
            { name: `Migration accélérée (durée × ${factor})`, y_factor: Number(factor) },
          ],
        }),
      );
    } catch (err) {
      toast.show('error', message(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card>
      <CardHeader
        title="Et si la migration post-quantique changeait ?"
        subtitle="Comparaison sur les actifs vulnérables (hypothèses Q-CLOCK) ; rien n’est enregistré."
      />
      <form
        className="grid items-end gap-3 px-5 py-4 sm:grid-cols-[1fr_1fr_auto]"
        onSubmit={(e) => void run(e)}
      >
        <Field label="Report du début (années)" htmlFor="wi-delay">
          <Input
            id="wi-delay"
            type="number"
            min={0}
            max={30}
            step={0.5}
            value={delay}
            onChange={(e) => setDelay(e.target.value)}
          />
        </Field>
        <Field label="Facteur de durée si accélérée" htmlFor="wi-factor">
          <Input
            id="wi-factor"
            type="number"
            min={0.1}
            max={5}
            step={0.1}
            value={factor}
            onChange={(e) => setFactor(e.target.value)}
          />
        </Field>
        <Button type="submit" variant="primary" loading={busy}>
          Comparer
        </Button>
      </form>
      {result && (
        <ul className="divide-y divide-line border-t border-line">
          {result.scenarios.map((s) => (
            <li key={s.name} className="flex flex-wrap items-center gap-3 px-5 py-3 text-sm">
              <span className="min-w-0 flex-1 font-medium text-fg">{s.name}</span>
              <span className="text-fg-muted">Exposition moyenne : {pct(s.mean_p_exposure)}</span>
              <Badge tone={s.late_count ? 'critical' : 'success'}>
                {s.late_count} en retard sur {s.assets.length}
              </Badge>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

export function ThreatPage() {
  const assets = useApi<Asset[]>('/assets?limit=500');
  const { can } = useAuth();
  const list = assets.data ?? [];
  const name = (id: string | null) => list.find((a) => a.id === id)?.name ?? null;
  return (
    <>
      <PageHeader
        icon={<Swords className="size-7" />}
        title="Q-THREAT"
        description="Voyez comme l’attaquant : priorisez les failles et coupez les chemins avant lui."
        live
      />
      <Tabs
        tabs={[
          { id: 'vuln', label: 'Vulnérabilités', content: <Findings assetName={name} /> },
          { id: 'surface', label: 'Surface d’attaque', content: <Surface /> },
          { id: 'paths', label: 'Chemins', content: <Paths assets={list} /> },
          {
            id: 'whatif',
            label: 'Et si…',
            content: (
              <div className="space-y-4">
                <Isolation assets={list} />
                {can('inventory.write') && <Transition />}
              </div>
            ),
          },
        ]}
      />
    </>
  );
}
