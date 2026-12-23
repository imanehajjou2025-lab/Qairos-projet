import { describe, expect, it, vi } from 'vitest';
import { streamEvents } from '../../services/api';
import { partialAnswer } from './assistant';

describe('partialAnswer', () => {
  it('extrait le texte déjà reçu du champ answer', () => {
    expect(partialAnswer('{"ans')).toBe('');
    expect(partialAnswer('{"answer": "Bonjour \\"RSSI\\"')).toBe('Bonjour "RSSI"');
    expect(partialAnswer('{"answer": "cl\\u00e9 \\u00e')).toBe('clé ');
  });
});

describe('streamEvents', () => {
  it('découpe les événements coupés entre deux paquets et ignore les pings', async () => {
    const chunks = ['event: delta\ndata: {"te', 'xt":"a"}\n\n: ping\n\nevent: result\ndata: 1\n\n'];
    const stream = new ReadableStream({
      start(c) {
        chunks.forEach((x) => c.enqueue(new TextEncoder().encode(x)));
        c.close();
      },
    });
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(stream)));
    const seen: [string, unknown][] = [];
    await streamEvents('/x', {}, (e, d) => seen.push([e, d]));
    vi.unstubAllGlobals();
    expect(seen).toEqual([
      ['delta', { text: 'a' }],
      ['result', 1],
    ]);
  });
});
