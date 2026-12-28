import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { ApiError, UNAUTHORIZED_EVENT, api, tokenStore } from '../../services/api';
import type { CurrentUser } from '../../types/api';

interface AuthContextValue {
  user: CurrentUser | null;
  checking: boolean;
  bootError: ApiError | null;
  login: (email: string, password: string) => Promise<CurrentUser>;
  logout: () => Promise<void>;
  can: (permission: string) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [checking, setChecking] = useState(() => tokenStore.get() !== null);
  const [bootError, setBootError] = useState<ApiError | null>(null);

  useEffect(() => {
    if (tokenStore.get()) {
      api
        .get<CurrentUser>('/auth/me')
        .then(setUser)
        .catch((e: unknown) => {
          setUser(null);
          if (e instanceof ApiError && e.status !== 401) setBootError(e);
        })
        .finally(() => setChecking(false));
    }
    const onUnauthorized = () => {
      tokenStore.clear();
      setUser(null);
    };
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      checking,
      bootError,
      login: async (email, password) => {
        const t = await api.post<{ access_token: string }>('/auth/login', { email, password });
        tokenStore.clear();
        tokenStore.set(t.access_token);
        const me = await api.get<CurrentUser>('/auth/me');
        setUser(me);
        setBootError(null);
        return me;
      },
      logout: async () => {
        try {
          await api.post('/auth/logout');
        } catch {
          /* session déjà expirée : on ferme quand même localement */
        } finally {
          tokenStore.clear();
          setUser(null);
        }
      },
      // Confort d'affichage uniquement : le contrôle réel est fait par le Core (403 / 404).
      can: (p) => !!user?.permissions.includes(p),
    }),
    [user, checking, bootError],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth doit être utilisé dans AuthProvider');
  return ctx;
}
