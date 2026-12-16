import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError, UNAUTHORIZED_EVENT, api, tokenStore } from './api';

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });

describe('client API', () => {
  beforeEach(() => sessionStorage.clear());
  afterEach(() => vi.unstubAllGlobals());

  it('envoie le jeton Bearer et le préfixe /api/v1', async () => {
    tokenStore.set('abc');
    const f = vi.fn().mockResolvedValue(json(200, { ok: true }));
    vi.stubGlobal('fetch', f);
    await api.get('/assets');
    const [url, init] = f.mock.calls[0] as [string, RequestInit];
    expect(url).toBe('/api/v1/assets');
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer abc');
  });

  it('signale le Core injoignable', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('fail')));
    await expect(api.get('/x')).rejects.toMatchObject({ isUnreachable: true });
  });

  it('transforme une erreur du Core en ApiError lisible', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(json(403, { detail: 'Action non autorisée pour votre rôle' })),
    );
    const err = await api.get('/risks').catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).title).toBe('Accès refusé');
    expect((err as ApiError).detail).toContain('non autorisée');
  });

  it('émet l’événement de session expirée sur 401 (sauf à la connexion)', async () => {
    const handler = vi.fn();
    window.addEventListener(UNAUTHORIZED_EVENT, handler);
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(json(401, { detail: 'x' })));
    await api.get('/assets').catch(() => undefined);
    await api.post('/auth/login', { email: 'a@b.c', password: 'x' }).catch(() => undefined);
    expect(handler).toHaveBeenCalledTimes(1);
    window.removeEventListener(UNAUTHORIZED_EVENT, handler);
  });
});
