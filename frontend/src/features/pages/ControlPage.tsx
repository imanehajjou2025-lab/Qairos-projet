import { Workflow } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { DataTable, type Column } from '../../components/blocks/DataTable';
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
const message = (e: unknown) => (e instanceof ApiError ? e.detail : String(e));

/** Étape suivante du cycle. Le Core reste seul juge (rôle, séparation des tâches, preuves). */
function NextStep({ r, done }: { r: Remediation; done: () => Promise<void> }) {
  const { user, can } = useAuth();
  const users = useApi<{ id: string; email: string }[]>(can('users.manage') ? '/users' : null);
  const toast = useToast();
  const [text, setText] = useState('');
  const [owner, setOwner] = useState(user?.id ?? '');
  const [due, setDue] = useState('');

  const act = async (action: string, body: unknown) => {
    try {
      await api.post(`/remediations/${r.id}/${action}`, body);
      setText('');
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
    const choices = users.data ?? (user ? [{ id: user.id, email: `${user.email} (moi)` }] : []);
    return (
      <div className="space-y-3">
        <Field label="Responsable" htmlFor="rem-owner">
          <Select id="rem-owner" value={owner} onChange={(e) => setOwner(e.target.value)}>
            {choices.map((u) => (
              <option key={u.id} value={u.id}>
                {u.email}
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
        {note(
          'Méthode de vérification ou motif du refus',
          'La personne responsable ne peut pas vérifier elle-même.',
        )}
        <div className="flex gap-2">
          <Button
            variant="primary"
            disabled={text.trim().length < 5}
            onClick={() => void act('verify', { method: text })}
          >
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
      <Button variant="primary" onClick={() => void act('close', {})}>
        Clôturer
      </Button>
    );
  }
  return <p className="text-sm text-fg-muted">Aucune étape disponible pour votre rôle à ce stade.</p>;
}

function Detail({ r, done }: { r: Remediation; done: () => Promise<void> }) {
  const events = useApi<Record<string, unknown>[]>(`/remediations/${r.id}/events`);
  return (
    <div className="space-y-5 text-sm">
      <div className="flex flex-wrap gap-2">
        {badge(r.status)}
        {r.source === 'ai' && <Badge tone="primary">Brouillon IA</Badge>}
      </div>
      {r.description && <p className="whitespace-pre-wrap text-fg">{r.description}</p>}
      <p className="text-fg-muted">Échéance : {formatDate(r.due_date)}</p>
      {r.verification_method && <p className="text-fg-muted">Vérification : {r.verification_method}</p>}
      <NextStep
        r={r}
        done={async () => {
          await done();
          await events.reload();
        }}
      />
      <div>
        <h3 className="text-xs font-semibold text-fg-muted">Historique</h3>
        <ul className="mt-1 space-y-1 text-xs text-fg-muted">
          {(events.data ?? []).map((e, i) => (
            <li key={i}>
              {formatDate(String(e.at ?? ''))} — {String(e.action ?? '')}
              {(e.payload as { note?: string } | null)?.note
                ? ` : ${(e.payload as { note: string }).note}`
                : ''}
            </li>
          ))}
        </ul>
      </div>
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
      render: (r) => formatDate(r.due_date),
    },
    {
      key: 'src',
      header: 'Origine',
      render: (r) => (r.source === 'ai' ? <Badge tone="primary">Brouillon IA</Badge> : 'Humain'),
    },
  ];

  return (
    <>
      <PageHeader
        icon={<Workflow className="size-7" />}
        title="Q-CONTROL"
        description="Actions correctives : affectation, correction, vérification indépendante puis clôture."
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
