import { FormButton, range, type FieldSpec } from '../../components/blocks/FormDialog';
import { api } from '../../services/api';
import { useAuth } from '../auth/AuthContext';
import { useMemo, useState } from 'react';
import { Background, Controls, MarkerType, ReactFlow, type Edge, type Node } from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { Globe, Network } from 'lucide-react';
import { Drawer } from '../../components/blocks/Drawer';
import { Async } from '../../components/ui/Async';
import { Badge, type Tone } from '../../components/ui/Badge';
import { Card } from '../../components/ui/Card';
import { Select } from '../../components/ui/Form';
import { PageHeader } from '../../components/ui/PageHeader';
import { useApi } from '../../hooks/useApi';
import type { BusinessService } from '../../types/api';

interface QuantumInfo {
  state: string;
  color: string;
  p_exposure: number;
  deadline: string | null;
}
interface GNode {
  id: string;
  kind: 'service' | 'asset';
  label: string;
  data: Record<string, unknown> & { quantum?: QuantumInfo | string };
}
interface GEdge {
  id: string;
  kind: 'supports' | 'dependency';
  source: string;
  target: string;
  data: Record<string, unknown>;
}
interface Graph {
  nodes: GNode[];
  edges: GEdge[];
}

/** Calque quantique : gris sans objet, vert planifié, orange urgent, rouge en retard (couleur + libellé). */
type Q = { color: string; label: string; tone: Tone };
const UNKNOWN_Q: Q = { color: '#A9B4C4', label: 'Non évalué', tone: 'neutral' };
const QUANTUM: Record<string, Q> = {
  grey: { color: '#718096', label: 'Non concerné', tone: 'neutral' },
  green: { color: '#27845B', label: 'Migration planifiée', tone: 'success' },
  orange: { color: '#D99A32', label: 'Urgent', tone: 'warning' },
  red: { color: '#D94B50', label: 'En retard', tone: 'critical' },
  unknown: UNKNOWN_Q,
};
const quantumOf = (n: GNode) => {
  const q = n.data.quantum;
  return QUANTUM[typeof q === 'object' && q ? q.color : 'unknown'] ?? UNKNOWN_Q;
};

/** Disposition en couches : services en haut, actifs par profondeur de dépendance (source dépend de cible). */
export function layout(g: Graph): Node[] {
  const deps = g.edges.filter((e) => e.kind === 'dependency');
  const depth = new Map<string, number>();
  const assets = g.nodes.filter((n) => n.kind === 'asset');
  for (const a of assets) depth.set(a.id, 0);
  for (let pass = 0; pass < assets.length; pass++)
    for (const e of deps)
      depth.set(e.target, Math.max(depth.get(e.target) ?? 0, (depth.get(e.source) ?? 0) + 1));
  const rows = new Map<number, GNode[]>();
  rows.set(
    -1,
    g.nodes.filter((n) => n.kind === 'service'),
  );
  for (const a of assets) rows.set(depth.get(a.id) ?? 0, [...(rows.get(depth.get(a.id) ?? 0) ?? []), a]);
  const out: Node[] = [];
  for (const [d, list] of [...rows.entries()].sort((a, b) => a[0] - b[0])) {
    list.forEach((n, i) => {
      const isSvc = n.kind === 'service';
      const q = quantumOf(n);
      out.push({
        id: n.id,
        position: { x: i * 250 - ((list.length - 1) * 250) / 2, y: (d + 1) * 150 },
        data: { label: n.label },
        style: {
          width: 210,
          padding: 10,
          borderRadius: 12,
          fontSize: 12,
          fontWeight: 600,
          color: 'var(--qairos-fg)',
          background: isSvc ? 'var(--qairos-surface-3)' : 'var(--qairos-surface)',
          border: isSvc ? '2px solid var(--qairos-primary-strong)' : `3px solid ${q.color}`,
          boxShadow: '0 6px 16px -10px rgba(38,54,75,.4)',
        },
      });
    });
  }
  return out;
}

export function MapPage() {
  const services = useApi<BusinessService[]>('/services');
  const [service, setService] = useState('');
  const state = useApi<Graph>(service ? `/graph?service_id=${service}` : '/graph');
  const [sel, setSel] = useState<GNode | null>(null);
  const { can } = useAuth();
  const assets = (state.data?.nodes ?? [])
    .filter((n) => n.kind === 'asset')
    .map((n) => ({ value: n.id, label: n.label }));
  const ends: FieldSpec[] = [
    {
      name: 'source_asset_id',
      label: 'Actif source (qui dépend)',
      type: 'select',
      required: true,
      options: assets,
    },
    { name: 'target_asset_id', label: 'Actif cible', type: 'select', required: true, options: assets },
  ];
  const actions = can('inventory.write') && (
    <>
      <FormButton
        title="Nouvelle dépendance"
        variant="secondary"
        fields={ends}
        submit={(b) => api.post('/dependencies', b)}
        onDone={() => state.reload()}
      >
        Dépendance
      </FormButton>
      <FormButton
        title="Nouveau flux"
        variant="secondary"
        fields={[
          ...ends,
          { name: 'protocol', label: 'Protocole', required: true },
          { name: 'port', label: 'Port', type: 'number', min: 1, max: 65535 },
        ]}
        submit={(b) => api.post('/flows', b)}
        onDone={() => state.reload()}
      >
        Flux
      </FormButton>
      <FormButton
        title="Nouvelle zone réseau"
        variant="secondary"
        fields={[
          { name: 'name', label: 'Nom', required: true },
          {
            name: 'trust_level',
            label: 'Niveau de confiance (1 à 4)',
            type: 'select',
            max: 4,
            required: true,
            options: range(1, 4),
          },
        ]}
        submit={(b) => api.post('/zones', b)}
      >
        Zone
      </FormButton>
    </>
  );
  const select = (
    <Select
      aria-label="Filtrer par service"
      value={service}
      onChange={(e) => setService(e.target.value)}
      className="min-w-56 bg-white text-fg"
    >
      <option value="">Tous les services</option>
      {services.data?.map((s) => (
        <option key={s.id} value={s.id}>
          {s.name}
        </option>
      ))}
    </Select>
  );
  return (
    <>
      <PageHeader
        icon={<Network className="size-7" />}
        title="Cartographie"
        description="Services métier, actifs et dépendances. La bordure d’un actif suit le calque quantique : rouge en retard, orange urgent, vert planifié, gris non concerné."
        live
        actions={
          <>
            {select}
            {actions}
          </>
        }
      />
      <Async state={state}>{(g) => <GraphView graph={g} onSelect={setSel} />}</Async>
      <Drawer
        open={!!sel}
        onClose={() => setSel(null)}
        title={sel?.label ?? ''}
        subtitle={sel ? (sel.kind === 'service' ? 'Service métier' : 'Actif') : undefined}
      >
        {sel && <Detail node={sel} />}
      </Drawer>
    </>
  );
}

function GraphView({ graph, onSelect }: { graph: Graph; onSelect: (n: GNode) => void }) {
  const nodes = useMemo(() => layout(graph), [graph]);
  const edges = useMemo<Edge[]>(
    () =>
      graph.edges.map((e) => ({
        id: e.id,
        source: e.source,
        target: e.target,
        // « supports » : l'actif porte le service ; « dependency » : la source dépend de la cible.
        animated: false,
        style:
          e.kind === 'supports'
            ? { stroke: '#8A99B0', strokeDasharray: '5 4' }
            : { stroke: '#4F7CB8', strokeWidth: 2 },
        markerEnd: { type: MarkerType.ArrowClosed, color: e.kind === 'supports' ? '#8A99B0' : '#4F7CB8' },
      })),
    [graph],
  );
  if (graph.nodes.length === 0)
    return (
      <Card>
        <p className="px-6 py-12 text-center text-sm text-fg-muted">Aucun élément à cartographier.</p>
      </Card>
    );
  return (
    <Card className="overflow-hidden">
      <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-2.5 text-xs">
        {Object.entries(QUANTUM).map(([k, q]) => (
          <span key={k} className="inline-flex items-center gap-1.5 text-fg-muted">
            <span className="size-3 rounded border-[3px]" style={{ borderColor: q.color }} aria-hidden />
            {q.label}
          </span>
        ))}
        <span className="ml-auto text-fg-subtle">
          Trait plein : dépendance · pointillé : porte le service
        </span>
      </div>
      <div className="h-[520px]" data-testid="graph">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          fitView
          nodesConnectable={false}
          nodesDraggable
          onNodeClick={(_, n) => {
            const g = graph.nodes.find((x) => x.id === n.id);
            if (g) onSelect(g);
          }}
          proOptions={{ hideAttribution: true }}
        >
          <Background color="var(--qairos-line-strong)" gap={22} />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>
    </Card>
  );
}

function Detail({ node }: { node: GNode }) {
  const d = node.data;
  const q = quantumOf(node);
  const qi = typeof d.quantum === 'object' ? d.quantum : null;
  const rows: [string, string][] =
    node.kind === 'service'
      ? [
          ['Niveau DGSSI', `${String(d.dgssi_level)}`],
          ['Durée de confidentialité', `${String(d.confidentiality_years)} ans`],
        ]
      : [
          ['Type', String(d.type)],
          ['Hôte', String(d.fqdn ?? d.hostname ?? d.ip ?? '—')],
          ['Criticité', `${String(d.criticality)} / 4`],
          ['Niveau DGSSI', String(d.dgssi_level)],
          ['Durée X propagée', d.x_years == null ? '—' : `${String(d.x_years)} ans`],
        ];
  return (
    <div className="space-y-5 text-sm">
      <dl className="grid grid-cols-2 gap-4">
        {rows.map(([k, v]) => (
          <div key={k}>
            <dt className="text-xs text-fg-subtle">{k}</dt>
            <dd className="mt-0.5 font-semibold text-fg">{v}</dd>
          </div>
        ))}
      </dl>
      {node.kind === 'asset' && (
        <div className="space-y-2">
          <p className="text-xs font-semibold tracking-wider text-fg-subtle uppercase">Calque quantique</p>
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={q.tone} dot>
              {q.label}
            </Badge>
            {d.internet_exposed === true && (
              <Badge tone="warning">
                <Globe className="size-3" /> Exposé à Internet
              </Badge>
            )}
          </div>
          {qi && (
            <p className="text-fg-muted">
              Probabilité d’exposition {(qi.p_exposure * 100).toFixed(1).replace('.', ',')} %
              {qi.deadline ? ` · date limite ${new Date(qi.deadline).toLocaleDateString('fr-FR')}` : ''}.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
