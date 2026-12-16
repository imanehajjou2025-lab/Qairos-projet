import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError, api } from '../services/api';

export interface ApiState<T> {
  data: T | undefined;
  error: ApiError | null;
  loading: boolean;
  /** Date de la dernière actualisation RÉUSSIE (null si jamais). */
  updatedAt: Date | null;
  /** Vrai si l'API est en erreur alors que des données plus anciennes sont affichées. */
  stale: boolean;
  reload: () => Promise<void>;
}

const toApiError = (e: unknown) =>
  e instanceof ApiError
    ? e
    : new ApiError({ status: 0, code: 'client.error', title: 'Erreur', detail: String(e) });

/**
 * Lecture d'une ressource de l'API avec états chargement / succès / erreur.
 * `pollMs` : rafraîchissement périodique (sans masquer les données déjà affichées).
 * En cas d'erreur après un succès, `stale` passe à vrai : l'interface doit alors présenter les
 * données comme « dernières valeurs connues » avec `updatedAt`.
 */
export function useApi<T>(path: string | null, options: { pollMs?: number } = {}): ApiState<T> {
  const [data, setData] = useState<T | undefined>(undefined);
  const [error, setError] = useState<ApiError | null>(null);
  const [loadedPath, setLoadedPath] = useState<string | null>(null);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const alive = useRef(true);
  const loading = path !== null && loadedPath !== path;

  const fetchInto = useCallback(
    (target: string) =>
      api
        .get<T>(target)
        .then((result) => {
          if (!alive.current) return;
          setData(result);
          setError(null);
          setUpdatedAt(new Date());
        })
        .catch((e: unknown) => {
          if (alive.current) setError(toApiError(e));
        })
        .finally(() => {
          if (alive.current) setLoadedPath(target);
        }),
    [],
  );

  useEffect(() => {
    alive.current = true;
    if (path !== null) void fetchInto(path);
    return () => {
      alive.current = false;
    };
  }, [fetchInto, path]);

  useEffect(() => {
    if (!options.pollMs || path === null) return;
    const id = window.setInterval(() => void fetchInto(path), options.pollMs);
    return () => window.clearInterval(id);
  }, [fetchInto, options.pollMs, path]);

  const reload = useCallback(async () => {
    if (path !== null) await fetchInto(path);
  }, [fetchInto, path]);

  // Les données ne sont JAMAIS effacées en cas d'erreur : elles restent affichées comme
  // « dernières valeurs connues », jamais comme l'état actuel.
  return { data, error, loading, updatedAt, stale: error !== null && data !== undefined, reload };
}
