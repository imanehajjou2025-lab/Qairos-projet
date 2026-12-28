import { History, Workflow, Wrench, UserPlus, Eye, CheckCheck } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { DataTable, type Column } from '../../components/blocks/DataTable';
import { DetailHero, InfoGrid, Section, Steps, Timeline } from '../../components/blocks/Detail';
import { Drawer } from '../../components/blocks/Drawer';
import { Async } from '../../components/ui/Async';
import { Badge, type Tone } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Card, CardHeader } from '../../components/ui/Card';
import { Field, Input, Select } from '../../components/ui/Form';
import { PageHeader } from '../../components/ui/PageHeader';
import { useToast } from '../../components/ui/Toast';
import { useApi } from '../../hooks/useApi';
import { api, ApiError } from '../../services/api';
import { formatDate } from '../../services/format';
import { useAuth } from '../auth/AuthContext';

const EVENT_LABELS: Record<string, string> = {
  create: 'Action créée',
  assign: 'Affectée',
  submit: 'Soumise à vérification',
  verify: 'Vérifiée',
  reject: 'Correction refusée',
  close: 'Clôturée',
  reopen: 'Rouverte',
};

interface Remediation {
  id: string;
  title: string;
  description: string | null;
  status: string;
  effective_status: string;
  source: string;
  owner_id: string | null;
  due_date: string | null;
  decision_note: string | null;
  verification_method: string | null;
}

const STATUS: Record<string, [string, Tone]> = {
  applicable: ['À affecter', 'warning'],
  in_treatment: ['En traitement', 'info'],
  awaiting_validation: ['À vérifier', 'primary'],
  verified: ['Vérifiée', 'accent'],
  closed: ['Clôturée', 'success'],
  risk_accepted: ['Risque accepté', 'neutral'],
  not_applicable: ['Non applicable', 'neutral'],
  overdue: ['En retard', 'critical'],
};
const badge = (s: string) => {
  const [label, tone] = STATUS[s] ?? [s, 'neutral' as Tone];
  return (
    <Badge tone={tone} dot>
      {label}
    </Badge>
  );
};
/** Date seule (l’échéance n’a pas d’heure). */
const day = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString('fr-FR') : '—');
const message = (e: unknown) => (e instanceof ApiError ? e.detail : String(e));

/** Étape suivante du cycle. Le Core reste seul juge (rôle, séparation des tâches, preuves). */
function NextStep({ r, done }: { r: Remediation; done: () => Promise<void> }) {
  const { can } = useAuth();
  const users = useApi<{ id: string; full_name: string }[]>(
    r.status === 'applicable' && can('remediation.assign') ? '/remediations/assignees' : null,
  );
  const toast = useToast();
  const [text, setText] = useState('');
  const [owner, setOwner] = useState('');
  const [due, setDue] = useState('');
  const [method, setMethod] = useState('evidence');
  const [file, setFile] = useState<File | null>(null);

  const act = async (action: string, body: unknown) => {
    try {
      await api.post(`/remediations/${r.id}/${action}`, body);
      setText('');
      await done();
    } catch (e) {
      toast.show('error', message(e));
    }
  };
  const attach = async () => {
    if (!file) return;
    try {
      const form = new FormData();
      form.append('file', file);
      const evidence = await api.post<{ id: string }>('/evidence', form);
      await api.post(`/evidence/${evidence.id}/links`, {
        entity_type: 'remediation',
        entity_id: r.id,
      });
      setFile(null);
      toast.show('success', 'Preuve jointe (empreinte SHA-256 enregistrée).');
      await done();
    } catch (e) {
      toast.show('error', message(e));
    }
  };
  const note = (label: string, hint?: string) => (
    <Field label={label} htmlFor="rem-note" hint={hint}>
      <Input id="rem-note" value={text} onChange={(e) => setText(e.target.value)} />
    </Field>
  );

  if (r.status === 'applicable' && can('remediation.assign')) {
    return (
      <div className="space-y-3">
        <Field label="Responsable" htmlFor="rem-owner">
          <Select id="rem-owner" value={owner} onChange={(e) => setOwner(e.target.value)}>
            <option value="">Choisir…</option>
            {(users.data ?? []).map((u) => (
              <option key={u.id} value={u.id}>
                {u.full_name}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Échéance" htmlFor="rem-due">
          <Input id="rem-due" type="date" value={due} onChange={(e) => setDue(e.target.value)} />
        </Field>
        <Button
          variant="primary"
          disabled={!due || !owner}
          onClick={() => void act('assign', { owner_id: owner, due_date: due })}
        >
          Affecter
        </Button>
      </div>
    );
  }
  if (r.status === 'in_treatment' && can('remediation.submit')) {
    return (
      <div className="space-y-3">
        {can('evidence.write') && (
          <Field
            label="Preuve de la correction"
            htmlFor="rem-file"
            hint="Exigée pour une vérification sur preuve."
          >
            <div className="flex flex-wrap gap-2">
              <input
                id="rem-file"
                type="file"
                className="min-w-0 flex-1 text-xs"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
              <Button size="sm" disabled={!file} onClick={() => void attach()}>
                Joindre
              </Button>
            </div>
          </Field>
        )}
        {note('Correction appliquée (note)', 'Au moins 5 caractères.')}
        <Button
          variant="primary"
          disabled={text.trim().length < 5}
          onClick={() => void act('submit', { note: text })}
        >
          Soumettre à vérification
        </Button>
      </div>
    );
  }
  if (r.status === 'awaiting_validation' && can('remediation.verify')) {
    return (
      <div className="space-y-3">
        <Field label="Méthode de vérification" htmlFor="rem-method">
          <Select id="rem-method" value={method} onChange={(e) => setMethod(e.target.value)}>
            <option value="evidence">Sur preuve jointe</option>
            <option value="rescan">Par un nouveau scan</option>
          </Select>
        </Field>
        {note(
          'Commentaire ou motif du refus',
          'La personne responsable ou ayant déposé la preuve ne peut pas vérifier.',
        )}
        <div className="flex gap-2">
          <Button variant="primary" onClick={() => void act('verify', { method, note: text || null })}>
            Valider la vérification
          </Button>
          <Button
            variant="danger"
            disabled={text.trim().length < 5}
            onClick={() => void act('reject', { note: text })}
          >
            Refuser
          </Button>
        </div>
      </div>
    );
  }
  if (r.status === 'verified' && can('remediation.close')) {
    return (
      <div className="space-y-3">
        {note('Commentaire de clôture', 'Au moins 5 caractères.')}
        <Button
          variant="primary"
          disabled={text.trim().length < 5}
          onClick={() => void act('close', { note: text })}
        >
          Clôturer
        </Button>
      </div>
    );
  }
  return <p className="text-sm text-fg-muted">Aucune étape disponible pour votre rôle à ce stade.</p>;
}

const STEP: Record<string, number> = {
  applicable: 0,
  in_treatment: 1,
  awaiting_validation: 2,
  verified: 3,
  closed: 4,
};

function Detail({ r, done }: { r: Remediation; done: () => Promise<void> }) {
  const events = useApi<Record<string, unknown>[]>(`/remediations/${r.id}/events`);
  return (
    <div className="space-y-5 text-sm">
      <DetailHero
        icon={<Wrench aria-hidden />}
        badges={
          <>
            {badge(r.status)}
            {r.source === 'ai' && <Badge tone="primary">QAIROS IA</Badge>}
          </>
        }
      />
      {r.status in STEP && (
        <Steps labels={['Affecter', 'Corriger', 'Vérifier', 'Clôturer']} current={STEP[r.status] ?? 0} />
      )}
      {r.description && <p className="whitespace-pre-wrap text-fg">{r.description}</p>}
      <InfoGrid
        items={[
          ['Échéance', day(r.due_date)],
          ['Vérification', r.verification_method],
        ]}
      />
      <NextStep
        r={r}
        done={async () => {
          await done();
          await events.reload();
        }}
      />
      <Section title="Historique" icon={<History />}>
        <Timeline
          empty="Aucun événement."
          events={(events.data ?? []).map((e) => {
            const note = (e.payload as { note?: string } | null)?.note;
            return [
              EVENT_LABELS[String(e.action)] ?? String(e.action ?? ''),
              `${formatDate(String(e.at ?? ''))}${note ? ` · ${note}` : ''}`,
            ] as const;
          })}
        />
      </Section>
    </div>
  );
}

export function ControlPage() {
  const state = useApi<Remediation[]>('/remediations');
  const { can } = useAuth();
  const toast = useToast();
  const [selected, setSelected] = useState<string | null>(null);
  const [title, setTitle] = useState('');
  const current = state.data?.find((r) => r.id === selected) ?? null;

  const create = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await api.post('/remediations', { title });
      setTitle('');
      await state.reload();
    } catch (err) {
      toast.show('error', message(err));
    }
  };

  const columns: Column<Remediation>[] = [
    {
      key: 'title',
      header: 'Action',
      sort: (a, b) => a.title.localeCompare(b.title),
      render: (r) => <span className="font-semibold text-fg">{r.title}</span>,
    },
    {
      key: 'status',
      header: 'Statut',
      sort: (a, b) => a.status.localeCompare(b.status),
      render: (r) => badge(r.effective_status === 'overdue' ? 'overdue' : r.status),
    },
    {
      key: 'due',
      header: 'Échéance',
      sort: (a, b) => (a.due_date ?? '').localeCompare(b.due_date ?? ''),
      render: (r) => day(r.due_date),
    },
    {
      key: 'src',
      header: 'Origine',
      render: (r) => (r.source === 'ai' ? <Badge tone="primary">QAIROS IA</Badge> : 'Expert métier'),
    },
  ];

  return (
    <>
      <PageHeader
        icon={<Workflow className="size-7" />}
        title="Q-CONTROL"
        description="De l’écart à la preuve : corrigez, faites vérifier, clôturez sans rien perdre de vue."
        live
      />
      {can('risk.write') && (
        <Card className="mb-4">
          <CardHeader title="Nouvelle action" />
          <form className="flex flex-wrap gap-2 px-5 py-4" onSubmit={(e) => void create(e)}>
            <Input
              aria-label="Titre de l’action"
              placeholder="Ex. Activer le TLS hybride sur le VPN"
              value={title}
              maxLength={300}
              onChange={(e) => setTitle(e.target.value)}
              className="min-w-60 flex-1"
            />
            <Button type="submit" variant="primary" disabled={title.trim().length < 3}>
              Créer
            </Button>
          </form>
        </Card>
      )}
      {!can('risk.write') && (
        <p className="mb-3 text-xs text-fg-muted">
          La création d’une action est réservée aux rôles RSSI et analyste.
        </p>
      )}
      <Async state={state}>
        {(rows) => (
          <Card>
            <DataTable
              rows={rows}
              columns={columns}
              label="Actions correctives"
              insights={(all) => [
                {
                  label: 'À affecter',
                  value: all.filter((r) => r.status === 'applicable').length,
                  hint: 'sans pilote',
                  icon: <UserPlus />,
                  ratio: all.filter((r) => r.status === 'applicable').length / all.length,
                  tone: 'warn',
                },
                {
                  label: 'En cours de correction',
                  value: all.filter((r) => r.status === 'in_treatment').length,
                  hint: 'entre les mains des équipes',
                  icon: <Wrench />,
                  ratio: all.filter((r) => r.status === 'in_treatment').length / all.length,
                },
                {
                  label: 'À vérifier',
                  value: all.filter((r) => r.status === 'awaiting_validation').length,
                  hint: 'regard indépendant attendu',
                  icon: <Eye />,
                  ratio: all.filter((r) => r.status === 'awaiting_validation').length / all.length,
                },
                {
                  label: 'Bouclées',
                  value: all.filter((r) => r.status === 'verified' || r.status === 'closed').length,
                  hint: 'vérifiées ou clôturées',
                  icon: <CheckCheck />,
                  ratio:
                    all.filter((r) => r.status === 'verified' || r.status === 'closed').length / all.length,
                  tone: 'good',
                },
              ]}
              facets={[
                { label: 'Statut', value: (r) => r.effective_status, text: (v) => STATUS[v]?.[0] ?? v },
                {
                  label: 'Origine',
                  value: (r) => r.source,
                  text: (v) => (v === 'ai' ? 'IA' : v === 'human' ? 'Saisie' : v),
                },
              ]}
              getId={(r) => r.id}
              searchText={(r) => r.title}
              onRowClick={(r) => setSelected(r.id)}
              selectedId={selected}
              empty="Aucune action corrective."
            />
          </Card>
        )}
      </Async>
      <Drawer
        open={!!current}
        title={current?.title ?? ''}
        onClose={() => setSelected(null)}
        width="max-w-xl"
      >
        {current && <Detail key={current.id} r={current} done={state.reload} />}
      </Drawer>
    </>
  );
}
