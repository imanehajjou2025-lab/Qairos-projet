import {
  ArrowRight,
  Building2,
  ChevronDown,
  CirclePause,
  CirclePlay,
  FolderKanban,
  Plus,
  Search,
  ShieldCheck,
  UserCheck,
  Users,
} from 'lucide-react';
import { useState } from 'react';
import { DeleteDossier } from '../../components/blocks/DeleteDossier';
import { FormButton } from '../../components/blocks/FormDialog';
import { Async } from '../../components/ui/Async';
import { Button } from '../../components/ui/Button';
import { Card } from '../../components/ui/Card';
import { Input } from '../../components/ui/Form';
import { ConfirmDialog } from '../../components/ui/Overlay';
import { useToast } from '../../components/ui/Toast';
import { useApi } from '../../hooks/useApi';
import { api, tokenStore } from '../../services/api';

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
  cases: {
    id: string;
    name: string;
    status: string;
    done: number;
    total: number;
    accounts: Account[];
  }[];
}

const ROLE: Record<string, [string, string]> = {
  admin: ['Administration', '#2F67B3'],
  rssi: ['RSSI', '#159A91'],
  analyst: ['Analyste', '#7C5CBF'],
  auditor: ['Audit', '#D97B29'],
  executive: ['Direction', '#B4478F'],
  ai_service: ['Service IA', '#5B6B82'],
};
const roleOf = (r: string): [string, string] => ROLE[r] ?? [r, '#5B6B82'];

const initials = (name: string) =>
  name
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w.charAt(0).toUpperCase())
    .join('');

/** Tous les comptes d'une entreprise, administrateur en tête, sans doublon. */
const everyone = (e: Enterprise) => [
  ...new Map(
    [e.admin, ...e.accounts, ...e.cases.flatMap((c) => c.accounts)].map((a) => [a.email, a]),
  ).values(),
];

/** Bandeau d'accueil : le titre et le portefeuille en un coup d'œil. */
function Hero({ rows }: { rows: Enterprise[] }) {
  const accounts = rows.flatMap(everyone);
  const dossiers = rows.flatMap((e) => e.cases);
  const active = accounts.filter((a) => a.active).length;
  const share = (part: number, whole: number) => (whole ? Math.round((100 * part) / whole) : 0);
  const steps = dossiers.reduce((t, d) => t + d.total, 0);
  const done = dossiers.reduce((t, d) => t + d.done, 0);
  const open = rows.filter((e) => e.admin.active).length;
  // Entreprises : part avec un accès actif ; dossiers : avancement ; actifs : part des membres.
  const tiles = [
    {
      label: 'Entreprises',
      value: rows.length,
      icon: Building2,
      color: '#2f67b3',
      share: share(open, rows.length),
    },
    {
      label: 'Dossiers',
      value: dossiers.length,
      icon: FolderKanban,
      color: '#159a91',
      share: share(done, steps),
    },
    {
      label: 'Membres',
      value: accounts.length,
      icon: Users,
      color: '#d97b29',
      share: share(accounts.length, accounts.length),
    },
    {
      label: 'Actifs',
      value: active,
      icon: UserCheck,
      color: '#7c5cd6',
      share: share(active, accounts.length),
    },
  ];
  return (
    <section className="relative overflow-hidden rounded-3xl bg-[linear-gradient(120deg,#0f1d44,#173b70_52%,#127a78)] px-7 py-3.5 text-white shadow-[0_24px_50px_-28px_#14254f]">
      <span
        className="pointer-events-none absolute -top-24 -right-16 size-72 rounded-full bg-[radial-gradient(circle,rgb(143_240_230/0.35),transparent_70%)]"
        aria-hidden
      />
      <span
        className="pointer-events-none absolute -bottom-32 left-1/3 size-72 rounded-full border border-white/10 shadow-[0_0_0_36px_rgb(255_255_255/0.04),0_0_0_72px_rgb(255_255_255/0.025)]"
        aria-hidden
      />
      <div className="relative flex flex-wrap items-center justify-between gap-6">
        <div>
          <p className="text-[11px] font-black tracking-[0.25em] text-[#8ff0e6] uppercase">
            Votre portefeuille
          </p>
          <h1 className="mt-1 font-serif text-3xl font-bold">Dossiers d’étude</h1>
          <p className="mt-1 max-w-md text-sm text-white/80">
            Chaque entreprise, son groupe et ses dossiers : pilotez vos missions d’un seul regard.
          </p>
        </div>
        <dl className="grid select-none grid-cols-2 gap-x-7 gap-y-4 rounded-[1.75rem] bg-white px-6 py-2.5 text-[#14254f] shadow-[0_18px_40px_-18px_rgb(0_0_0/0.55)] sm:grid-cols-4">
          {tiles.map(({ label, value, icon: Icon, color, share }) => (
            <div key={label} className="group flex flex-col items-center gap-1.5 text-center">
              {/* Anneau : la part remplie donne le sens du chiffre. */}
              <span
                className="flex size-14 items-center justify-center rounded-full transition group-hover:scale-105"
                style={{ background: `conic-gradient(${color} ${share}%, ${color}26 0)` }}
              >
                <span className="flex size-11 items-center justify-center rounded-full bg-white">
                  <dd className="text-xl font-black">{value}</dd>
                </span>
              </span>
              <dt className="flex items-center gap-1.5 text-xs font-bold">
                <Icon className="size-3.5" style={{ color }} aria-hidden />
                {label}
              </dt>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}

function AccountCard({ account }: { account: Account }) {
  const [label, color] = roleOf(account.role);
  return (
    <li
      className={`flex items-center gap-3 rounded-2xl border border-line bg-surface-2/40 px-3 py-2.5 ${account.active ? '' : 'opacity-55'}`}
    >
      <span
        className="flex size-9 shrink-0 items-center justify-center rounded-full text-xs font-bold text-white"
        style={{ background: color }}
        aria-hidden
      >
        {initials(account.full_name)}
      </span>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm font-semibold text-fg">{account.full_name}</span>
        <span className="block truncate text-xs text-fg-muted" title={account.email}>
          {account.email}
        </span>
      </span>
      <span className="shrink-0 text-right">
        <span className="block text-[11px] font-bold" style={{ color }}>
          {label}
        </span>
        {!account.active && <span className="block text-[10px] text-fg-muted">désactivé</span>}
      </span>
    </li>
  );
}

type Case = Enterprise['cases'][number];

/** Le groupe d'un dossier : pastilles repliées, liste avec recherche une fois ouverte. */
function Team({ accounts }: { accounts: Account[] }) {
  const [shown, setShown] = useState(false);
  const [query, setQuery] = useState('');
  if (!accounts.length)
    return <p className="mt-3 text-xs text-fg-muted">Aucun membre dans ce groupe pour l’instant.</p>;
  const needle = query.trim().toLowerCase();
  const found = accounts.filter((a) =>
    `${a.full_name} ${a.email} ${roleOf(a.role)[0]}`.toLowerCase().includes(needle),
  );
  return (
    <div className="mt-3 border-t border-line pt-3">
      <button
        type="button"
        aria-expanded={shown}
        onClick={() => setShown(!shown)}
        className="flex w-full items-center gap-3 text-left"
      >
        <span className="flex -space-x-2" aria-hidden>
          {accounts.slice(0, 6).map((a) => (
            <span
              key={a.email}
              className="flex size-8 items-center justify-center rounded-full border-2 border-surface text-[10px] font-bold text-white"
              style={{ background: roleOf(a.role)[1] }}
            >
              {initials(a.full_name)}
            </span>
          ))}
        </span>
        <span className="text-sm font-semibold text-fg">Groupe · {accounts.length}</span>
        <ChevronDown
          className={`ml-auto size-4 text-fg-muted transition ${shown ? 'rotate-180' : ''}`}
          aria-hidden
        />
      </button>
      {shown && (
        <div className="mt-3 space-y-2.5">
          {accounts.length > 6 && (
            <label className="relative block">
              <span className="sr-only">Rechercher un membre</span>
              <Search
                className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-fg-subtle"
                aria-hidden
              />
              <Input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Nom, e-mail ou rôle…"
                className="w-full pl-9"
              />
            </label>
          )}
          <ul className="grid max-h-72 content-start gap-2 overflow-y-auto sm:grid-cols-2">
            {found.map((a) => (
              <AccountCard key={a.email} account={a} />
            ))}
          </ul>
          {!found.length && <p className="text-center text-sm text-fg-muted">Aucun membre ne correspond.</p>}
        </div>
      )}
    </div>
  );
}

function CaseCard({ dossier, reload }: { dossier: Case; reload: () => Promise<unknown> }) {
  const toast = useToast();
  const percent = dossier.total ? Math.round((100 * dossier.done) / dossier.total) : 0;
  const open = async () => {
    try {
      const path = `/platform/dossiers/${dossier.id}/open`;
      const { access_token } = await api.post<{ access_token: string }>(path);
      tokenStore.enter(access_token);
      window.location.assign('/parcours');
    } catch (e) {
      toast.show('error', e instanceof Error ? e.message : String(e));
    }
  };
  return (
    <li className="rounded-2xl border border-line bg-surface-2/40 p-4 transition hover:border-accent hover:shadow-md">
      <div className="flex flex-wrap items-center gap-3">
        <span className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-[image:var(--qairos-action)] text-white">
          <FolderKanban className="size-5" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <p className="font-semibold text-fg">{dossier.name}</p>
          <div className="mt-1.5 h-1.5 max-w-64 overflow-hidden rounded-full bg-line" aria-hidden>
            <div
              className="h-full rounded-full bg-[image:var(--qairos-action)]"
              style={{ width: `${percent}%` }}
            />
          </div>
          <p className="mt-1 text-xs text-fg-muted">
            {dossier.status === 'delivered'
              ? 'Remis'
              : `${dossier.done}/${dossier.total} étapes · ${percent} %`}
          </p>
        </div>
        <Button
          size="sm"
          variant="primary"
          icon={<ArrowRight className="size-4" />}
          onClick={() => void open()}
        >
          Ouvrir le dossier
        </Button>
        {dossier.done === 0 && (
          <DeleteDossier name={dossier.name} path={`/platform/dossiers/${dossier.id}`} onDeleted={reload} />
        )}
      </div>
      <Team accounts={dossier.accounts} />
    </li>
  );
}

function Detail({ enterprise, reload }: { enterprise: Enterprise; reload: () => Promise<unknown> }) {
  const toast = useToast();
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const active = enterprise.admin.active;
  const toggle = async () => {
    setBusy(true);
    try {
      await api.patch(`/platform/enterprises/${enterprise.id}`, { active: !active });
      setAsking(false);
      await reload();
    } catch (x) {
      toast.show('error', x instanceof Error ? x.message : String(x));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card className="flex min-h-0 min-w-0 flex-col overflow-hidden">
      <header className="flex flex-wrap items-center gap-3 bg-[linear-gradient(120deg,#14254f,#173b70_55%,#127a78)] px-5 py-4 text-white">
        <span className="flex size-12 shrink-0 items-center justify-center rounded-2xl bg-white/15 text-lg font-black">
          {initials(enterprise.name)}
        </span>
        <div className="min-w-0 flex-1">
          <h3 className="truncate text-lg font-bold">{enterprise.name}</h3>
          <p className="truncate text-xs text-white/75">
            {[enterprise.sector, `administrée par ${enterprise.admin.full_name} (${enterprise.admin.email})`]
              .filter(Boolean)
              .join(' · ')}
          </p>
        </div>
        <span className="flex items-center gap-2 rounded-full border border-white/20 bg-white/10 px-3.5 py-2 text-xs font-bold backdrop-blur">
          <span className="relative flex size-2.5" aria-hidden>
            {active && (
              <span className="absolute inset-0 rounded-full bg-emerald-300 opacity-70 motion-safe:animate-ping" />
            )}
            <span className={`relative size-2.5 rounded-full ${active ? 'bg-emerald-300' : 'bg-rose-400'}`} />
          </span>
          {active ? 'Accès actif' : 'Accès suspendu'}
        </span>
        <button
          type="button"
          onClick={() => setAsking(true)}
          className={`flex items-center gap-2 rounded-full border px-3.5 py-2 text-xs font-bold text-white transition ${active ? 'border-white/30 hover:border-rose-300 hover:bg-rose-500/25' : 'border-emerald-300/60 bg-emerald-500/20 hover:bg-emerald-500/35'}`}
        >
          {active ? (
            <CirclePause className="size-4" aria-hidden />
          ) : (
            <CirclePlay className="size-4" aria-hidden />
          )}
          {active ? 'Suspendre' : 'Réactiver'}
        </button>
      </header>
      <div className="flex items-center justify-between gap-2 px-5 pt-4">
        <h4 className="text-[11px] font-black tracking-widest text-accent uppercase">
          Dossiers et leurs groupes
        </h4>
        {active && (
          <FormButton
            title={`Nouveau dossier · ${enterprise.name}`}
            intro="Une étude de plus pour cette entreprise."
            variant="secondary"
            size="sm"
            icon={<Plus className="size-4" />}
            fields={[
              { name: 'name', label: 'Nom du dossier', required: true, minLength: 2 },
              { name: 'contact', label: 'Personne contact' },
              { name: 'objective', label: 'Objectif de l’étude', type: 'textarea' },
            ]}
            submit={(b) => api.post(`/platform/enterprises/${enterprise.id}/dossiers`, b)}
            success="Dossier ouvert."
            confirmLabel="Créer le dossier"
            onDone={() => reload()}
          >
            Nouveau dossier
          </FormButton>
        )}
      </div>
      {enterprise.cases.length ? (
        <ul className="min-h-0 flex-1 space-y-3 overflow-y-auto p-4">
          {enterprise.cases.map((c) => (
            <CaseCard key={c.id} dossier={c} reload={reload} />
          ))}
        </ul>
      ) : (
        <p className="p-6 text-center text-sm text-fg-muted">Aucun dossier ouvert pour l’instant.</p>
      )}
      <p className="flex items-center gap-2 border-t border-line px-5 py-2.5 text-xs text-fg-muted">
        <ShieldCheck className="size-4 text-accent" aria-hidden />
        Chaque ouverture d’un dossier est inscrite au journal de l’entreprise.
      </p>
      <ConfirmDialog
        open={asking}
        title={active ? 'Suspendre l’accès' : 'Réactiver l’accès'}
        confirmLabel={active ? 'Suspendre' : 'Réactiver'}
        busy={busy}
        onConfirm={() => void toggle()}
        onClose={() => setAsking(false)}
      >
        {active
          ? `L’administrateur de ${enterprise.name} sera déconnecté et ne pourra plus se connecter.`
          : `L’administrateur de ${enterprise.name} pourra de nouveau se connecter.`}
      </ConfirmDialog>
    </Card>
  );
}

export function EnterprisesPanel() {
  const state = useApi<Enterprise[]>('/platform/enterprises');
  const [picked, setPicked] = useState<string | null>(null);
  const [filter, setFilter] = useState('');
  const add = (
    <FormButton
      title="Ajouter une entreprise"
      intro="Son administrateur créera ses dossiers d’étude et ajoutera son équipe."
      icon={<Plus className="size-4" />}
      className="w-full justify-center"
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
  );
  return (
    <div className="flex min-h-0 flex-1 flex-col [&>div]:flex [&>div]:min-h-0 [&>div]:flex-1 [&>div]:flex-col">
      <Async state={state}>
        {(rows) => {
          const current = rows.find((e) => e.id === picked) ?? rows[0];
          return (
            <div className="flex min-h-0 flex-1 flex-col gap-4">
              <Hero rows={rows} />
              <div className="grid min-h-0 flex-1 gap-4 lg:grid-cols-[19rem_minmax(0,1fr)] lg:grid-rows-[minmax(0,1fr)]">
                <Card className="flex min-h-0 flex-col p-3">
                  {add}
                  {rows.length > 5 && (
                    <label className="relative mt-3 block shrink-0">
                      <span className="sr-only">Rechercher une entreprise</span>
                      <Search
                        className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-fg-subtle"
                        aria-hidden
                      />
                      <Input
                        value={filter}
                        onChange={(e) => setFilter(e.target.value)}
                        placeholder="Rechercher une entreprise…"
                        className="w-full pl-9"
                      />
                    </label>
                  )}
                  <ul className="mt-3 max-h-96 min-h-0 flex-1 space-y-2 overflow-y-auto pr-1 lg:max-h-none">
                    {rows
                      .filter((e) => e.name.toLowerCase().includes(filter.trim().toLowerCase()))
                      .map((e) => (
                        <li key={e.id}>
                          <button
                            type="button"
                            aria-pressed={current?.id === e.id}
                            onClick={() => setPicked(e.id)}
                            className={`flex w-full items-center gap-3 rounded-2xl border px-3 py-2.5 text-left transition hover:border-accent ${current?.id === e.id ? 'border-accent bg-accent/10' : 'border-line'}`}
                          >
                            <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-[image:var(--qairos-action)] text-sm font-bold text-white">
                              {initials(e.name)}
                            </span>
                            <span className="min-w-0 flex-1">
                              <span className="block truncate text-sm font-semibold text-fg">{e.name}</span>
                              <span className="block text-xs text-fg-muted">
                                {e.cases.length} dossier(s) · {everyone(e).length} compte(s)
                              </span>
                            </span>
                            <span
                              className={`size-2.5 shrink-0 rounded-full ${e.admin.active ? 'bg-success' : 'bg-danger'}`}
                              title={e.admin.active ? 'Accès actif' : 'Accès suspendu'}
                            />
                          </button>
                        </li>
                      ))}
                  </ul>
                </Card>
                {current ? (
                  <Detail key={current.id} enterprise={current} reload={state.reload} />
                ) : (
                  <Card className="p-10 text-center text-fg-muted">
                    Créez votre première entreprise pour ouvrir un dossier.
                  </Card>
                )}
              </div>
            </div>
          );
        }}
      </Async>
    </div>
  );
}
