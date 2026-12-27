import { FormButton, range, type FieldSpec } from '../../components/blocks/FormDialog';
import { api } from '../../services/api';
import { useAuth } from '../auth/AuthContext';
import { useMemo, useState, type ReactNode } from 'react';
import {
  Background,
  Controls,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import {
  AlarmClock,
  Briefcase,
  Globe,
  Layers,
  Network,
  Search,
  Server,
  Unlink,
  Workflow,
} from 'lucide-react';
import { Insights } from '../../components/blocks/Insights';
import { TYPE_ICON } from './assetLabels';
import { DetailHero, InfoGrid, Spotlight } from '../../components/blocks/Detail';
import { Drawer } from '../../components/blocks/Drawer';
import { Async } from '../../components/ui/Async';
import { Badge, type Tone } from '../../components/ui/Badge';
import { Card } from '../../components/ui/Card';
import { Input, Select } from '../../components/ui/Form';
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
  kind: 'service' | 'asset' | 'zone';
  label: string;
  data: Record<string, unknown> & { quantum?: QuantumInfo | string };
}
interface GEdge {
  id: string;
  kind: 'supports' | 'dependency' | 'flow';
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

const COLUMN = 300;
const ROW = 92;

/**
 * Liens « porte le service » utiles : un actif déjà atteint depuis un autre actif du même service
 * n'a pas besoin de son propre trait.
 */
export function essential(edges: GEdge[]): GEdge[] {
  const supports = edges.filter((e) => e.kind === 'supports');
  const reached = (asset: string, service: string) =>
    edges.some(
      (e) =>
        e.kind !== 'supports' &&
        e.target === asset &&
        supports.some((x) => x.source === e.source && x.target === service),
    );
  return edges.filter((e) => e.kind !== 'supports' || !reached(e.source, e.target));
}

/**
 * Disposition en colonnes, de gauche à droite : services métier, puis actifs selon la profondeur
 * de leurs dépendances et flux. Les éléments sans aucun lien ne sont pas placés sur la carte.
 */
export function layout(g: Graph): Node[] {
  const links = g.edges.filter((e) => e.kind !== 'supports');
  const linked = new Set(g.edges.flatMap((e) => [e.source, e.target]));
  const assets = g.nodes.filter((n) => n.kind === 'asset' && linked.has(n.id));
  const depth = new Map<string, number>(assets.map((a) => [a.id, 1]));
  for (let pass = 0; pass < assets.length; pass++)
    for (const e of links)
      depth.set(
        e.target,
        Math.min(Math.max(depth.get(e.target) ?? 1, (depth.get(e.source) ?? 1) + 1), assets.length),
      );
  const columns: GNode[][] = [g.nodes.filter((n) => n.kind === 'service' && linked.has(n.id))];
  const used = [...new Set(assets.map((a) => depth.get(a.id) ?? 1))].sort((a, b) => a - b);
  for (const d of used) columns.push(assets.filter((a) => depth.get(a.id) === d));

  // Chaque colonne est triée selon la position de ses voisins, par allers-retours : moins de croisements.
  const row = new Map<string, number>();
  const height = Math.max(1, ...columns.map((c) => c.length));
  const settle = (list: GNode[]) => list.forEach((n, i) => row.set(n.id, i + (height - list.length) / 2));
  columns.forEach(settle);
  const weight = (id: string) => {
    const near = essential(g.edges)
      .flatMap((e) => (e.source === id ? [e.target] : e.target === id ? [e.source] : []))
      .flatMap((n) => (row.has(n) ? [row.get(n) as number] : []));
    return near.length ? near.reduce((t, v) => t + v, 0) / near.length : (row.get(id) ?? 0);
  };
  for (let sweep = 0; sweep < 4; sweep++)
    for (const list of sweep % 2 ? [...columns].reverse() : columns) {
      const scored = new Map(list.map((n) => [n.id, weight(n.id)]));
      list.sort((a, b) => (scored.get(a.id) ?? 0) - (scored.get(b.id) ?? 0));
      settle(list);
    }
  return columns.flatMap((list, column) =>
    list.map((n) => ({
      id: n.id,
      type: 'card',
      position: { x: column * COLUMN, y: (row.get(n.id) ?? 0) * ROW },
      data: { node: n, color: quantumOf(n).color, label: n.label },
    })),
  );
}

/** Tous les éléments reliés à `id`, en amont et en aval. */
export function chain(g: Graph, id: string): Set<string> {
  // « supports » va de l'actif vers le service : on l'inverse pour que tout se lise « dépend de ».
  const links = g.edges.map((e) =>
    e.kind === 'supports' ? [e.target, e.source] : ([e.source, e.target] as const),
  );
  const found = new Set([id]);
  for (const [from, to] of [
    [0, 1],
    [1, 0],
  ] as const) {
    const queue = [id];
    while (queue.length) {
      const current = queue.pop();
      for (const l of links)
        if (l[from] === current && !found.has(l[to] as string)) {
          found.add(l[to] as string);
          queue.push(l[to] as string);
        }
    }
  }
  return found;
}

function CardNode({ data }: NodeProps) {
  const n = data.node as GNode;
  const d = n.data;
  const hidden = '!size-2 !border-0 !bg-transparent';
  if (n.kind === 'service')
    return (
      <div className="w-60 rounded-2xl bg-[linear-gradient(135deg,#14254F,#1D4E96)] px-3.5 py-2.5 text-white shadow-lg transition hover:-translate-y-0.5">
        <Handle type="target" position={Position.Left} className={hidden} />
        <div className="flex items-center gap-2.5">
          <span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-white/15">
            <Briefcase className="size-4.5" aria-hidden />
          </span>
          <span className="min-w-0">
            <span className="block truncate text-[13px] font-bold">{n.label}</span>
            <span className="text-[11px] text-white/80">
              secret {String(d.confidentiality_years)} ans · niveau {String(d.dgssi_level)}
            </span>
          </span>
        </div>
        <Handle type="source" position={Position.Right} className={hidden} />
      </div>
    );
  const Icon = TYPE_ICON[String(d.type)] ?? Server;
  const q = quantumOf(n);
  return (
    <div
      className="w-60 rounded-2xl border bg-surface px-3 py-2.5 shadow-[var(--shadow-card)] transition hover:-translate-y-0.5 hover:shadow-lg"
      style={{
        borderColor: `color-mix(in srgb, ${q.color} 60%, transparent)`,
        borderLeft: `5px solid ${q.color}`,
      }}
    >
      <Handle type="target" position={Position.Left} className={hidden} />
      <div className="flex items-center gap-2.5">
        <span
          className="flex size-9 shrink-0 items-center justify-center rounded-xl text-fg"
          style={{ background: `color-mix(in srgb, ${q.color} 18%, transparent)` }}
        >
          <Icon className="size-4.5" aria-hidden />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[13px] font-bold text-fg">{n.label}</span>
          <span className="flex items-center gap-1 text-[11px] text-fg-muted">
            {[1, 2, 3, 4].map((i) => (
              <span
                key={i}
                className={`size-1.5 rounded-full ${i <= Number(d.criticality) ? 'bg-sev-high' : 'bg-surface-3'}`}
                aria-hidden
              />
            ))}
            <span className="ml-1 truncate">{q.label}</span>
          </span>
        </span>
        {d.internet_exposed === true && (
          <Globe className="size-4 shrink-0 text-warning" aria-label="Exposé à Internet" />
        )}
      </div>
      <Handle type="source" position={Position.Right} className={hidden} />
    </div>
  );
}
function LaneNode({ data }: NodeProps) {
  return (
    <div className="w-60 rounded-full border border-line-strong bg-surface-2 py-1.5 text-center text-[11px] font-bold tracking-[0.12em] text-fg-muted uppercase">
      {String(data.label)}
    </div>
  );
}
const NODE_TYPES = { card: CardNode, lane: LaneNode };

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
      className="w-56! rounded-full!"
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
        description="Voyez d’un regard ce qui relie vos métiers, vos actifs et l’urgence quantique."
        live
        actions={actions}
      />
      <Async state={state}>{(g) => <GraphView graph={g} onSelect={setSel} filter={select} />}</Async>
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

function GraphView({
  graph,
  onSelect,
  filter,
}: {
  graph: Graph;
  onSelect: (n: GNode) => void;
  filter: ReactNode;
}) {
  const [hover, setHover] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const placed = useMemo(() => layout(graph), [graph]);
  const focus = useMemo(() => {
    if (hover) return chain(graph, hover);
    const q = query.trim().toLowerCase();
    if (!q) return null;
    return new Set(graph.nodes.filter((n) => n.label.toLowerCase().includes(q)).map((n) => n.id));
  }, [graph, hover, query]);
  // Un titre au-dessus de chaque colonne.
  const columns = [...new Set(placed.map((n) => n.position.x))].sort((a, b) => a - b);
  const top = Math.min(0, ...placed.map((n) => n.position.y)) - 60;
  const lanes: Node[] = columns.map((x, i) => ({
    id: `lane-${x}`,
    type: 'lane',
    position: { x, y: top },
    selectable: false,
    data: {
      label:
        x === 0
          ? 'Métiers'
          : i === 1
            ? 'Points d’entrée'
            : i === columns.length - 1
              ? 'Socle et données'
              : 'Applications',
    },
  }));
  const nodes = [
    ...lanes,
    ...placed.map((n) => ({
      ...n,
      style: { opacity: focus && !focus.has(n.id) ? 0.2 : 1, transition: 'opacity .2s' },
    })),
  ];
  const rows = Math.max(1, ...columns.map((x) => placed.filter((n) => n.position.x === x).length));
  const edges: Edge[] = essential(graph.edges).map((e) => {
    const supports = e.kind === 'supports';
    const source = supports ? e.target : e.source;
    const target = supports ? e.source : e.target;
    const lit = !!focus && focus.has(source) && focus.has(target);
    const flow = e.kind === 'flow';
    const color = lit ? '#159A91' : supports ? '#8A99B0' : flow ? '#D99A32' : '#4F7CB8';
    return {
      id: e.id,
      type: 'smoothstep',
      pathOptions: { borderRadius: 14 },
      source,
      target,
      animated: lit,
      style: {
        stroke: color,
        strokeWidth: lit ? 3 : 1.8,
        strokeDasharray: supports ? '6 5' : flow ? '2 4' : undefined,
        opacity: focus && !lit ? 0.12 : 0.85,
      },
      markerEnd: { type: MarkerType.ArrowClosed, color },
    };
  });
  const assets = graph.nodes.filter((n) => n.kind === 'asset');
  const links = new Set(graph.edges.flatMap((e) => [e.source, e.target]));
  const count = (test: (n: GNode) => boolean) => assets.filter(test).length;
  const hot = count((n) => ['orange', 'red'].includes((n.data.quantum as QuantumInfo)?.color));
  if (graph.nodes.length === 0)
    return (
      <Card>
        <p className="px-6 py-12 text-center text-sm text-fg-muted">Aucun élément à cartographier.</p>
      </Card>
    );
  return (
    <div className="space-y-4">
      <Insights
        items={[
          {
            label: 'Métiers cartographiés',
            value: graph.nodes.filter((n) => n.kind === 'service').length,
            hint: 'services reliés à leurs actifs',
            icon: <Briefcase />,
          },
          {
            label: 'Liens de dépendance',
            value: graph.edges.filter((e) => e.kind === 'dependency').length,
            hint: 'qui s’appuie sur qui',
            icon: <Workflow />,
          },
          {
            label: 'Urgence quantique',
            value: hot,
            hint: 'actif(s) urgent(s) ou en retard',
            icon: <AlarmClock />,
            tone: hot ? 'warn' : 'good',
          },
          {
            label: 'Actifs isolés',
            value: count((n) => !links.has(n.id)),
            hint: 'aucun lien déclaré : à compléter',
            icon: <Unlink />,
            ratio: count((n) => !links.has(n.id)) / (assets.length || 1),
          },
        ]}
      />
      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-center gap-3 border-b border-line px-4 py-3">
          <div className="relative w-full max-w-xs">
            <Search
              className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-fg-subtle"
              aria-hidden
            />
            <Input
              aria-label="Repérer sur la carte"
              placeholder="Repérer sur la carte…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="rounded-full! pl-10"
            />
          </div>
          {filter}
          <span className="ml-auto text-xs text-fg-muted">Survolez un élément pour voir toute sa chaîne</span>
        </div>
        <div
          className="bg-surface-2/40"
          style={{ height: Math.min(760, Math.max(420, rows * ROW + 160)) }}
          data-testid="graph"
        >
          <ReactFlow
            nodes={nodes}
            edges={edges}
            nodeTypes={NODE_TYPES}
            fitView
            fitViewOptions={{ padding: 0.12 }}
            minZoom={0.3}
            nodesConnectable={false}
            nodesDraggable={false}
            onNodeMouseEnter={(_, n) => setHover(n.id)}
            onNodeMouseLeave={() => setHover(null)}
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
        {graph.nodes.some((n) => !links.has(n.id) && n.kind !== 'zone') && (
          <div className="flex flex-wrap items-center gap-2 border-t border-dashed border-line-strong px-4 py-3">
            <span className="mr-1 text-xs font-bold text-fg-muted">Sans lien déclaré</span>
            {graph.nodes
              .filter((n) => !links.has(n.id) && n.kind !== 'zone')
              .map((n) => (
                <button
                  key={n.id}
                  type="button"
                  onClick={() => onSelect(n)}
                  className="rounded-full border border-line bg-surface px-3 py-1 text-xs font-semibold text-fg transition hover:border-accent hover:text-accent"
                >
                  {n.label}
                </button>
              ))}
          </div>
        )}
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-line px-4 py-2.5 text-xs text-fg-muted">
          {Object.entries(QUANTUM).map(([k, q]) => (
            <span key={k} className="inline-flex items-center gap-1.5">
              <span className="h-3 w-1.5 rounded-full" style={{ background: q.color }} aria-hidden />
              {q.label}
            </span>
          ))}
          <span className="ml-auto">
            Bleu : dépend de · orange pointillé : flux réseau · gris : porte un service
          </span>
        </div>
      </Card>
    </div>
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
      <DetailHero
        icon={node.kind === 'service' ? <Layers aria-hidden /> : <Server aria-hidden />}
        badges={
          <>
            {node.kind === 'asset' && (
              <Badge tone={q.tone} dot>
                {q.label}
              </Badge>
            )}
            {d.internet_exposed === true && (
              <Badge tone="warning">
                <Globe className="size-3" /> Exposé à Internet
              </Badge>
            )}
          </>
        }
      />
      {qi && (
        <Spotlight
          ratio={qi.p_exposure}
          value={`${Math.round(qi.p_exposure * 100)} %`}
          kicker="Calque quantique"
          title={q.label}
        >
          {qi.deadline
            ? `Date limite ${new Date(qi.deadline).toLocaleDateString('fr-FR')}`
            : 'Sans date limite'}
        </Spotlight>
      )}
      <InfoGrid items={rows} />
    </div>
  );
}
