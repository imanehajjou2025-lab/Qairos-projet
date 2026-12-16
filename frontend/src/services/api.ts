/**
 * Client API centralisé. Toutes les requêtes passent par ici :
 * - préfixe /api/v1, jeton JWT (Bearer) du Core conservé pour la session de l'onglet ;
 * - erreurs normalisées en ApiError ; Core injoignable détecté et signalé clairement ;
 * - 401 → événement global « session expirée ». Le contrôle d'accès réel est fait par le Core (RBAC + org_id).
 */
export interface ApiErrorInit {
  status: number;
  code: string;
  title: string;
  detail: string;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly title: string;
  readonly detail: string;
  constructor(init: ApiErrorInit) {
    super(init.detail);
    this.name = 'ApiError';
    this.status = init.status;
    this.code = init.code;
    this.title = init.title;
    this.detail = init.detail;
  }
  get isUnreachable(): boolean {
    return this.code === 'network.unreachable';
  }
}

export const UNAUTHORIZED_EVENT = 'qairos:unauthorized';
const TOKEN_KEY = 'qairos.token';

export const tokenStore = {
  get: () => sessionStorage.getItem(TOKEN_KEY),
  set: (t: string) => sessionStorage.setItem(TOKEN_KEY, t),
  clear: () => sessionStorage.removeItem(TOKEN_KEY),
};

const unreachable = () =>
  new ApiError({
    status: 0,
    code: 'network.unreachable',
    title: 'Core indisponible',
    detail:
      "Impossible de joindre l'API QAIROS Core. Vérifiez que la pile est démarrée (port 8100 par défaut).",
  });

function detailOf(data: unknown, status: number): string {
  const d = (data as { detail?: unknown } | null)?.detail;
  if (typeof d === 'string') return d;
  if (Array.isArray(d))
    return (
      d
        .map((e: { msg?: string }) => e.msg ?? '')
        .filter(Boolean)
        .join(' ; ') || `Erreur HTTP ${status}`
    );
  return `Erreur HTTP ${status}`;
}

export async function apiRequest<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  const token = tokenStore.get();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw unreachable();
  }
  if (response.status === 204) return undefined as T;
  const isJson = (response.headers.get('content-type') ?? '').includes('json');
  const data: unknown = isJson ? await response.json().catch(() => null) : null;
  if (!response.ok) {
    if (response.status >= 502 && !isJson) throw unreachable();
    if (response.status === 401 && !path.startsWith('/auth/login')) {
      window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT));
    }
    throw new ApiError({
      status: response.status,
      code: `http.${response.status}`,
      title: response.status === 403 ? 'Accès refusé' : response.status === 404 ? 'Introuvable' : 'Erreur',
      detail: detailOf(data, response.status),
    });
  }
  return data as T;
}

export const api = {
  get: <T>(path: string) => apiRequest<T>('GET', path),
  post: <T>(path: string, body?: unknown) => apiRequest<T>('POST', path, body ?? {}),
  put: <T>(path: string, body: unknown) => apiRequest<T>('PUT', path, body),
};
