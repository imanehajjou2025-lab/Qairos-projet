import type { ReactNode } from 'react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { ShieldAlert } from 'lucide-react';
import { useAuth } from './AuthContext';
import { Card } from '../../components/ui/Card';
import { EmptyState } from '../../components/ui/States';

export function RequireAuth() {
  const { user, checking } = useAuth();
  const location = useLocation();
  if (checking) {
    return (
      <div className="flex h-full items-center justify-center text-sm text-fg-muted" role="status">
        Vérification de la session…
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return <Outlet />;
}

/** Masque l'interface sans permission. Le Core refuse de toute façon la requête (403). */
export function RequirePermission({ permission, children }: { permission: string; children: ReactNode }) {
  const { can, user } = useAuth();
  if (can(permission)) return <>{children}</>;
  return (
    <Card>
      <EmptyState title="Accès non autorisé" icon={<ShieldAlert className="size-5" />}>
        Votre rôle ({user?.role}) ne dispose pas de la permission{' '}
        <code className="font-mono text-fg">{permission}</code>. Ce contrôle est aussi appliqué par le Core.
      </EmptyState>
    </Card>
  );
}
