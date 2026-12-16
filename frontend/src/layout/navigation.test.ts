import { describe, expect, it } from 'vitest';
import { allItems, findNav, navigation, visibleSections } from './navigation';

describe('navigation QAIROS', () => {
  it('a des clés et des chemins uniques', () => {
    expect(new Set(allItems.map((i) => i.key)).size).toBe(allItems.length);
    expect(new Set(allItems.map((i) => i.path)).size).toBe(allItems.length);
    expect(allItems.every((i) => i.path.startsWith('/'))).toBe(true);
  });

  it('couvre les modules attendus', () => {
    const keys = allItems.map((i) => i.key);
    for (const k of [
      'dashboard',
      'assets',
      'clock',
      'crypto',
      'risks',
      'compliance',
      'audits',
      'ledger',
      'certificates',
      'threat',
      'control',
      'assistant',
    ]) {
      expect(keys).toContain(k);
    }
  });

  it('chaque module « bientôt » explique ce qui est prévu et pourquoi il manque (jamais de données simulées)', () => {
    for (const i of allItems.filter((x) => x.status === 'soon')) {
      expect(i.summary, i.key).toBeTruthy();
      expect(i.features?.length, i.key).toBeGreaterThan(0);
      expect(i.blocker, i.key).toBeTruthy();
    }
  });

  it('masque les entrées dont la permission manque', () => {
    const labels = (p: string[]) => visibleSections(p).flatMap((s) => s.items.map((i) => i.key));
    expect(labels([])).not.toContain('ledger');
    expect(labels(['ledger.verify'])).toContain('ledger');
    expect(visibleSections([]).every((s) => s.items.length > 0)).toBe(true);
  });

  it('retrouve la page courante (fil d’Ariane)', () => {
    expect(findNav('/quantum')?.item.key).toBe('clock');
    expect(findNav('/quantum')?.section.title).toBe('Q-CLOCK');
    expect(findNav('/inconnu')).toBeUndefined();
    expect(navigation.length).toBeGreaterThan(4);
  });
});
