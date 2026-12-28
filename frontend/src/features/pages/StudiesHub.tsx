import { LogOut } from 'lucide-react';
import { useState } from 'react';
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
  const [tab, setTab] = useState<'studies' | 'enterprises'>('studies');
  if (!user?.is_consultant) return <Navigate to="/dashboard" replace />;
  if (tokenStore.hasHome()) return <Navigate to="/parcours" replace />;
  const boss = !!user.is_platform_admin;
  return (
    <main id="main" className="h-full overflow-y-auto">
      <header className="flex h-16 items-center gap-3 border-b border-line bg-canvas px-6">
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
      <div className="fx-page mx-auto w-full max-w-[1500px] px-6 pt-6 pb-12">
        <section className={`mb-6 flex flex-wrap items-center gap-4 rounded-3xl px-6 py-5 ${HERO}`}>
          <div className="min-w-0 flex-1">
            <h1 className="font-serif text-3xl font-bold">Dossiers d’étude</h1>
            <p className="text-sm text-white/80">
              Choisissez un dossier pour entrer dans la plateforme, ou ouvrez une nouvelle étude.
            </p>
          </div>
          {boss && (
            <div className="flex gap-2">
              {(
                [
                  ['studies', 'Mes dossiers'],
                  ['enterprises', 'Entreprises et comptes'],
                ] as const
              ).map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  aria-pressed={tab === id}
                  onClick={() => setTab(id)}
                  className={`rounded-full px-4 py-2 text-sm font-semibold transition ${tab === id ? 'bg-white! text-[#14254f]!' : 'border border-white/30 text-white hover:bg-white/15'}`}
                >
                  {label}
                </button>
              ))}
            </div>
          )}
        </section>
        {tab === 'studies' ? (
          <>
            <Dossiers />
            <Method />
          </>
        ) : (
          <EnterprisesPanel />
        )}
      </div>
    </main>
  );
}
