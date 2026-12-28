import { Building2, LogOut, Plus } from 'lucide-react';
import { useState } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { FormButton } from '../../components/blocks/FormDialog';
import { Async } from '../../components/ui/Async';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Card } from '../../components/ui/Card';
import { useToast } from '../../components/ui/Toast';
import { useApi } from '../../hooks/useApi';
import { Logo } from '../../layout/Logo';
import { ThemeToggle } from '../../layout/ThemeToggle';
import { api, tokenStore } from '../../services/api';
import { useAuth } from '../auth/AuthContext';
import { Dossiers, Method } from './StudiesPage';

interface Account {
  full_name: string;
  email: string;
  role: string;
  active: boolean;
  last_login_at: string | null;
}
interface Enterprise {
  id: string;
  name: string;
  sector: string | null;
  admin: Account;
  accounts: Account[];
  cases: { name: string; status: string; accounts: Account[] }[];
}

const HERO = 'bg-[linear-gradient(120deg,#14254f,#173b70_55%,#127a78)] text-white';
const ROLE: Record<string, string> = {
  admin: 'Administration',
  rssi: 'RSSI',
  analyst: 'Analyste',
  auditor: 'Audit',
  executive: 'Direction',
  ai_service: 'Service IA',
};

function Accounts({ list }: { list: Account[] }) {
  if (!list.length) return <p className="text-xs text-fg-muted">Aucun compte ajouté.</p>;
  return (
    <ul className="space-y-1">
      {list.map((a) => (
        <li key={a.email} className="flex flex-wrap items-center gap-2 text-xs">
          <span className="font-semibold text-fg">{a.full_name}</span>
          <span className="text-fg-muted">{a.email}</span>
          <Badge tone={a.active ? 'accent' : 'neutral'}>{ROLE[a.role] ?? a.role}</Badge>
        </li>
      ))}
    </ul>
  );
}

function Enterprises() {
  const state = useApi<Enterprise[]>('/platform/enterprises');
  const toast = useToast();
  const toggle = (e: Enterprise) =>
    void api
      .patch(`/platform/enterprises/${e.id}`, { active: !e.admin.active })
      .then(() => state.reload())
      .catch((x: Error) => toast.show('error', x.message));
  return (
    <>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-fg-muted">
          Vous voyez les comptes de chaque entreprise ; le contenu de leurs dossiers reste privé.
        </p>
        <FormButton
          title="Ajouter une entreprise"
          intro="Son administrateur créera ses dossiers d’étude et ajoutera son équipe."
          icon={<Plus className="size-4" />}
          fields={[
            { name: 'name', label: 'Nom de l’entreprise', required: true, minLength: 2 },
            { name: 'sector', label: 'Secteur d’activité' },
            { name: 'admin_name', label: 'Nom de son administrateur', required: true, minLength: 2 },
            { name: 'admin_email', label: 'Adresse e-mail', type: 'email', required: true },
            {
              name: 'admin_password',
              label: 'Mot de passe initial (12 caractères minimum)',
              type: 'password',
              required: true,
              minLength: 12,
            },
          ]}
          submit={(b) => api.post('/platform/enterprises', b)}
          success="Entreprise ajoutée."
          confirmLabel="Ajouter"
          onDone={() => state.reload()}
        >
          Ajouter une entreprise
        </FormButton>
      </div>
      <Async state={state}>
        {(rows) =>
          rows.length === 0 ? (
            <Card className="p-8 text-center text-fg-muted">Aucune entreprise pour l’instant.</Card>
          ) : (
            <div className="grid gap-4 lg:grid-cols-2">
              {rows.map((e) => (
                <Card key={e.id} className="overflow-hidden">
                  <div className={`flex items-center gap-3 px-5 py-3 ${HERO}`}>
                    <Building2 className="size-5" aria-hidden />
                    <div className="min-w-0 flex-1">
                      <h3 className="truncate font-bold">{e.name}</h3>
                      <p className="text-xs text-white/75">
                        {[e.sector, `${e.cases.length} dossier(s)`].filter(Boolean).join(' · ')}
                      </p>
                    </div>
                    <span className="rounded-full bg-surface">
                      <Badge tone={e.admin.active ? 'success' : 'danger'} dot>
                        {e.admin.active ? 'Active' : 'Suspendue'}
                      </Badge>
                    </span>
                  </div>
                  <div className="space-y-3 p-5">
                    <div>
                      <p className="mb-1 text-[11px] font-bold tracking-widest text-accent uppercase">
                        Administrateur
                      </p>
                      <Accounts list={[e.admin, ...e.accounts]} />
                    </div>
                    {e.cases.map((c) => (
                      <div key={c.name} className="rounded-2xl border border-line p-3">
                        <p className="mb-1 text-sm font-semibold text-fg">{c.name}</p>
                        <Accounts list={c.accounts} />
                      </div>
                    ))}
                    <Button size="sm" variant="ghost" onClick={() => toggle(e)}>
                      {e.admin.active ? 'Suspendre l’accès' : 'Réactiver'}
                    </Button>
                  </div>
                </Card>
              ))}
            </div>
          )
        }
      </Async>
    </>
  );
}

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
          <Enterprises />
        )}
      </div>
    </main>
  );
}
