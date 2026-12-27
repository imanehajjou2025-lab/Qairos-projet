import { FormButton, options } from '../../components/blocks/FormDialog';
import { Swords, Flame, Bug, Target, CircleHelp, DoorOpen, EyeOff } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { DataTable, type Column } from '../../components/blocks/DataTable';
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
  const columns: Column<Finding>[] = [
    {
      key: 'cve',
      header: 'Vulnérabilité',
      sort: (a, b) => a.cve_id.localeCompare(b.cve_id),
      render: (f) => (
        <div>
          <span className="font-semibold text-fg">{f.cve_id}</span>
          <span className="block text-xs text-fg-muted">
            {f.product} {f.version}
          </span>
        </div>
      ),
    },
    { key: 'asset', header: 'Actif', render: (f) => assetName(f.asset_id) ?? f.target ?? '—' },
    {
      key: 'prio',
      header: 'Priorité',
      sort: (a, b) => a.priority_score - b.priority_score,
      render: (f) => (
        <div className="flex items-center gap-2">
          <BandBadge band={f.priority_band} />
          <span className="text-xs text-fg-subtle">{f.priority_score.toFixed(1)}</span>
        </div>
      ),
    },
    {
      key: 'signals',
      header: 'Signaux',
      sort: (a, b) => (a.epss ?? 0) - (b.epss ?? 0),
      render: (f) => (
        <div className="flex flex-wrap items-center gap-2 text-xs text-fg-muted">
          {f.in_kev && <Badge tone="critical">Exploitée (KEV)</Badge>}
          <span>CVSS {f.cvss_score ?? '—'}</span>
          <span>EPSS {f.epss == null ? '—' : pct(f.epss)}</span>
        </div>
      ),
    },
    { key: 'app', header: 'Applicabilité', render: (f) => APPLICABILITY[f.applicability] ?? f.applicability },
    { key: 'seen', header: 'Vue le', render: (f) => formatDate(f.last_seen) },
    {
      key: 'decision',
      header: 'Décision',
      render: (f) =>
        can('observations.review') && (
          <FormButton
            title={`Décision sur ${f.cve_id}`}
            variant="ghost"
            size="sm"
            intro="Décision humaine, tracée ; elle est conservée lors des recalculs."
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
            submit={(b) => api.patch(`/findings/${f.id}`, b)}
            onDone={() => state.reload()}
          >
            Décider
          </FormButton>
        ),
    },
  ];
  return (
    <Async state={state}>
      {(rows) => (
        <Card>
          <DataTable
            rows={[...rows].sort((a, b) => b.priority_score - a.priority_score)}
            columns={columns}
            label="Vulnérabilités"
            insights={(all) => [
              {
                label: 'Exploitées activement',
                value: all.filter((f) => f.in_kev).length,
                hint: 'catalogue KEV de la CISA',
                icon: <Flame />,
                ratio: all.filter((f) => f.in_kev).length / all.length,
                tone: all.some((f) => f.in_kev) ? 'warn' : 'good',
              },
              {
                label: 'Failles distinctes',
                value: new Set(all.map((f) => f.cve_id)).size,
                hint: `${all.length} occurrence(s)`,
                icon: <Bug />,
              },
              {
                label: 'Actifs touchés',
                value: new Set(all.map((f) => f.asset_id).filter(Boolean)).size,
                hint: 'avec au moins une faille',
                icon: <Target />,
                tone: 'warn',
              },
              {
                label: 'Sans score CVSS',
                value: all.filter((f) => f.cvss_score === null).length,
                hint: 'gravité à qualifier',
                icon: <CircleHelp />,
                ratio: all.filter((f) => f.cvss_score === null).length / all.length,
              },
            ]}
            facets={[
              {
                label: 'Priorité',
                value: (f) => `${f.priority_band}`,
                text: (v) => BAND_LABEL[bandKey(v) ?? 'low'],
              },
              { label: 'Exploitation', value: (f) => (f.in_kev ? 'Exploitée (KEV)' : 'Non signalée') },
              { label: 'Applicabilité', value: (f) => f.applicability, text: (v) => APPLICABILITY[v] ?? v },
              { label: 'Actif', value: (f) => f.asset_id, text: (v) => assetName(v) ?? v },
            ]}
            getId={(f) => f.id}
            toolbar={
              can('collection.run') && (
                <Button size="sm" onClick={() => void evaluate()}>
                  Recalculer les priorités
                </Button>
              )
            }
            searchText={(f) => `${f.cve_id} ${f.product} ${assetName(f.asset_id) ?? f.target ?? ''}`}
            empty="Aucune vulnérabilité : importez un rapport (Trivy, Nmap…) depuis « Imports et tâches »."
          />
        </Card>
      )}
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
