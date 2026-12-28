import { LogOut } from 'lucide-react';
import { Navigate, useNavigate } from 'react-router-dom';
import { Button } from '../../components/ui/Button';
import { Logo } from '../../layout/Logo';
import { ThemeToggle } from '../../layout/ThemeToggle';
import { tokenStore } from '../../services/api';
import { useAuth } from '../auth/AuthContext';
import { EnterprisesPanel } from './EnterprisesPanel';
import { Dossiers, Method } from './StudiesPage';

const HERO = 'bg-[linear-gradient(120deg,#14254f,#173b70_55%,#127a78)] text-white';
/** Accueil après connexion : les dossiers, sans le menu de la plateforme. */
export function StudiesHub() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  if (!user?.is_consultant) return <Navigate to="/dashboard" replace />;
  if (tokenStore.hasHome()) return <Navigate to="/parcours" replace />;
  const boss = !!user.is_platform_admin;
  return (
    <main
      id="main"
      className={boss ? 'flex h-full flex-col overflow-y-auto lg:overflow-hidden' : 'h-full overflow-y-auto'}
    >
      <header className="flex h-16 shrink-0 items-center gap-3 border-b border-line bg-canvas px-6">
        <Logo className="max-h-[52px] w-44 object-contain" />
        <div className="ml-auto text-right text-sm leading-tight">
          <p className="font-semibold text-fg">{user.full_name}</p>
          <p className="text-[11px] text-fg-muted">
            {boss ? 'Administration principale' : `Administration · ${user.organization.name}`}
          </p>
        </div>
        <ThemeToggle />
        <Button
          size="sm"
          variant="ghost"
          icon={<LogOut className="size-4" />}
          onClick={() => void logout().then(() => navigate('/login'))}
        >
          Déconnexion
        </Button>
      </header>
      <div
        className={`fx-page mx-auto w-full max-w-[1500px] px-6 pt-6 ${boss ? 'flex min-h-0 flex-1 flex-col pb-4' : 'pb-12'}`}
      >
        {!boss && (
          <section className={`mb-6 rounded-3xl px-6 py-5 ${HERO}`}>
            <h1 className="font-serif text-3xl font-bold">Dossiers d’étude</h1>
            <p className="text-sm text-white/80">
              Choisissez un dossier pour entrer dans la plateforme, ou ouvrez une nouvelle étude.
            </p>
          </section>
        )}
        {boss ? (
          <EnterprisesPanel />
        ) : (
          <>
            <Dossiers />
            <Method />
          </>
        )}
      </div>
    </main>
  );
}
