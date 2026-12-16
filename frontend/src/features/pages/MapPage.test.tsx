import { describe, expect, it } from 'vitest';
import { layout } from './MapPage';

const node = (id: string, kind: 'service' | 'asset', label: string, color?: string) => ({
  id,
  kind,
  label,
  data: color ? { quantum: { state: 'x', color, p_exposure: 0.5, deadline: null } } : { quantum: 'unknown' },
});

describe('cartographie : disposition', () => {
  const g = {
    nodes: [
      node('s', 'service', 'Service'),
      node('web', 'asset', 'Web', 'red'),
      node('api', 'asset', 'API', 'green'),
      node('db', 'asset', 'DB'),
    ],
    edges: [
      { id: '1', kind: 'dependency' as const, source: 'web', target: 'api', data: {} },
      { id: '2', kind: 'dependency' as const, source: 'api', target: 'db', data: {} },
    ],
  };
  it('place les services en haut puis les actifs par profondeur de dépendance', () => {
    const y = Object.fromEntries(layout(g).map((n) => [n.id, n.position.y]));
    expect(y.s).toBeLessThan(y.web as number);
    expect(y.web).toBeLessThan(y.api as number);
    expect(y.api).toBeLessThan(y.db as number);
  });
  it('colore la bordure selon le calque quantique et ne plante pas sur un cycle', () => {
    const nodes = layout({
      ...g,
      edges: [...g.edges, { id: '3', kind: 'dependency', source: 'db', target: 'web', data: {} }],
    });
    expect(String(nodes.find((n) => n.id === 'web')?.style?.border)).toContain('#D94B50');
    expect(String(nodes.find((n) => n.id === 'db')?.style?.border)).toContain('#A9B4C4');
  });
});
