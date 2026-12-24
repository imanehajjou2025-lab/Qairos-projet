import { Boxes, Globe, Layers, Plus, Upload } from 'lucide-react';
import { useState } from 'react';
import { DataTable, type Column } from '../../components/blocks/DataTable';
import { Async } from '../../components/ui/Async';
import { Drawer } from '../../components/blocks/Drawer';
import { FormButton, options, range, type FieldSpec } from '../../components/blocks/FormDialog';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Card } from '../../components/ui/Card';
import { PageHeader } from '../../components/ui/PageHeader';
import { ConfirmDialog } from '../../components/ui/Overlay';
import { Select } from '../../components/ui/Form';
import { useToast } from '../../components/ui/Toast';
import { useApi } from '../../hooks/useApi';
import { api } from '../../services/api';
import { useAuth } from '../auth/AuthContext';
import type { Asset, BusinessService } from '../../types/api';

const TYPE_LABEL: Record<string, string> = {
  it: 'IT',
  cloud: 'Cloud',
  ot: 'OT',
  iot: 'IoT',
  app: 'Application',
  network: 'Réseau',
};
const crit = (n: number) => (n >= 4 ? 'critical' : n === 3 ? 'high' : n === 2 ? 'medium' : 'low');

const assetFields = (a?: Asset): FieldSpec[] => [
  { name: 'name', label: 'Nom', required: true, initial: a?.name },
  {
    name: 'type',
    label: 'Type',
    type: 'select',
    required: true,
    options: options(Object.entries(TYPE_LABEL)),
    initial: a?.type,
  },
  { name: 'hostname', label: 'Nom d’hôte', initial: a?.hostname },
  { name: 'ip', label: 'Adresse IP', initial: a?.ip },
  { name: 'fqdn', label: 'Nom de domaine complet', initial: a?.fqdn },
  { name: 'owner', label: 'Responsable', initial: a?.owner },
  {
    name: 'criticality',
    label: 'Criticité (1 à 4)',
    type: 'select',
    max: 4,
    options: range(1, 4),
    initial: a?.criticality ?? 2,
  },
  {
    name: 'dgssi_level',
    label: 'Niveau DGSSI (1 à 4)',
    type: 'select',
    max: 4,
    options: range(1, 4),
    initial: a?.dgssi_level ?? 2,
  },
  { name: 'internet_exposed', label: 'Exposé à Internet', type: 'checkbox', initial: a?.internet_exposed },
];

function AssetDetail({ asset, done, close }: { asset: Asset; done: () => Promise<void>; close: () => void }) {
  const { can } = useAuth();
  const toast = useToast();
  const [confirm, setConfirm] = useState(false);
  const x = useApi<{ x_years: number | null; services?: { name: string; years: number }[] }>(
    `/assets/${asset.id}/confidentiality`,
  );
  const history = useApi<{ diff: Record<string, unknown>; created_at: string }[]>(
    `/assets/${asset.id}/history`,
  );
  return (
    <div className="space-y-4 text-sm">
      <p className="text-fg-muted">
        {TYPE_LABEL[asset.type]} · criticité {asset.criticality}/4 · niveau DGSSI {asset.dgssi_level}
      </p>
      <p className="text-fg">
        Durée de confidentialité X : {x.data?.x_years == null ? 'aucune' : `${x.data.x_years} ans`}
      </p>
      {can('inventory.write') && (
        <div className="flex gap-2">
          <FormButton
            title="Modifier l’actif"
            variant="secondary"
            fields={assetFields(asset)}
            submit={(b) => api.patch(`/assets/${asset.id}`, b)}
            onDone={async () => {
              await done();
              await history.reload();
            }}
          >
            Modifier
          </FormButton>
          <Button variant="danger" onClick={() => setConfirm(true)}>
            Archiver
          </Button>
        </div>
      )}
      <div>
        <h3 className="text-xs font-semibold text-fg-muted">Historique</h3>
        <ul className="mt-1 space-y-1 text-xs text-fg-muted">
          {(history.data ?? []).map((h, i) => (
            <li key={i}>
              {new Date(h.created_at).toLocaleString('fr-FR')} — {Object.keys(h.diff).join(', ')}
            </li>
          ))}
          {history.data?.length === 0 && <li>Aucune modification.</li>}
        </ul>
      </div>
      <ConfirmDialog
        open={confirm}
        danger
        title="Archiver l’actif"
        confirmLabel="Archiver"
        onClose={() => setConfirm(false)}
        onConfirm={() =>
          void api
            .del(`/assets/${asset.id}`)
            .then(async () => {
              toast.show('success', 'Actif archivé.');
              close();
              await done();
            })
            .catch((e: Error) => toast.show('error', e.message))
        }
      >
        « {asset.name} » sortira des listes et des calculs. Son historique est conservé.
      </ConfirmDialog>
    </div>
  );
}

export function AssetsPage() {
  const state = useApi<Asset[]>('/assets?limit=500');
  const { can } = useAuth();
  const [open, setOpen] = useState<string | null>(null);
  const selected = state.data?.find((a) => a.id === open);
  const columns: Column<Asset>[] = [
    {
      key: 'name',
      header: 'Actif',
      sort: (a, b) => a.name.localeCompare(b.name),
      render: (a) => (
        <div>
          <p className="font-semibold text-fg">{a.name}</p>
          <p className="font-mono text-[11px] text-fg-subtle">{a.fqdn ?? a.hostname ?? a.ip ?? '—'}</p>
        </div>
      ),
    },
    {
      key: 'type',
      header: 'Type',
      sort: (a, b) => a.type.localeCompare(b.type),
      render: (a) => <Badge tone="accent">{TYPE_LABEL[a.type] ?? a.type}</Badge>,
    },
    {
      key: 'crit',
      header: 'Criticité',
      sort: (a, b) => a.criticality - b.criticality,
      render: (a) => (
        <Badge tone={crit(a.criticality)} dot>
          {a.criticality} / 4
        </Badge>
      ),
    },
    {
      key: 'dgssi',
      header: 'Niveau DGSSI',
      sort: (a, b) => a.dgssi_level - b.dgssi_level,
      render: (a) => `Niveau ${a.dgssi_level}`,
    },
    {
      key: 'x',
      header: 'Durée X',
      sort: (a, b) => (a.x_years ?? 0) - (b.x_years ?? 0),
      render: (a) => (a.x_years == null ? '—' : `${a.x_years} ans`),
    },
    {
      key: 'net',
      header: 'Internet',
      render: (a) =>
        a.internet_exposed ? (
          <Badge tone="warning" dot>
            <Globe className="size-3" /> Exposé
          </Badge>
        ) : (
          <span className="text-fg-subtle">Interne</span>
        ),
    },
    { key: 'owner', header: 'Responsable', render: (a) => a.owner ?? '—' },
  ];
  return (
    <>
      <PageHeader
        icon={<Boxes className="size-7" />}
        title="Actifs"
        description="Inventaire des actifs de l’organisation, avec la durée de confidentialité X propagée depuis les services métier."
        live
        actions={
          can('inventory.write') && (
            <>
              <FormButton
                title="Importer des actifs (CSV)"
                variant="secondary"
                icon={<Upload className="size-4" />}
                intro="Colonnes : name, type, hostname, ip, fqdn, owner, criticality, dgssi_level, internet_exposed."
                fields={[
                  { name: 'file', label: 'Fichier CSV', type: 'file', accept: '.csv', required: true },
                ]}
                submit={(b) => api.post('/assets/import', b)}
                success="Import terminé."
                confirmLabel="Importer"
                onDone={() => state.reload()}
              >
                Importer
              </FormButton>
              <FormButton
                title="Nouvel actif"
                icon={<Plus className="size-4" />}
                fields={assetFields()}
                submit={(b) => api.post('/assets', b)}
                onDone={() => state.reload()}
              >
                Nouvel actif
              </FormButton>
            </>
          )
        }
      />
      <Async state={state}>
        {(rows) => (
          <Card>
            <DataTable
              onRowClick={(a) => setOpen(a.id)}
              selectedId={open}
              rows={rows.filter((r) => !r.archived)}
              columns={columns}
              label="Actifs"
              getId={(a) => a.id}
              searchText={(a) =>
                `${a.name} ${a.hostname ?? ''} ${a.fqdn ?? ''} ${a.ip ?? ''} ${a.owner ?? ''} ${a.type}`
              }
              searchPlaceholder="Rechercher un actif…"
              empty="Aucun actif dans cette organisation."
            />
          </Card>
        )}
      </Async>
      <Drawer open={!!selected} title={selected?.name} onClose={() => setOpen(null)} width="max-w-xl">
        {selected && (
          <AssetDetail key={selected.id} asset={selected} done={state.reload} close={() => setOpen(null)} />
        )}
      </Drawer>
    </>
  );
}

const serviceFields = (s?: BusinessService): FieldSpec[] => [
  { name: 'name', label: 'Nom', required: true, initial: s?.name },
  { name: 'description', label: 'Description', type: 'textarea', initial: s?.description },
  {
    name: 'dgssi_level',
    label: 'Niveau DGSSI (1 à 4)',
    type: 'select',
    max: 4,
    required: true,
    options: range(1, 4),
    initial: s?.dgssi_level,
  },
  {
    name: 'confidentiality_years',
    label: 'Durée de confidentialité (années)',
    type: 'number',
    min: 0,
    max: 100,
    required: true,
    initial: s?.confidentiality_years,
  },
];

function ServiceDetail({ service, done }: { service: BusinessService; done: () => Promise<void> }) {
  const { can } = useAuth();
  const toast = useToast();
  const linked = useApi<Asset[]>(`/services/${service.id}/assets`);
  const assets = useApi<Asset[]>('/assets?limit=500');
  const [pick, setPick] = useState('');
  const run = (p: Promise<unknown>) =>
    void p.then(() => linked.reload()).catch((e: Error) => toast.show('error', e.message));
  return (
    <div className="space-y-4 text-sm">
      {service.description && <p className="text-fg-muted">{service.description}</p>}
      {can('inventory.write') && (
        <FormButton
          title="Modifier le service"
          variant="secondary"
          fields={serviceFields(service)}
          submit={(b) => api.patch(`/services/${service.id}`, b)}
          onDone={done}
        >
          Modifier
        </FormButton>
      )}
      <h3 className="text-xs font-semibold text-fg-muted">Actifs qui le portent</h3>
      <ul className="divide-y divide-line">
        {(linked.data ?? []).map((a) => (
          <li key={a.id} className="flex items-center justify-between py-1.5">
            <span className="text-fg">{a.name}</span>
            {can('inventory.write') && (
              <Button
                size="sm"
                variant="ghost"
                onClick={() => run(api.del(`/services/${service.id}/assets/${a.id}`))}
              >
                Retirer
              </Button>
            )}
          </li>
        ))}
        {linked.data?.length === 0 && <li className="py-1.5 text-fg-muted">Aucun actif rattaché.</li>}
      </ul>
      {can('inventory.write') && (
        <div className="flex gap-2">
          <Select aria-label="Actif à rattacher" value={pick} onChange={(e) => setPick(e.target.value)}>
            <option value="">Choisir un actif…</option>
            {(assets.data ?? [])
              .filter((a) => !a.archived && !linked.data?.some((l) => l.id === a.id))
              .map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
          </Select>
          <Button
            variant="primary"
            disabled={!pick}
            onClick={() => {
              run(api.post(`/services/${service.id}/assets`, { asset_id: pick }));
              setPick('');
            }}
          >
            Rattacher
          </Button>
        </div>
      )}
    </div>
  );
}

export function ServicesPage() {
  const state = useApi<BusinessService[]>('/services');
  const { can } = useAuth();
  const [open, setOpen] = useState<string | null>(null);
  const selected = state.data?.find((v) => v.id === open);
  const columns: Column<BusinessService>[] = [
    {
      key: 'name',
      header: 'Service métier',
      sort: (a, b) => a.name.localeCompare(b.name),
      render: (s) => (
        <div>
          <p className="font-semibold text-fg">{s.name}</p>
          {s.description && <p className="line-clamp-1 text-[11px] text-fg-subtle">{s.description}</p>}
        </div>
      ),
    },
    {
      key: 'lvl',
      header: 'Niveau DGSSI',
      sort: (a, b) => a.dgssi_level - b.dgssi_level,
      render: (s) => (
        <Badge tone={crit(s.dgssi_level)} dot>
          Niveau {s.dgssi_level}
        </Badge>
      ),
    },
    {
      key: 'x',
      header: 'Durée de confidentialité',
      sort: (a, b) => a.confidentiality_years - b.confidentiality_years,
      render: (s) => <span className="font-semibold text-fg">{s.confidentiality_years} ans</span>,
    },
  ];
  return (
    <>
      <PageHeader
        icon={<Layers className="size-7" />}
        title="Services métier"
        description="Services portés par les actifs. La durée de confidentialité (X) se propage aux actifs qui les supportent, directement ou par dépendance."
        live
        actions={
          can('inventory.write') && (
            <FormButton
              title="Nouveau service métier"
              icon={<Plus className="size-4" />}
              fields={serviceFields()}
              submit={(b) => api.post('/services', b)}
              onDone={() => state.reload()}
            >
              Nouveau service
            </FormButton>
          )
        }
      />
      <Async state={state}>
        {(rows) => (
          <Card>
            <DataTable
              onRowClick={(v) => setOpen(v.id)}
              selectedId={open}
              rows={rows}
              columns={columns}
              label="Services métier"
              getId={(s) => s.id}
              searchText={(s) => `${s.name} ${s.description ?? ''}`}
              searchPlaceholder="Rechercher un service…"
              empty="Aucun service métier."
            />
          </Card>
        )}
      </Async>
      <Drawer open={!!selected} title={selected?.name} onClose={() => setOpen(null)} width="max-w-xl">
        {selected && <ServiceDetail key={selected.id} service={selected} done={state.reload} />}
      </Drawer>
    </>
  );
}
