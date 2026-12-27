import { describe, expect, it } from 'vitest';
import { chain, layout } from './MapPage';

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
      { id: '0', kind: 'supports' as const, source: 'web', target: 's', data: {} },
      { id: '1', kind: 'dependency' as const, source: 'web', target: 'api', data: {} },
      { id: '2', kind: 'dependency' as const, source: 'api', target: 'db', data: {} },
    ],
  };
  it('place les services à gauche puis les actifs par profondeur de dépendance', () => {
    const x = Object.fromEntries(layout(g).map((n) => [n.id, n.position.x]));
    expect(x.s).toBeLessThan(x.web as number);
    expect(x.web).toBeLessThan(x.api as number);
    expect(x.api).toBeLessThan(x.db as number);
  });
  it('porte la couleur du calque quantique et ne plante pas sur un cycle', () => {
    const nodes = layout({
      ...g,
      edges: [...g.edges, { id: '3', kind: 'dependency', source: 'db', target: 'web', data: {} }],
    });
    expect(nodes.find((n) => n.id === 'web')?.data.color).toBe('#D94B50');
    expect(nodes.find((n) => n.id === 'db')?.data.color).toBe('#A9B4C4');
  });
  it('suit la chaîne en amont et en aval', () => {
    expect([...chain(g, 'api')].sort()).toEqual(['api', 'db', 's', 'web']);
  });
});
