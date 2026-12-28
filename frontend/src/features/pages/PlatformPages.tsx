import { useState } from 'react';
import { api } from '../../services/api';
import { useAuth } from '../auth/AuthContext';
import { useToast } from '../../components/ui/Toast';
import { Button } from '../../components/ui/Button';
import { FormButton, options } from '../../components/blocks/FormDialog';
import { Modal } from '../../components/ui/Overlay';
import { waitTask } from '../../services/api';
import { Fragment } from 'react';
import {
  Bell,
  Check,
  KeyRound,
  ListChecks,
  ScrollText,
  Users,
  Wrench,
  CheckCheck,
  Hourglass,
  TriangleAlert,
  Footprints,
  Activity,
  MapPin,
  UserCheck,
  UserX,
  Radar,
  Ban,
  RadioTower,
  PackageOpen,
  Plug,
  ShieldCheck,
} from 'lucide-react';
import { DataTable, type Column } from '../../components/blocks/DataTable';
import { Async } from '../../components/ui/Async';
import { Badge, type Tone } from '../../components/ui/Badge';
import { Card, CardHeader } from '../../components/ui/Card';
import { PageHeader } from '../../components/ui/PageHeader';
import { useApi } from '../../hooks/useApi';
import { formatDate, timeAgo } from '../../services/format';
import { ROLE_LABEL, type Role } from '../../types/api';

/* ---------------------------------------------------------------- Journal d'audit */
interface AuditEntry {
  id: string;
  user_id: string | null;
  action: string;
  entity_type: string | null;
  entity_id: string | null;
  ip: string | null;
  created_at: string;
}

export function AuditLogPage() {
  const state = useApi<AuditEntry[]>('/audit-log?limit=500');
  const { can } = useAuth();
  const users = useApi<{ id: string; full_name: string }[]>(can('users.manage') ? '/users' : null);
  const name = (id: string | null) =>
    id ? (users.data?.find((u) => u.id === id)?.full_name ?? id.slice(0, 8)) : 'Système';
  const columns: Column<AuditEntry>[] = [
    {
      key: 'date',
      header: 'Date',
      sort: (a, b) => a.created_at.localeCompare(b.created_at),
      render: (e) => formatDate(e.created_at),
    },
    { key: 'user', header: 'Utilisateur', render: (e) => name(e.user_id) },
    {
      key: 'action',
      header: 'Action',
      sort: (a, b) => a.action.localeCompare(b.action),
      render: (e) => <span className="font-mono text-xs font-semibold text-fg">{e.action}</span>,
    },
    {
      key: 'entity',
      header: 'Objet',
      render: (e) => (e.entity_type ? <span className="text-fg-muted">{e.entity_type}</span> : '—'),
    },
    {
      key: 'ip',
      header: 'Adresse IP',
      render: (e) => <span className="font-mono text-xs text-fg-subtle">{e.ip ?? '—'}</span>,
    },
  ];
  return (
    <>
      <PageHeader
        icon={<ScrollText className="size-7" />}
        title="Journal d’audit"
        description="Chaque action sensible laisse une trace : qui, quoi et quand."
        live
      />
      <Async state={state}>
        {(rows) => (
          <Card>
            <DataTable
              rows={rows}
              columns={columns}
              label="Journal d’audit"
              insights={(all) => [
                {
                  label: 'Traces affichées',
                  value: all.length,
                  hint: 'actions horodatées',
                  icon: <Footprints />,
                },
                {
                  label: 'Acteurs',
                  value: new Set(all.map((e) => e.user_id).filter(Boolean)).size,
                  hint: 'utilisateurs à l’origine',
                  icon: <Users />,
                },
                {
                  label: 'Dernière 24 h',
                  value: all.filter((e) => Date.now() - Date.parse(e.created_at) < 86_400_000).length,
                  hint: 'activité récente',
                  icon: <Activity />,
                  ratio:
                    all.filter((e) => Date.now() - Date.parse(e.created_at) < 86_400_000).length / all.length,
                },
                {
                  label: 'Adresses sources',
                  value: new Set(all.map((e) => e.ip).filter(Boolean)).size,
                  hint: 'points de connexion',
                  icon: <MapPin />,
                },
              ]}
              facets={[
                { label: 'Utilisateur', value: (e) => e.user_id, text: name },
                { label: 'Objet', value: (e) => e.entity_type },
                { label: 'Action', value: (e) => e.action },
              ]}
              getId={(e) => e.id}
              pageSize={15}
              searchText={(e) => `${e.action} ${e.entity_type ?? ''} ${name(e.user_id)} ${e.ip ?? ''}`}
              searchPlaceholder="Rechercher une action, un utilisateur…"
              empty="Aucune entrée."
            />
          </Card>
        )}
      </Async>
    </>
  );
}

/* ---------------------------------------------------------------- Utilisateurs */
interface UserRow {
  id: string;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  last_login_at: string | null;
}

const roleOptions = options(
  ['admin', 'rssi', 'analyst', 'auditor', 'executive'].map((r): [string, string] => [
    r,
    (ROLE_LABEL as Record<string, string>)[r] ?? r,
  ]),
);

export function UsersPage() {
  const state = useApi<UserRow[]>('/users');
  const { can } = useAuth();
  const columns: Column<UserRow>[] = [
    {
      key: 'name',
      header: 'Utilisateur',
      sort: (a, b) => a.full_name.localeCompare(b.full_name),
      render: (u) => (
        <div>
          <p className="font-semibold text-fg">{u.full_name}</p>
          <p className="text-[11px] text-fg-subtle">{u.email}</p>
        </div>
      ),
    },
    {
      key: 'role',
      header: 'Rôle',
      sort: (a, b) => a.role.localeCompare(b.role),
      render: (u) => (
        <Badge tone={u.role === 'ai_service' ? 'primary' : 'accent'}>{ROLE_LABEL[u.role] ?? u.role}</Badge>
      ),
    },
    {
      key: 'st',
      header: 'Statut',
      render: (u) =>
        u.is_active ? (
          <Badge tone="success" dot>
            Actif
          </Badge>
        ) : (
          <Badge tone="neutral">Désactivé</Badge>
        ),
    },
    {
      key: 'last',
      header: 'Dernière connexion',
      sort: (a, b) => (a.last_login_at ?? '').localeCompare(b.last_login_at ?? ''),
      render: (u) => (u.last_login_at ? timeAgo(u.last_login_at) : 'jamais'),
    },
    {
      key: 'act',
      header: '',
      render: (u) =>
        can('users.manage') && (
          <FormButton
            title={`Modifier ${u.full_name}`}
            variant="ghost"
            size="sm"
            fields={[
              { name: 'full_name', label: 'Nom complet', required: true, minLength: 2, initial: u.full_name },
              {
                name: 'role',
                label: 'Rôle',
                type: 'select',
                required: true,
                options: roleOptions,
                initial: u.role,
              },
              { name: 'is_active', label: 'Compte actif', type: 'checkbox', initial: u.is_active },
              {
                name: 'password',
                label: 'Nouveau mot de passe (facultatif)',
                type: 'password',
                minLength: 12,
              },
            ]}
            submit={(b) => api.patch(`/users/${u.id}`, b)}
            onDone={() => state.reload()}
          >
            Modifier
          </FormButton>
        ),
    },
  ];
  return (
    <>
      <PageHeader
        icon={<Users className="size-7" />}
        title="Utilisateurs"
        description="La bonne personne, le bon accès : pilotez vos équipes en toute sérénité."
        live
        actions={
          can('users.manage') && (
            <FormButton
              title="Nouvel utilisateur"
              fields={[
                { name: 'full_name', label: 'Nom complet', required: true, minLength: 2 },
                { name: 'email', label: 'Adresse e-mail', type: 'email', required: true },
                { name: 'role', label: 'Rôle', type: 'select', required: true, options: roleOptions },
                {
                  name: 'password',
                  label: 'Mot de passe initial',
                  type: 'password',
                  required: true,
                  minLength: 12,
                },
              ]}
              submit={(b) => api.post('/users', b)}
              success="Compte créé."
              confirmLabel="Créer"
              onDone={() => state.reload()}
            >
              Nouvel utilisateur
            </FormButton>
          )
        }
      />
      <Async state={state}>
        {(rows) => (
          <Card>
            <DataTable
              rows={rows}
              columns={columns}
              label="Utilisateurs"
              insights={(all) => [
                {
                  label: 'Comptes actifs',
                  value: all.filter((u) => u.is_active).length,
                  hint: `sur ${all.length} compte(s)`,
                  icon: <UserCheck />,
                  ratio: all.filter((u) => u.is_active).length / all.length,
                  tone: 'good',
                },
                {
                  label: 'Rôles représentés',
                  value: new Set(all.map((u) => u.role)).size,
                  hint: 'séparation des tâches',
                  icon: <Users />,
                },
                {
                  label: 'Jamais connectés',
                  value: all.filter((u) => !u.last_login_at).length,
                  hint: 'comptes à vérifier',
                  icon: <UserX />,
                  ratio: all.filter((u) => !u.last_login_at).length / all.length,
                  tone: all.some((u) => !u.last_login_at) ? 'warn' : 'good',
                },
              ]}
              facets={[
                { label: 'Rôle', value: (u) => u.role, text: (v) => ROLE_LABEL[v as Role] ?? v },
                { label: 'Compte', value: (u) => (u.is_active ? 'Actif' : 'Désactivé') },
              ]}
              getId={(u) => u.id}
              searchText={(u) => `${u.full_name} ${u.email} ${u.role}`}
              searchPlaceholder="Rechercher un utilisateur…"
              empty="Aucun utilisateur."
            />
          </Card>
        )}
      </Async>
    </>
  );
}

/* ---------------------------------------------------------------- Rôles et permissions */
interface Matrix {
  roles: string[];
  permissions: { code: string; label: string; human_only: boolean }[];
  grants: Record<string, string[]>;
}

export function RolesPage() {
  const state = useApi<Matrix>('/roles/matrix');
  return (
    <>
      <PageHeader
        icon={<KeyRound className="size-7" />}
        title="Rôles et permissions"
        description="Le bon accès à la bonne personne : chaque décision sensible a son garant."
        live
      />
      <Async state={state}>
        {(m) => (
          <Card>
            <CardHeader
              title="Matrice des permissions"
              subtitle={`${m.permissions.length} permissions · ${m.roles.length} rôles`}
            />
            <div className="overflow-x-auto">
              <table
                className="w-full min-w-[720px] border-collapse text-sm"
                aria-label="Matrice des permissions"
              >
                <thead>
                  <tr>
                    <th className="border-b border-line bg-surface-2/60 px-4 py-2.5 text-left text-[11px] font-semibold tracking-wider text-fg-subtle uppercase">
                      Permission
                    </th>
                    {m.roles.map((r) => (
                      <th
                        key={r}
                        className="border-b border-line bg-surface-2/60 px-3 py-2.5 text-center text-[11px] font-semibold tracking-wider text-fg-subtle uppercase"
                      >
                        {ROLE_LABEL[r as Role] ?? r}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {m.permissions.map((p) => (
                    <Fragment key={p.code}>
                      <tr>
                        <td className="border-b border-line/70 px-4 py-2.5">
                          <p className="text-fg">
                            {p.label} {p.human_only && <Badge tone="warning">signature requise</Badge>}
                          </p>
                          <p className="font-mono text-[11px] text-fg-subtle">{p.code}</p>
                        </td>
                        {m.roles.map((r) => (
                          <td key={r} className="border-b border-line/70 px-3 py-2.5 text-center">
                            {m.grants[p.code]?.includes(r) ? (
                              <Check className="mx-auto size-4 text-success" aria-label="accordée" />
                            ) : (
                              <span className="text-fg-subtle/50" aria-label="non accordée">
                                ·
                              </span>
                            )}
                          </td>
                        ))}
                      </tr>
                    </Fragment>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        )}
      </Async>
    </>
  );
}

/* ---------------------------------------------------------------- Notifications (événements du système) */
interface DomainEvent {
  id: string;
  created_at: string;
  kind: string;
  entity_type: string | null;
  processed_at: string | null;
  attempts: number;
  error: string | null;
}
interface EventStats {
  pending: number;
  failed: number;
  processed: number;
}

export function NotificationsPage() {
  const state = useApi<DomainEvent[]>('/events?limit=200');
  const stats = useApi<EventStats>('/events/stats');
  const status = (e: DomainEvent): [string, Tone] =>
    e.error ? ['Échec', 'danger'] : e.processed_at ? ['Traité', 'success'] : ['En attente', 'warning'];
  const columns: Column<DomainEvent>[] = [
    {
      key: 'date',
      header: 'Date',
      sort: (a, b) => a.created_at.localeCompare(b.created_at),
      render: (e) => formatDate(e.created_at),
    },
    {
      key: 'kind',
      header: 'Événement',
      sort: (a, b) => a.kind.localeCompare(b.kind),
      render: (e) => <span className="font-mono text-xs font-semibold text-fg">{e.kind}</span>,
    },
    { key: 'ent', header: 'Objet', render: (e) => e.entity_type ?? '—' },
    {
      key: 'st',
      header: 'Traitement',
      render: (e) => {
        const [l, t] = status(e);
        return (
          <Badge tone={t} dot title={e.error ?? undefined}>
            {l}
          </Badge>
        );
      },
    },
    { key: 'att', header: 'Tentatives', render: (e) => e.attempts },
  ];
  return (
    <>
      <PageHeader
        icon={<Bell className="size-7" />}
        title="Notifications"
        description="Restez informé au bon moment de ce qui demande votre attention."
        live
      />
      <Async state={state}>
        {(rows) => (
          <Card>
            <DataTable
              rows={rows}
              columns={columns}
              label="Événements"
              insights={() => [
                {
                  label: 'Traités',
                  value: stats.data?.processed ?? '—',
                  hint: 'notifications distribuées',
                  icon: <CheckCheck />,
                  tone: 'good',
                },
                {
                  label: 'En file',
                  value: stats.data?.pending ?? '—',
                  hint: 'en attente de traitement',
                  icon: <Hourglass />,
                  tone: stats.data?.pending ? 'warn' : 'good',
                },
                {
                  label: 'En échec',
                  value: stats.data?.failed ?? '—',
                  hint: 'à relancer',
                  icon: <TriangleAlert />,
                  tone: stats.data?.failed ? 'bad' : 'good',
                },
              ]}
              facets={[
                { label: 'Type', value: (e) => e.kind },
                {
                  label: 'État',
                  value: (e) => (e.error ? 'En échec' : e.processed_at ? 'Traité' : 'En attente'),
                },
              ]}
              getId={(e) => e.id}
              pageSize={15}
              searchText={(e) => `${e.kind} ${e.entity_type ?? ''}`}
              searchPlaceholder="Rechercher un événement…"
              empty="Aucun événement."
            />
          </Card>
        )}
      </Async>
    </>
  );
}

/* ---------------------------------------------------------------- État des outils : agents de scan */
interface Agent {
  id: string;
  name: string;
  token_hint: string;
  allowed_tools: string[];
  revoked_at: string | null;
  last_seen_at: string | null;
  last_ip: string | null;
  version: string | null;
  hostname: string | null;
}

const SCAN_TOOLS = ['nmap_scan', 'lynis_audit', 'openscap_scan'];
const SCAN_LABEL: Record<string, string> = {
  nmap_scan: 'Ports et services',
  lynis_audit: 'Durcissement du système',
  openscap_scan: 'Conformité de configuration',
};
const SCAN_STATUS: Record<string, [string, Tone]> = {
  pending_approval: ['Attend un second regard', 'warning'],
  approved: ['Autorisé, en file', 'accent'],
  running: ['En cours', 'accent'],
  succeeded: ['Terminé', 'success'],
  failed: ['Échec', 'danger'],
  rejected: ['Refusé', 'neutral'],
  cancelled: ['Annulé', 'neutral'],
  done: ['Terminé', 'success'],
};
/** Les sources que la plateforme sait lire, regroupées par ce qu'elles révèlent. */
const SOURCES = [
  { icon: Radar, title: 'Réseau et exposition', tools: 'Nmap · Amass · SpiderFoot' },
  { icon: ShieldCheck, title: 'Systèmes et conformité', tools: 'Lynis · OpenSCAP' },
  { icon: PackageOpen, title: 'Code et conteneurs', tools: 'Trivy · SonarCloud · Gitleaks' },
  { icon: Plug, title: 'Web et infrastructure', tools: 'ZAP · Checkov · SARIF' },
];
interface ScanJob {
  id: string;
  tool: string;
  target: string;
  status: string;
  requested_by: string | null;
  created_at?: string;
}
const SCAN_ICON: Record<string, typeof Radar> = {
  nmap_scan: Radar,
  lynis_audit: ShieldCheck,
  openscap_scan: ListChecks,
};

function ScanJobs() {
  const jobs = useApi<ScanJob[]>('/scan-jobs', { pollMs: 15000 });
  const scopes = useApi<{ id: string; name: string }[]>('/scopes');
  const { can, user } = useAuth();
  const toast = useToast();
  const act = (id: string, action: string) =>
    void api
      .post(`/scan-jobs/${id}/${action}`)
      .then(() => jobs.reload())
      .catch((e: Error) => toast.show('error', e.message));
  if (!can('collection.run')) return null;
  // Un même examen relancé ne fait qu'une carte ; ce qui attend une décision reste seul.
  const open = (j: ScanJob) => ['pending_approval', 'approved', 'running'].includes(j.status);
  const groups = new Map<string, ScanJob[]>();
  for (const j of jobs.data ?? []) {
    const key = open(j) ? j.id : `${j.tool}|${j.status}`;
    groups.set(key, [...(groups.get(key) ?? []), j]);
  }
  const rows = [...groups.values()].map((g) => ({ ...(g[0] as ScanJob), runs: g.length }));
  return (
    <Card className="mb-4 grid overflow-hidden lg:grid-cols-[21rem_minmax(0,1fr)]">
      <div className="relative flex flex-col items-center justify-center overflow-hidden bg-[linear-gradient(150deg,#14254f,#173b70_50%,#127a78)] px-6 py-6 text-center text-white">
        <span
          className="scan-radar relative flex size-24 items-center justify-center rounded-full"
          aria-hidden
        >
          <span className="scan-ring absolute inset-0 rounded-full border border-white/40" />
          <span className="scan-ring scan-ring-late absolute inset-0 rounded-full border border-white/40" />
          <span className="scan-sweep absolute inset-1 rounded-full" />
          <Radar className="relative size-10" />
        </span>
        <h2 className="mt-3 text-xl font-bold">Voyez avant l’attaquant</h2>
        <p className="mt-1 text-sm text-white/80">
          Vous ciblez, un second responsable autorise, l’agent exécute.
        </p>
        <FormButton
          title="Lancer un scan maîtrisé"
          intro="Le scan ne part qu’après approbation par une autre personne."
          variant="primary"
          icon={<Radar className="size-6" />}
          className="scan-launch relative mt-4 w-full max-w-64 justify-center rounded-full py-4 text-lg font-bold"
          fields={[
            {
              name: 'scope_id',
              label: 'Périmètre',
              type: 'select',
              required: true,
              options: (scopes.data ?? []).map((x) => ({ value: x.id, label: x.name })),
            },
            {
              name: 'tool',
              label: 'Que voulez-vous examiner ?',
              type: 'select',
              required: true,
              options: options(SCAN_TOOLS.map((t) => [t, SCAN_LABEL[t] ?? t] as [string, string])),
            },
            { name: 'target', label: 'Cible (dans le périmètre)', required: true },
          ]}
          submit={(b) => api.post('/scan-jobs', b)}
          success="Scan programmé : il attend une approbation."
          confirmLabel="Programmer"
          onDone={() => jobs.reload()}
        >
          Lancer un scan
        </FormButton>
      </div>
      <div className="min-w-0 p-4">
        <h3 className="mb-3 text-sm font-bold text-fg">Scans maîtrisés</h3>
        <ul className="fx-stagger max-h-72 space-y-2.5 overflow-y-auto text-sm">
          {rows.map((j) => {
            const [label, tone] = SCAN_STATUS[j.status] ?? [j.status, 'neutral' as Tone];
            const Icon = SCAN_ICON[j.tool] ?? Radar;
            const mine = j.requested_by === user?.id;
            return (
              <li
                key={j.id}
                className="flex flex-wrap items-center gap-3 rounded-2xl border border-line bg-surface-2/50 px-3 py-3 transition hover:border-accent hover:shadow-md"
              >
                <span className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-[image:var(--qairos-action)] text-white">
                  <Icon className="size-5" aria-hidden />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block font-semibold text-fg">{SCAN_LABEL[j.tool] ?? j.tool}</span>
                  {j.created_at && (
                    <span className="block text-xs text-fg-muted">
                      {j.runs > 1 ? `${j.runs} passages · dernier le ` : ''}
                      {formatDate(j.created_at)}
                    </span>
                  )}
                </span>
                <Badge tone={tone} dot>
                  {label}
                </Badge>
                {j.status === 'pending_approval' && can('scans.approve') && !mine && (
                  <>
                    <Button size="sm" variant="primary" onClick={() => act(j.id, 'approve')}>
                      Approuver
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => act(j.id, 'reject')}>
                      Refuser
                    </Button>
                  </>
                )}
                {['pending_approval', 'approved'].includes(j.status) && (
                  <Button size="sm" variant="ghost" onClick={() => act(j.id, 'cancel')}>
                    Annuler
                  </Button>
                )}
              </li>
            );
          })}
          {rows.length === 0 && (
            <li className="py-6 text-center text-fg-muted">Votre premier scan apparaîtra ici.</li>
          )}
        </ul>
      </div>
    </Card>
  );
}

export function AgentsPage() {
  const state = useApi<Agent[]>('/scanner-agents');
  const { can } = useAuth();
  const toast = useToast();
  const [token, setToken] = useState('');
  const revoke = (id: string) =>
    void api
      .post(`/scanner-agents/${id}/revoke`)
      .then(() => state.reload())
      .catch((e: Error) => toast.show('error', e.message));
  const columns: Column<Agent>[] = [
    {
      key: 'name',
      header: 'Agent',
      sort: (a, b) => a.name.localeCompare(b.name),
      render: (a) => (
        <div>
          <p className="font-semibold text-fg">{a.name}</p>
          <p className="text-[11px] text-fg-subtle">
            {a.hostname ?? '—'}
            {a.version ? ` · v${a.version}` : ''}
          </p>
        </div>
      ),
    },
    {
      key: 'tools',
      header: 'Outils autorisés',
      render: (a) => (
        <div className="flex flex-wrap gap-1">
          {a.allowed_tools.map((t) => (
            <Badge key={t} tone="accent">
              {t}
            </Badge>
          ))}
        </div>
      ),
    },
    {
      key: 'seen',
      header: 'Dernier signe de vie',
      sort: (a, b) => (a.last_seen_at ?? '').localeCompare(b.last_seen_at ?? ''),
      render: (a) =>
        a.last_seen_at ? `${timeAgo(a.last_seen_at)}${a.last_ip ? ` · ${a.last_ip}` : ''}` : 'jamais',
    },
    {
      key: 'st',
      header: 'Statut',
      render: (a) =>
        a.revoked_at ? (
          <Badge tone="danger" dot>
            Révoqué
          </Badge>
        ) : a.last_seen_at ? (
          <Badge tone="success" dot>
            Enregistré
          </Badge>
        ) : (
          <Badge tone="neutral">Jamais connecté</Badge>
        ),
    },
    {
      key: 'act',
      header: '',
      render: (a) =>
        !a.revoked_at && (
          <Button size="sm" variant="danger" onClick={() => revoke(a.id)}>
            Révoquer
          </Button>
        ),
    },
  ];
  return (
    <>
      <PageHeader
        icon={<Wrench className="size-7" />}
        title="Agents de scan"
        description="Des scans maîtrisés : périmètre autorisé, double validation, zéro commande libre."
        live
        actions={
          can('agents.manage') && (
            <FormButton
              title="Enregistrer un agent"
              fields={[
                { name: 'name', label: 'Nom de l’agent', required: true, minLength: 2 },
                {
                  name: 'tools',
                  label: 'Outils autorisés (un par ligne)',
                  type: 'lines',
                  required: true,
                  initial: SCAN_TOOLS.join('\n'),
                },
              ]}
              submit={(b) => api.post<{ token: string }>('/scanner-agents', b)}
              onDone={async (r) => {
                setToken((r as { token: string }).token);
                await state.reload();
              }}
            >
              Nouvel agent
            </FormButton>
          )
        }
      />
      <Modal open={!!token} title="Jeton de l’agent" onClose={() => setToken('')}>
        <p className="mb-2 text-sm text-fg-muted">
          Affiché une seule fois : copiez-le dans le fichier de jeton de l’agent.
        </p>
        <code className="block rounded-lg bg-surface-2 p-3 text-xs break-all text-fg">{token}</code>
      </Modal>
      <Async state={state}>
        {(rows) => (
          <Card>
            <DataTable
              rows={rows}
              columns={columns}
              label="Agents de scan"
              insights={(all) => [
                {
                  label: 'Agents autorisés',
                  value: all.filter((a) => !a.revoked_at).length,
                  hint: 'peuvent recevoir des scans',
                  icon: <Radar />,
                  ratio: all.filter((a) => !a.revoked_at).length / all.length,
                  tone: 'good',
                },
                {
                  label: 'Révoqués',
                  value: all.filter((a) => !!a.revoked_at).length,
                  hint: 'accès retiré',
                  icon: <Ban />,
                  ratio: all.filter((a) => !!a.revoked_at).length / all.length,
                },
                {
                  label: 'Dernier signal',
                  value: all.some((a) => a.last_seen_at)
                    ? new Date(
                        Math.max(...all.map((a) => Date.parse(a.last_seen_at ?? '1970-01-01'))),
                      ).toLocaleDateString('fr-FR')
                    : '—',
                  hint: 'agent vu le plus récemment',
                  icon: <RadioTower />,
                },
              ]}
              facets={[{ label: 'État', value: (a) => (a.revoked_at ? 'Révoqué' : 'Autorisé') }]}
              getId={(a) => a.id}
              searchText={(a) => `${a.name} ${a.hostname ?? ''}`}
              searchPlaceholder="Rechercher un agent…"
              empty="Aucun agent enregistré. Voir docs/KALI_AGENT_GUIDE.md."
            />
          </Card>
        )}
      </Async>
    </>
  );
}

/* ---------------------------------------------------------------- Imports (tâches de collecte) */
interface ImportBatch {
  id: string;
  created_at: string;
  tool: string;
  status: string | null;
  files_total: number;
  files_ok: number;
  files_failed: number;
  files_skipped: number;
  error: string | null;
  finished_at: string | null;
}
const IMPORT_STATUS: Record<string, [string, Tone]> = {
  succeeded: ['Terminé', 'success'],
  success: ['Terminé', 'success'],
  running: ['En cours', 'accent'],
  pending: ['En file', 'neutral'],
  failed: ['Échec', 'danger'],
  partial: ['Partiel', 'warning'],
};

export function ImportsPage() {
  const state = useApi<ImportBatch[]>('/imports');
  const scopes = useApi<{ id: string; name: string }[]>('/scopes');
  const { can } = useAuth();
  const columns: Column<ImportBatch>[] = [
    {
      key: 'date',
      header: 'Date',
      sort: (a, b) => a.created_at.localeCompare(b.created_at),
      render: (i) => formatDate(i.created_at),
    },
    {
      key: 'tool',
      header: 'Outil',
      sort: (a, b) => a.tool.localeCompare(b.tool),
      render: (i) => <Badge tone="accent">{i.tool}</Badge>,
    },
    {
      key: 'st',
      header: 'Statut',
      render: (i) => {
        const [l, t] = IMPORT_STATUS[i.status ?? ''] ?? [i.status ?? '—', 'neutral' as Tone];
        return (
          <Badge tone={t} dot title={i.error ?? undefined}>
            {l}
          </Badge>
        );
      },
    },
    {
      key: 'files',
      header: 'Fichiers',
      render: (i) => (
        <span className="text-fg-muted">
          {i.files_ok}/{i.files_total} importés{i.files_failed ? ` · ${i.files_failed} en échec` : ''}
          {i.files_skipped ? ` · ${i.files_skipped} ignorés` : ''}
        </span>
      ),
    },
    { key: 'end', header: 'Terminé le', render: (i) => formatDate(i.finished_at) },
  ];
  return (
    <>
      <PageHeader
        icon={<ListChecks className="size-7" />}
        title="Imports et tâches"
        description="Vos outils parlent enfin la même langue : importez leurs rapports, gardez leur provenance."
        live
        actions={
          can('collection.run') && (
            <FormButton
              title="Importer un paquet de rapports"
              intro="Archive ZIP contenant manifest.json et les rapports des outils. Les fichiers sont traités comme des données non fiables."
              fields={[
                {
                  name: 'scope_id',
                  label: 'Périmètre',
                  type: 'select',
                  required: true,
                  options: (scopes.data ?? []).map((x) => ({ value: x.id, label: x.name })),
                },
                { name: 'file', label: 'Paquet ZIP', type: 'file', accept: '.zip', required: true },
              ]}
              submit={async (b) => {
                const out = await api.post<{ task_id?: string; id?: string }>('/imports/packages', b);
                const task = out.task_id ?? out.id;
                if (task) await waitTask(task);
                await api.post('/findings/evaluate');
              }}
              success="Paquet importé et vulnérabilités recalculées."
              confirmLabel="Importer"
              onDone={() => state.reload()}
            >
              Importer un paquet
            </FormButton>
          )
        }
      />
      <section className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4" aria-label="Sources reconnues">
        {SOURCES.map(({ icon: Icon, title, tools }) => (
          <div
            key={title}
            className="flex items-center gap-3 rounded-3xl border border-line bg-surface p-4 transition hover:-translate-y-1 hover:shadow-lg"
          >
            <span className="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-[linear-gradient(130deg,#173b70,#127a78)] text-white">
              <Icon className="size-5" aria-hidden />
            </span>
            <span className="min-w-0">
              <span className="block text-sm font-bold text-fg">{title}</span>
              <span className="block text-xs text-fg-muted">{tools}</span>
            </span>
          </div>
        ))}
      </section>
      <ScanJobs />
      <Async state={state}>
        {(rows) => (
          <Card>
            <DataTable
              rows={rows}
              columns={columns}
              label="Imports"
              insights={(all) => [
                { label: 'Lots reçus', value: all.length, hint: 'rapports d’outils', icon: <PackageOpen /> },
                {
                  label: 'Fichiers intégrés',
                  value: all.reduce((t, i) => t + i.files_ok, 0),
                  hint: 'analysés avec succès',
                  icon: <CheckCheck />,
                  ratio:
                    all.reduce((t, i) => t + i.files_ok, 0) /
                    (all.reduce((t, i) => t + i.files_total, 0) || 1),
                  tone: 'good',
                },
                {
                  label: 'Fichiers refusés',
                  value: all.reduce((t, i) => t + i.files_failed, 0),
                  hint: 'format ou contenu rejeté',
                  icon: <TriangleAlert />,
                  tone: all.some((i) => i.files_failed) ? 'warn' : 'good',
                },
                {
                  label: 'Outils sources',
                  value: new Set(all.map((i) => i.tool)).size,
                  hint: 'connecteurs utilisés',
                  icon: <Plug />,
                },
              ]}
              facets={[
                { label: 'Outil', value: (i) => i.tool },
                { label: 'Statut', value: (i) => i.status, text: (v) => IMPORT_STATUS[v]?.[0] ?? v },
              ]}
              getId={(i) => i.id}
              pageSize={15}
              searchText={(i) => `${i.tool} ${i.status ?? ''}`}
              searchPlaceholder="Rechercher un import…"
              empty="Aucun import."
            />
          </Card>
        )}
      </Async>
    </>
  );
}
