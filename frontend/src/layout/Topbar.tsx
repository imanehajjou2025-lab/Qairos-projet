import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { Bell, ChevronLeft, ChevronRight, LogOut, Search, ShieldCheck } from 'lucide-react';
import { useAuth } from '../features/auth/AuthContext';
import { useApi } from '../hooks/useApi';
import { formatDate } from '../services/format';
import { ROLE_LABEL, type Dashboard } from '../types/api';
import { Badge } from '../components/ui/Badge';
import { ThemeToggle } from './ThemeToggle';
import { findNav, phaseOf, studyFlow } from './navigation';
import { GlobalSearch } from './GlobalSearch';

function Breadcrumbs() {
  const { pathname } = useLocation();
  const found = findNav(pathname);
  return (
    <nav
      aria-label="Fil d'Ariane"
      className="hidden min-w-0 items-center sm:flex gap-1.5 text-xs text-fg-subtle"
    >
      <Link to="/dashboard" className="hover:text-fg">
        QAIROS
      </Link>
      {found && (
        <>
          <ChevronRight className="size-3.5 shrink-0" aria-hidden />
          <span className="hidden sm:inline">{found.section.title}</span>
          <ChevronRight className="hidden size-3.5 shrink-0 sm:inline" aria-hidden />
          <span className="truncate font-semibold text-fg" aria-current="page">
            {found.item.label}
          </span>
        </>
      )}
    </nav>
  );
}

/** Guide la démarche : d’où l’on vient et la prochaine étape. */
function StepGuide() {
  const { pathname } = useLocation();
  const { user } = useAuth();
  const flow = studyFlow(user?.permissions ?? []);
  const i = flow.findIndex((f) => f.item.path === pathname);
  const current = flow[i];
  if (!current) return null;
  const previous = flow[i - 1];
  const next = flow[i + 1];
  return (
    <nav aria-label="Étapes de l’étude" className="hidden shrink-0 items-center gap-1.5 lg:flex">
      {previous && (
        <Link
          to={previous.item.path}
          aria-label={`Étape précédente : ${previous.item.label}`}
          title={previous.item.label}
          className="flex size-8 items-center justify-center rounded-full border border-line text-fg-muted hover:border-accent hover:text-accent"
        >
          <ChevronLeft className="size-4" />
        </Link>
      )}
      <span
        className="hidden text-[11px] font-black tracking-widest whitespace-nowrap uppercase 2xl:inline"
        style={{ color: phaseOf(current.step)?.color }}
      >
        {phaseOf(current.step)?.name}
      </span>
      {next && (
        <Link
          to={next.item.path}
          title={`Étape suivante : ${next.item.label}`}
          className="flex h-8 items-center gap-1 rounded-full bg-[image:var(--qairos-action)] pr-2 pl-3 text-xs font-semibold whitespace-nowrap text-white transition hover:brightness-110"
        >
          <span className="hidden max-w-40 truncate xl:inline">{next.item.label}</span>
          <span className="xl:hidden">Suivant</span>
          <ChevronRight className="size-4" />
        </Link>
      )}
    </nav>
  );
}

/** État RÉEL du Core (GET /health), rafraîchi toutes les 20 s. */
function CoreIndicator() {
  const { data, error, updatedAt } = useApi<{ status?: string; version?: string }>('/health', {
    pollMs: 20000,
  });
  const [open, setOpen] = useState(false);
  const ok = !error && data !== undefined;
  const label = error
    ? error.isUnreachable
      ? 'Hors ligne'
      : 'Service dégradé'
    : data
      ? 'Système en ligne'
      : 'Connexion…';
  const dot = error ? 'bg-danger' : ok ? 'bg-success' : 'bg-warning';
  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className={`flex h-9 items-center gap-2 rounded-full border px-3.5 text-xs font-semibold transition hover:shadow-[0_0_16px_-6px_var(--color-accent)] ${ok ? 'border-success/45 bg-success/10 text-success' : error ? 'border-danger/45 bg-danger/10 text-danger' : 'border-warning/45 bg-warning/10 text-warning'}`}
      >
        <span className="relative flex size-2.5" aria-hidden>
          {ok && (
            <span className={`absolute inline-flex size-full animate-ping rounded-full opacity-60 ${dot}`} />
          )}
          <span className={`relative inline-flex size-2.5 rounded-full ${dot}`} />
        </span>
        <span className="hidden xl:inline">{label}</span>
        <span className="sr-only xl:hidden">{label}</span>
      </button>
      {open && (
        <div className="fx-pop absolute right-0 z-40 mt-2 w-72 rounded-xl border border-line-strong bg-surface p-3 text-xs shadow-[var(--shadow-pop)]">
          <p className="mb-2 font-semibold text-fg">État de la plateforme</p>
          {error ? (
            <p className="text-fg-muted">{error.detail}</p>
          ) : (
            <div className="flex items-center justify-between">
              <span className="text-fg-muted">API</span>
              <Badge tone="success" dot>
                {data?.status ?? 'ok'}
                {data?.version ? ` · v${data.version}` : ''}
              </Badge>
            </div>
          )}
          <p className="mt-2 text-fg-subtle">
            Dernière vérification : {updatedAt ? formatDate(updatedAt.toISOString()) : 'aucune'}
          </p>
        </div>
      )}
    </div>
  );
}

interface Alert {
  key: string;
  level: 'critical' | 'warning' | 'info';
  text: string;
  to: string;
}

/** Alertes DÉDUITES des données réelles du tableau de bord (aucune notification simulée). */
function useAlerts(role: string | undefined): Alert[] {
  const { data } = useApi<Dashboard>(role && role !== 'ai_service' ? `/dashboard/${role}` : null, {
    pollMs: 60000,
  });
  const s = data?.sections ?? {};
  const out: Alert[] = [];
  const q = s.quantum as { late_assets?: number } | undefined;
  const f = s.findings as { open_kev?: number } | undefined;
  const r = s.remediations as { overdue?: number; awaiting_validation?: number } | undefined;
  const l = s.ledger as { pending_entries?: number } | undefined;
  if (q?.late_assets)
    out.push({
      key: 'late',
      level: 'critical',
      text: `${q.late_assets} actif(s) « en retard » pour la migration post-quantique`,
      to: '/quantum',
    });
  if (f?.open_kev)
    out.push({
      key: 'kev',
      level: 'critical',
      text: `${f.open_kev} vulnérabilité(s) ouverte(s) exploitée(s) activement (KEV)`,
      to: '/dashboard',
    });
  if (r?.overdue)
    out.push({
      key: 'overdue',
      level: 'warning',
      text: `${r.overdue} remédiation(s) en retard`,
      to: '/dashboard',
    });
  if (r?.awaiting_validation)
    out.push({
      key: 'val',
      level: 'info',
      text: `${r.awaiting_validation} remédiation(s) à valider`,
      to: '/dashboard',
    });
  if (l?.pending_entries)
    out.push({
      key: 'pend',
      level: 'info',
      text: `${l.pending_entries} preuve(s) en attente de scellement`,
      to: '/ledger',
    });
  return out;
}

function AlertsBell() {
  const { user } = useAuth();
  const alerts = useAlerts(user?.role);
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const close = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, []);
  const tone = { critical: 'critical', warning: 'warning', info: 'info' } as const;
  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-label={`Alertes (${alerts.length})`}
        className="relative flex size-9 items-center justify-center rounded-full text-fg-muted transition hover:scale-110 hover:bg-accent/10 hover:text-accent"
      >
        <Bell className="size-[18px]" />
        {alerts.length > 0 && (
          <span className="absolute -top-0.5 -right-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-danger px-1 text-[10px] font-bold text-white shadow-[0_0_10px_var(--color-danger)]">
            {alerts.length}
          </span>
        )}
      </button>
      {open && (
        <div className="fx-pop absolute right-0 z-40 mt-2 w-96 overflow-hidden rounded-xl border border-line-strong bg-surface shadow-[var(--shadow-pop)]">
          <p className="border-b border-line px-4 py-2.5 text-xs font-semibold text-fg">Alertes</p>
          <ul className="max-h-96 overflow-y-auto">
            {alerts.length ? (
              alerts.map((a) => (
                <li key={a.key} className="border-b border-line/60 last:border-0">
                  <Link
                    to={a.to}
                    onClick={() => setOpen(false)}
                    className="block px-4 py-3 hover:bg-surface-2"
                  >
                    <Badge tone={tone[a.level]}>
                      {a.level === 'critical' ? 'critique' : a.level === 'warning' ? 'attention' : 'info'}
                    </Badge>
                    <p className="mt-1.5 text-sm text-fg">{a.text}</p>
                  </Link>
                </li>
              ))
            ) : (
              <li className="px-4 py-6 text-center text-xs text-fg-muted">Aucune alerte.</li>
            )}
          </ul>
        </div>
      )}
    </div>
  );
}

function UserMenu() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const close = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, []);
  if (!user) return null;
  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-label="Menu utilisateur"
        className="flex h-9 items-center gap-2 rounded-lg pr-2 pl-1 hover:bg-surface-2"
      >
        <span className="bg-signature flex size-8 items-center justify-center rounded-full text-xs font-bold text-white ring-2 ring-accent/45">
          {user.full_name.slice(0, 1).toUpperCase()}
        </span>
        <span className="hidden text-left leading-tight xl:block">
          <span className="block text-xs font-semibold text-fg">{user.full_name}</span>
          <span className="block text-[10px] text-fg-subtle">
            {ROLE_LABEL[user.role]} · {user.organization.name}
          </span>
        </span>
      </button>
      {open && (
        <div className="fx-pop absolute right-0 z-40 mt-2 w-64 rounded-xl border border-line-strong bg-surface p-1.5 shadow-[var(--shadow-pop)]">
          <div className="px-3 py-2">
            <p className="text-sm font-semibold text-fg">{user.full_name}</p>
            <p className="text-xs text-fg-muted">{user.email}</p>
            <p className="mt-1 text-xs text-fg-subtle">
              <ShieldCheck className="mr-1 inline size-3" />
              {user.permissions.length} permissions ·{' '}
              <span data-testid="current-role">{ROLE_LABEL[user.role]}</span>
            </p>
          </div>
          <button
            type="button"
            onClick={async () => {
              await logout();
              navigate('/login');
            }}
            className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm text-fg-muted hover:bg-surface-2 hover:text-fg"
          >
            <LogOut className="size-4" /> Se déconnecter
          </button>
        </div>
      )}
    </div>
  );
}

export function Topbar({ left }: { left: number }) {
  const [searchOpen, setSearchOpen] = useState(false);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setSearchOpen(true);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);
  return (
    <header
      style={{ left }}
      className="fixed top-0 right-0 z-30 flex h-16 items-center gap-3 border-b border-line bg-canvas px-5 shadow-[0_8px_24px_-20px_rgb(var(--qairos-glow))] backdrop-blur-xl transition-[left] duration-200"
    >
      <div className="min-w-0 flex-1">
        <Breadcrumbs />
      </div>
      <StepGuide />
      <button
        type="button"
        onClick={() => setSearchOpen(true)}
        className="hidden h-9 w-44 items-center xl:w-48 2xl:w-64 gap-2 rounded-full border border-line bg-surface-2/60 px-3.5 text-xs text-fg-subtle transition hover:border-accent/70 hover:shadow-[0_0_16px_-6px_var(--color-accent)] md:flex"
      >
        <Search className="size-4" /> Rechercher…
        <kbd className="ml-auto rounded border border-line px-1.5 font-mono text-[10px]">Ctrl K</kbd>
      </button>
      <button
        type="button"
        onClick={() => setSearchOpen(true)}
        aria-label="Rechercher"
        className="flex size-9 items-center justify-center rounded-lg text-fg-muted hover:bg-surface-2 md:hidden"
      >
        <Search className="size-[18px]" />
      </button>
      <CoreIndicator />
      <ThemeToggle />
      <AlertsBell />
      <UserMenu />
      {searchOpen && <GlobalSearch onClose={() => setSearchOpen(false)} />}
    </header>
  );
}
