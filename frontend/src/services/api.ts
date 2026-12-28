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
const HOME_KEY = 'qairos.home';

export const tokenStore = {
  get: () => sessionStorage.getItem(TOKEN_KEY),
  set: (t: string) => sessionStorage.setItem(TOKEN_KEY, t),
  clear: () => {
    sessionStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(HOME_KEY);
  },
  /** Entrer dans un dossier d'étude en gardant le jeton consultant de côté. */
  enter: (t: string) => {
    const home = sessionStorage.getItem(TOKEN_KEY);
    if (home && !sessionStorage.getItem(HOME_KEY)) sessionStorage.setItem(HOME_KEY, home);
    sessionStorage.setItem(TOKEN_KEY, t);
  },
  hasHome: () => sessionStorage.getItem(HOME_KEY) !== null,
  goHome: () => {
    const home = sessionStorage.getItem(HOME_KEY);
    if (home) sessionStorage.setItem(TOKEN_KEY, home);
    sessionStorage.removeItem(HOME_KEY);
  },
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
  // Un formulaire multipart (fichier) fixe lui-même son en-tête Content-Type.
  const isForm = body instanceof FormData;
  const headers: Record<string, string> = { Accept: 'application/json' };
  const token = tokenStore.get();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined && !isForm) headers['Content-Type'] = 'application/json';
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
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

/**
 * Lit un flux SSE du Core (`event:` / `data:` JSON). `fetch` et non `EventSource` : il faut envoyer le jeton
 * et un corps POST. Les commentaires (`: ping`) sont ignorés.
 */
export async function streamEvents(
  path: string,
  body: unknown,
  onEvent: (event: string, data: unknown) => void,
  signal?: AbortSignal,
): Promise<void> {
  const headers: Record<string, string> = {
    Accept: 'text/event-stream',
    'Content-Type': 'application/json',
  };
  const token = tokenStore.get();
  if (token) headers.Authorization = `Bearer ${token}`;
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      method: 'POST',
      headers,
      body: JSON.stringify(body),
      signal,
    });
  } catch (e) {
    if (signal?.aborted) throw e;
    throw unreachable();
  }
  if (!response.ok || !response.body) {
    const data: unknown = await response.json().catch(() => null);
    if (response.status === 401) window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT));
    throw new ApiError({
      status: response.status,
      code: `http.${response.status}`,
      title: response.status === 403 ? 'Accès refusé' : 'Erreur',
      detail: detailOf(data, response.status),
    });
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    buffer += decoder.decode(value, { stream: true });
    let cut = buffer.indexOf('\n\n');
    while (cut >= 0) {
      const block = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);
      cut = buffer.indexOf('\n\n');
      const event = /^event: (.*)$/m.exec(block)?.[1];
      const data = /^data: (.*)$/m.exec(block)?.[1];
      if (event && data !== undefined) onEvent(event, JSON.parse(data));
    }
  }
}

/** Téléchargement d'un fichier protégé (le jeton ne peut pas être passé dans un simple lien). */
export async function downloadFile(path: string, filename: string): Promise<void> {
  const token = tokenStore.get();
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
  } catch {
    throw unreachable();
  }
  if (!response.ok) {
    const data: unknown = await response.json().catch(() => null);
    throw new ApiError({
      status: response.status,
      code: `http.${response.status}`,
      title: 'Erreur',
      detail: detailOf(data, response.status),
    });
  }
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

export const api = {
  del: <T>(path: string) => apiRequest<T>('DELETE', path),
  get: <T>(path: string) => apiRequest<T>('GET', path),
  post: <T>(path: string, body?: unknown) => apiRequest<T>('POST', path, body ?? {}),
  put: <T>(path: string, body: unknown) => apiRequest<T>('PUT', path, body),
  patch: <T>(path: string, body: unknown) => apiRequest<T>('PATCH', path, body),
};

/** Attend la fin d'une tâche longue du Core (202 + task_id). */
export async function waitTask(id: string, tries = 150): Promise<void> {
  for (let i = 0; i < tries; i++) {
    const task = await api.get<{ status: string; error?: string | null }>(`/tasks/${id}`);
    if (task.status === 'success') return;
    if (task.status === 'failure') throw new Error(task.error ?? 'La tâche a échoué.');
    await new Promise((r) => setTimeout(r, 2000));
  }
  throw new Error('La tâche est toujours en cours : actualisez la page plus tard.');
}
