import { Boxes, Globe, Layers } from 'lucide-react';
import { DataTable, type Column } from '../../components/blocks/DataTable';
import { Async } from '../../components/ui/Async';
import { Badge } from '../../components/ui/Badge';
import { Card } from '../../components/ui/Card';
import { PageHeader } from '../../components/ui/PageHeader';
import { useApi } from '../../hooks/useApi';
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

export function AssetsPage() {
  const state = useApi<Asset[]>('/assets?limit=500');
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
      />
      <Async state={state}>
        {(rows) => (
          <Card>
            <DataTable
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
    </>
  );
}

export function ServicesPage() {
  const state = useApi<BusinessService[]>('/services');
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
      />
      <Async state={state}>
        {(rows) => (
          <Card>
            <DataTable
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
    </>
  );
}
