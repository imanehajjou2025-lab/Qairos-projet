import { Building2, FolderKanban, Plus, Search, ShieldCheck, UserCheck, Users } from 'lucide-react';
import { useState } from 'react';
import { FormButton } from '../../components/blocks/FormDialog';
import { Async } from '../../components/ui/Async';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Card } from '../../components/ui/Card';
import { Input } from '../../components/ui/Form';
import { ConfirmDialog } from '../../components/ui/Overlay';
import { useToast } from '../../components/ui/Toast';
import { useApi } from '../../hooks/useApi';
import { api } from '../../services/api';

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

function Summary({ rows }: { rows: Enterprise[] }) {
  const accounts = rows.flatMap(everyone);
  const tiles = [
    { label: 'Entreprises', value: rows.length, icon: Building2 },
    { label: 'Dossiers ouverts', value: rows.reduce((t, e) => t + e.cases.length, 0), icon: FolderKanban },
    { label: 'Comptes', value: accounts.length, icon: Users },
    { label: 'Comptes actifs', value: accounts.filter((a) => a.active).length, icon: UserCheck },
  ];
  return (
    <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {tiles.map(({ label, value, icon: Icon }) => (
        <Card key={label} className="flex items-center gap-3 px-4 py-3">
          <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-[image:var(--qairos-action)] text-white">
            <Icon className="size-5" aria-hidden />
          </span>
          <div>
            <dd className="text-2xl leading-none font-black text-fg">{value}</dd>
            <dt className="mt-1 text-xs text-fg-muted">{label}</dt>
          </div>
        </Card>
      ))}
    </dl>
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

function Detail({ enterprise, reload }: { enterprise: Enterprise; reload: () => Promise<unknown> }) {
  const toast = useToast();
  // null : toute l'équipe ; sinon le dossier choisi.
  const [folder, setFolder] = useState<number | null>(null);
  const [query, setQuery] = useState('');
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const active = enterprise.admin.active;
  const team = folder === null ? everyone(enterprise) : (enterprise.cases[folder]?.accounts ?? []);
  const needle = query.trim().toLowerCase();
  const shown = team.filter((a) =>
    `${a.full_name} ${a.email} ${roleOf(a.role)[0]}`.toLowerCase().includes(needle),
  );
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
  const chip = (selected: boolean) =>
    `rounded-full px-3 py-1.5 text-xs font-semibold transition ${selected ? 'bg-[image:var(--qairos-action)] text-white' : 'border border-line text-fg-muted hover:border-accent hover:text-fg'}`;

  return (
    <Card className="flex min-w-0 flex-col overflow-hidden">
      <header className="flex flex-wrap items-center gap-3 bg-[linear-gradient(120deg,#14254f,#173b70_55%,#127a78)] px-5 py-4 text-white">
        <span className="flex size-12 shrink-0 items-center justify-center rounded-2xl bg-white/15 text-lg font-black">
          {initials(enterprise.name)}
        </span>
        <div className="min-w-0 flex-1">
          <h3 className="truncate text-lg font-bold">{enterprise.name}</h3>
          <p className="truncate text-xs text-white/75">
            {[enterprise.sector, `administrée par ${enterprise.admin.full_name}`].filter(Boolean).join(' · ')}
          </p>
        </div>
        <span className="rounded-full bg-surface">
          <Badge tone={active ? 'success' : 'danger'} dot>
            {active ? 'Accès actif' : 'Accès suspendu'}
          </Badge>
        </span>
        <Button size="sm" variant="secondary" onClick={() => setAsking(true)}>
          {active ? 'Suspendre' : 'Réactiver'}
        </Button>
      </header>
      <div className="flex flex-wrap items-center gap-2 border-b border-line px-5 py-3">
        <button
          type="button"
          aria-pressed={folder === null}
          className={chip(folder === null)}
          onClick={() => setFolder(null)}
        >
          Toute l’équipe · {everyone(enterprise).length}
        </button>
        {enterprise.cases.map((c, i) => (
          <button
            key={c.name}
            type="button"
            aria-pressed={folder === i}
            className={chip(folder === i)}
            onClick={() => setFolder(i)}
          >
            {c.name} · {c.accounts.length}
          </button>
        ))}
        <label className="relative ml-auto w-full sm:w-64">
          <span className="sr-only">Rechercher un compte</span>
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
      </div>
      {shown.length ? (
        <ul className="grid max-h-[max(14rem,calc(100vh-33rem))] content-start gap-2.5 overflow-y-auto p-4 sm:grid-cols-2">
          {shown.map((a) => (
            <AccountCard key={a.email} account={a} />
          ))}
        </ul>
      ) : (
        <p className="p-8 text-center text-sm text-fg-muted">
          {needle ? 'Aucun compte ne correspond.' : 'Aucun compte ajouté à ce dossier.'}
        </p>
      )}
      <p className="flex items-center gap-2 border-t border-line px-5 py-2.5 text-xs text-fg-muted">
        <ShieldCheck className="size-4 text-accent" aria-hidden />
        Vous voyez les comptes ; le contenu des dossiers de l’entreprise reste privé.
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
    <Async state={state}>
      {(rows) => {
        const current = rows.find((e) => e.id === picked) ?? rows[0];
        return (
          <div className="space-y-4">
            <Summary rows={rows} />
            <div className="grid items-start gap-4 lg:grid-cols-[19rem_minmax(0,1fr)]">
              <Card className="p-3">
                {add}
                <ul className="mt-3 space-y-2">
                  {rows.map((e) => (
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
                <Card className="p-10 text-center text-fg-muted">Aucune entreprise pour l’instant.</Card>
              )}
            </div>
          </div>
        );
      }}
    </Async>
  );
}
