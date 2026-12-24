import { useState } from 'react';
import { api } from '../../services/api';
import { useAuth } from '../auth/AuthContext';
import { useToast } from '../../components/ui/Toast';
import { Button } from '../../components/ui/Button';
import { FormButton, options } from '../../components/blocks/FormDialog';
import { Modal } from '../../components/ui/Overlay';
import { waitTask } from '../../services/api';
import { Fragment } from 'react';
import { Bell, Check, KeyRound, ListChecks, ScrollText, Users, Wrench } from 'lucide-react';
import { DataTable, type Column } from '../../components/blocks/DataTable';
import { KpiCard } from '../../components/blocks/KpiCard';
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
        description="Trace de toutes les actions sensibles de votre organisation : connexions, décisions humaines, scellements. Lecture seule."
        live
      />
      <Async state={state}>
        {(rows) => (
          <Card>
            <DataTable
              rows={rows}
              columns={columns}
              label="Journal d’audit"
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
        description="Comptes de l’organisation et rôles attribués. Un compte de service IA n’ouvre jamais de session par mot de passe."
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
        description="Matrice permission × rôle de votre organisation. Les permissions marquées « humain » ne sont jamais accordées au compte de service IA."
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
                            {p.label} {p.human_only && <Badge tone="warning">humain</Badge>}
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
        description="Événements métier émis par la plateforme (nouvelle preuve, risque accepté, évaluation terminée…) et leur état de traitement."
        live
      />
      <div className="mb-6 grid gap-4 sm:grid-cols-3">
        <KpiCard label="Traités" value={stats.data?.processed ?? '—'} tone="text-success" />
        <KpiCard
          label="En attente"
          value={stats.data?.pending ?? '—'}
          tone={stats.data?.pending ? 'text-warning' : 'text-fg'}
        />
        <KpiCard
          label="En échec"
          value={stats.data?.failed ?? '—'}
          tone={stats.data?.failed ? 'text-sev-critical' : 'text-success'}
        />
      </div>
      <Async state={state}>
        {(rows) => (
          <Card>
            <DataTable
              rows={rows}
              columns={columns}
              label="Événements"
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
interface ScanJob {
  id: string;
  tool: string;
  target: string;
  status: string;
  requested_by: string | null;
  created_at?: string;
}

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
  return (
    <Card className="mt-6">
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
        <h2 className="font-semibold text-fg">Scans demandés</h2>
        <FormButton
          title="Demander un scan"
          intro="Le scan ne part qu’après approbation par une autre personne."
          fields={[
            {
              name: 'scope_id',
              label: 'Périmètre',
              type: 'select',
              required: true,
              options: (scopes.data ?? []).map((x) => ({ value: x.id, label: x.name })),
            },
            { name: 'tool', label: 'Outil', type: 'select', required: true, options: options(SCAN_TOOLS) },
            { name: 'target', label: 'Cible (dans le périmètre)', required: true },
          ]}
          submit={(b) => api.post('/scan-jobs', b)}
          success="Scan demandé, en attente d’approbation."
          confirmLabel="Demander"
          onDone={() => jobs.reload()}
        >
          Demander un scan
        </FormButton>
      </div>
      <ul className="divide-y divide-line px-4 pb-3 text-sm">
        {(jobs.data ?? []).map((j) => (
          <li key={j.id} className="flex flex-wrap items-center gap-3 py-2">
            <Badge tone="accent">{j.tool}</Badge>
            <span className="font-mono text-xs text-fg">{j.target}</span>
            <span className="text-fg-muted">{j.status}</span>
            <span className="ml-auto flex gap-2">
              {j.status === 'pending_approval' && can('scans.approve') && j.requested_by !== user?.id && (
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
            </span>
          </li>
        ))}
        {jobs.data?.length === 0 && <li className="py-3 text-fg-muted">Aucun scan demandé.</li>}
      </ul>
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
        description="Agents (par exemple sur Kali) autorisés à exécuter une liste fixe d’outils sur un périmètre approuvé. Un job n’est lancé qu’après approbation par une autre personne."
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
        description="Historique des imports de rapports d’outils (Nmap, Trivy, Gitleaks, ZAP, Checkov…) : chaque import garde sa provenance, son empreinte et son résultat."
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
      <Async state={state}>
        {(rows) => (
          <Card>
            <DataTable
              rows={rows}
              columns={columns}
              label="Imports"
              getId={(i) => i.id}
              pageSize={15}
              searchText={(i) => `${i.tool} ${i.status ?? ''}`}
              searchPlaceholder="Rechercher un import…"
              empty="Aucun import."
            />
          </Card>
        )}
      </Async>
      <ScanJobs />
    </>
  );
}
