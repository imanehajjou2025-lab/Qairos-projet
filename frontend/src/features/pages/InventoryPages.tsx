import { Boxes, Globe, Layers, Plus, Upload, Gem, Lock, UserX, ShieldAlert, Atom } from 'lucide-react';
import { useState } from 'react';
import { DataTable, type Column } from '../../components/blocks/DataTable';
import { Async } from '../../components/ui/Async';
import { DetailHero, Empty, Gauge, Gauges, Item, Items, Section } from '../../components/blocks/Detail';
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
import { AssetSheet } from './AssetSheet';
import { TYPE_LABEL } from './assetLabels';
import type { Asset, BusinessService } from '../../types/api';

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

function AssetDetail({
  asset,
  assets,
  done,
  close,
}: {
  asset: Asset;
  assets: Asset[];
  done: () => Promise<void>;
  close: () => void;
}) {
  const { can } = useAuth();
  const toast = useToast();
  const [confirm, setConfirm] = useState(false);
  const [version, setVersion] = useState(0);
  return (
    <>
      <AssetSheet
        asset={asset}
        assets={assets}
        historyKey={version}
        actions={
          can('inventory.write') && (
            <>
              <FormButton
                title="Modifier l’actif"
                variant="secondary"
                fields={assetFields(asset)}
                submit={(b) => api.patch(`/assets/${asset.id}`, b)}
                onDone={async () => {
                  await done();
                  setVersion((v) => v + 1);
                }}
              >
                Modifier
              </FormButton>
              <Button variant="danger" onClick={() => setConfirm(true)}>
                Archiver
              </Button>
            </>
          )
        }
      />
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
    </>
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
        description="On ne protège bien que ce que l’on voit : tout votre patrimoine numérique en un coup d’œil."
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
              facets={[
                { label: 'Type', value: (a) => a.type, text: (v) => TYPE_LABEL[v] ?? v },
                { label: 'Criticité', value: (a) => `${a.criticality}`, text: (v) => `Criticité ${v}/4` },
                {
                  label: 'Exposition',
                  value: (a) => (a.internet_exposed ? 'Exposé à Internet' : 'Interne'),
                },
                { label: 'Responsable', value: (a) => a.owner },
              ]}
              columns={columns}
              label="Actifs"
              insights={(all) => [
                {
                  label: 'Surface exposée',
                  value: all.filter((a) => a.internet_exposed).length,
                  hint: 'actif(s) visibles depuis Internet',
                  icon: <Globe />,
                  ratio: all.filter((a) => a.internet_exposed).length / all.length,
                  tone: 'warn',
                },
                {
                  label: 'Joyaux critiques',
                  value: all.filter((a) => a.criticality === 4).length,
                  hint: 'criticité maximale',
                  icon: <Gem />,
                  ratio: all.filter((a) => a.criticality === 4).length / all.length,
                  tone: 'bad',
                },
                {
                  label: 'Secrets longue durée',
                  value: all.filter((a) => (a.x_years ?? 0) >= 10).length,
                  hint: 'à protéger 10 ans ou plus',
                  icon: <Lock />,
                  ratio: all.filter((a) => (a.x_years ?? 0) >= 10).length / all.length,
                },
                {
                  label: 'Sans responsable',
                  value: all.filter((a) => !a.owner).length,
                  hint: 'à attribuer',
                  icon: <UserX />,
                  ratio: all.filter((a) => !a.owner).length / all.length,
                  tone: all.some((a) => !a.owner) ? 'warn' : 'good',
                },
              ]}
              getId={(a) => a.id}
              searchText={(a) =>
                `${a.name} ${a.hostname ?? ''} ${a.fqdn ?? ''} ${a.ip ?? ''} ${a.owner ?? ''} ${a.type}`
              }
              searchPlaceholder="Rechercher un actif…"
              empty="Aucun actif ne correspond à ces critères."
            />
          </Card>
        )}
      </Async>
      <Drawer
        open={!!selected}
        title={selected?.name}
        subtitle={selected && (selected.fqdn ?? selected.hostname ?? selected.ip)}
        onClose={() => setOpen(null)}
        width="max-w-2xl"
      >
        {selected && (
          <AssetDetail
            key={selected.id}
            asset={selected}
            assets={state.data ?? []}
            done={state.reload}
            close={() => setOpen(null)}
          />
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
      <DetailHero
        icon={<Layers aria-hidden />}
        badges={<Badge tone="accent">Service métier</Badge>}
        actions={
          can('inventory.write') && (
            <FormButton
              title="Modifier le service"
              variant="secondary"
              fields={serviceFields(service)}
              submit={(b) => api.patch(`/services/${service.id}`, b)}
              onDone={done}
            >
              Modifier
            </FormButton>
          )
        }
      />
      {service.description && <p className="text-fg-muted">{service.description}</p>}
      <Gauges>
        <Gauge label="Niveau DGSSI" ratio={service.dgssi_level / 4} text={`${service.dgssi_level} / 4`} />
        <Gauge
          label="Confidentialité"
          ratio={service.confidentiality_years / 25}
          text={`${service.confidentiality_years} ans`}
        />
        <Gauge
          label="Actifs porteurs"
          ratio={(linked.data?.length ?? 0) / 4}
          text={linked.data?.length ?? '—'}
        />
      </Gauges>
      <Section title="Actifs qui le portent" icon={<Boxes />}>
        {linked.data?.length === 0 ? (
          <Empty icon={<Boxes />}>Aucun actif rattaché.</Empty>
        ) : (
          <Items>
            {(linked.data ?? []).map((a) => (
              <Item key={a.id}>
                <span className="min-w-0">
                  <span className="block font-semibold text-fg">{a.name}</span>
                  <span className="block truncate font-mono text-[11px] text-fg-subtle">
                    {a.fqdn ?? a.hostname ?? a.ip ?? '—'}
                  </span>
                </span>
                {can('inventory.write') && (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => run(api.del(`/services/${service.id}/assets/${a.id}`))}
                  >
                    Retirer
                  </Button>
                )}
              </Item>
            ))}
          </Items>
        )}
      </Section>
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
        description="Reliez la technique au métier et protégez vos données aussi longtemps qu’elles doivent rester secrètes."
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
              insights={(all) => [
                {
                  label: 'Secret le plus long',
                  value: `${Math.max(...all.map((v) => v.confidentiality_years))} ans`,
                  hint: 'durée de confidentialité maximale',
                  icon: <Lock />,
                },
                {
                  label: 'Services sensibles',
                  value: all.filter((v) => v.dgssi_level >= 3).length,
                  hint: 'niveau DGSSI 3 ou 4',
                  icon: <ShieldAlert />,
                  ratio: all.filter((v) => v.dgssi_level >= 3).length / all.length,
                  tone: 'warn',
                },
                {
                  label: 'Au-delà de 10 ans',
                  value: all.filter((v) => v.confidentiality_years >= 10).length,
                  hint: 'concernés par la menace quantique',
                  icon: <Atom />,
                  ratio: all.filter((v) => v.confidentiality_years >= 10).length / all.length,
                },
              ]}
              facets={[
                { label: 'DGSSI', value: (s) => `${s.dgssi_level}`, text: (v) => `Niveau ${v}` },
                {
                  label: 'Confidentialité',
                  value: (s) => `${s.confidentiality_years}`,
                  text: (v) => `${v} ans`,
                },
              ]}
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
