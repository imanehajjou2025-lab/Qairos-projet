import { Bot, FileText, Plus, Send, Square, Trash2 } from 'lucide-react';
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { Async } from '../../components/ui/Async';
import { Badge, type Tone } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Card, CardHeader } from '../../components/ui/Card';
import { Input, Select } from '../../components/ui/Form';
import { PageHeader } from '../../components/ui/PageHeader';
import { RobotGreeter } from '../../components/ui/RobotGreeter';
import { Tabs } from '../../components/blocks/Tabs';
import { useToast } from '../../components/ui/Toast';
import { useApi } from '../../hooks/useApi';
import { api, ApiError, streamEvents } from '../../services/api';
import { formatDate } from '../../services/format';
import type { Asset, Risk } from '../../types/api';
import { useAuth } from '../auth/AuthContext';
import {
  partialAnswer,
  type Analysis,
  type Citation,
  type Conversation,
  type Message,
  type Plan,
} from './assistant';

/** D'où vient la réponse : l'aiguillage est fait par QAIROS, pas par le modèle. */
const ROUTE_LABEL: Record<string, string> = {
  smalltalk: 'Réponse automatique, sans IA',
  clarify: 'Précision demandée',
  knowledge: 'Base de connaissances',
  summary: 'Synthèse calculée par QAIROS, sans IA',
  entity: 'Objet sélectionné',
  chat: 'Conversation libre, sans source',
};

const CONFIDENCE: Record<string, [string, Tone]> = {
  high: ['Confiance élevée', 'success'],
  medium: ['Confiance moyenne', 'warning'],
  low: ['Confiance faible', 'neutral'],
};
const message = (e: unknown) => (e instanceof ApiError ? e.detail : String(e));

function AnalysisDetails({ id, initial }: { id: string; initial?: Analysis }) {
  const state = useApi<Analysis>(initial ? null : `/ai/analyses/${id}`);
  const [updated, setUpdated] = useState<Analysis>();
  const { can } = useAuth();
  const toast = useToast();
  const a = updated ?? initial ?? state.data;
  if (!a) return state.error ? <p className="text-xs text-danger">{state.error.detail}</p> : null;
  const citations: Citation[] = a.citations ?? [];
  const [label, tone] =
    CONFIDENCE[a.confidence ?? 'low'] ?? (['Confiance faible', 'neutral'] as [string, Tone]);

  const review = async (status: 'acknowledged' | 'dismissed') => {
    try {
      setUpdated(await api.post<Analysis>(`/ai/analyses/${a.id}/review`, { status }));
    } catch (e) {
      toast.show('error', message(e));
    }
  };
  const remediate = async (index: number) => {
    try {
      await api.post(`/ai/analyses/${a.id}/recommendations/${index}/remediation`);
      toast.show('success', 'Action corrective créée (brouillon à affecter et vérifier).');
    } catch (e) {
      toast.show('error', message(e));
    }
  };

  return (
    <div className="mt-3 space-y-3 border-t border-line pt-3 text-sm">
      <div className="flex flex-wrap gap-2">
        <Badge tone="primary">Brouillon IA</Badge>
        <Badge tone={tone}>{label}</Badge>
        {a.status !== 'draft' && (
          <Badge tone="neutral">{a.status === 'acknowledged' ? 'Pris en compte' : 'Écarté'}</Badge>
        )}
      </div>
      {citations.length > 0 && (
        <div>
          <h4 className="text-xs font-semibold text-fg-muted">Sources citées</h4>
          <ul className="mt-1 space-y-1">
            {citations.map((c, i) => (
              <li key={`${c.document_id}-${i}`}>
                <details className="rounded-lg border border-line bg-surface-2 px-3 py-2">
                  <summary className="cursor-pointer text-xs font-medium text-fg">
                    <FileText className="mr-1 inline size-3.5" aria-hidden />
                    {c.title}
                    {c.section ? ` — ${c.section}` : ''}
                    {c.page ? `, p. ${c.page}` : ''}
                    {c.derived && <span className="ml-2 text-warning">citation déduite, à relire</span>}
                  </summary>
                  <blockquote className="mt-2 text-xs text-fg-muted">« {c.excerpt} »</blockquote>
                </details>
              </li>
            ))}
          </ul>
        </div>
      )}
      {a.recommendations.length > 0 && (
        <div>
          <h4 className="text-xs font-semibold text-fg-muted">Recommandations</h4>
          <ul className="mt-1 space-y-2">
            {a.recommendations.map((r, i) => (
              <li key={i} className="flex flex-wrap items-start gap-2">
                <span className="min-w-0 flex-1">
                  <span className="font-medium text-fg">{r.title}</span>
                  {r.rationale && <span className="block text-xs text-fg-muted">{r.rationale}</span>}
                </span>
                {can('risk.write') && (
                  <Button size="sm" onClick={() => void remediate(i)}>
                    Créer une action
                  </Button>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
      {a.missing_info.length > 0 && (
        <div>
          <h4 className="text-xs font-semibold text-fg-muted">Informations manquantes</h4>
          <ul className="mt-1 list-disc pl-5 text-xs text-fg-muted">
            {[...new Set(a.missing_info)].map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
        </div>
      )}
      {a.limits && <p className="text-xs text-fg-subtle">{a.limits}</p>}
      {a.status === 'draft' && (
        <div className="flex gap-2">
          <Button size="sm" onClick={() => void review('acknowledged')}>
            Prendre en compte
          </Button>
          <Button size="sm" variant="ghost" onClick={() => void review('dismissed')}>
            Écarter
          </Button>
        </div>
      )}
    </div>
  );
}

/** Contexte facultatif joint à la question : un actif ou un risque de l'organisation. */
function useEntities() {
  const assets = useApi<Asset[]>('/assets');
  const risks = useApi<Risk[]>('/risks');
  return [
    ...(assets.data ?? []).map((a) => ({ value: `asset:${a.id}`, label: `Actif — ${a.name}` })),
    ...(risks.data ?? []).map((r) => ({ value: `risk:${r.id}`, label: `Risque — ${r.title}` })),
  ];
}

const SUGGESTIONS = [
  'Que demande la loi 05-20 sur la classification ?',
  'Quels actifs doivent migrer en premier, et pourquoi ?',
  'Qu’est-ce que la collecte maintenant, déchiffrement plus tard ?',
  'Quels contrôles sont non conformes ?',
];

function Chat() {
  const conversations = useApi<Conversation[]>('/ai/conversations');
  const entities = useEntities();
  const toast = useToast();
  const [current, setCurrent] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [analyses, setAnalyses] = useState<Record<string, Analysis>>({});
  const [question, setQuestion] = useState('');
  const [entity, setEntity] = useState('');
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState('');
  const [seconds, setSeconds] = useState(0);
  const abort = useRef<AbortController | null>(null);

  useEffect(() => () => abort.current?.abort(), []);
  useEffect(() => {
    if (!busy) return;
    const id = window.setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => window.clearInterval(id);
  }, [busy]);

  const open = useCallback(
    async (id: string | null) => {
      abort.current?.abort();
      setCurrent(id);
      setMessages([]);
      if (!id) return;
      try {
        setMessages((await api.get<{ messages: Message[] }>(`/ai/conversations/${id}`)).messages);
      } catch (e) {
        toast.show('error', message(e));
      }
    },
    [toast],
  );

  const remove = async (id: string) => {
    try {
      await api.del(`/ai/conversations/${id}`);
      if (current === id) await open(null);
      await conversations.reload();
    } catch (e) {
      toast.show('error', message(e));
    }
  };

  const send = async (event: FormEvent) => {
    event.preventDefault();
    const text = question.trim();
    if (!text || busy) return;
    const controller = new AbortController();
    abort.current = controller;
    setBusy(true);
    setSeconds(0);
    setPreview('');
    try {
      let id = current;
      if (!id) {
        id = (await api.post<Conversation>('/ai/conversations')).id;
        setCurrent(id);
      }
      let raw = '';
      const [type, entityId] = entity.split(':');
      await streamEvents(
        `/ai/conversations/${id}/messages/stream`,
        { question: text, entities: entity ? [{ type, id: entityId }] : [] },
        (name, data) => {
          if (controller.signal.aborted) return;
          if (name === 'user') {
            setMessages((m) => [...m, data as Message]);
            setQuestion('');
          } else if (name === 'delta') {
            raw += (data as { text: string }).text;
            setPreview(partialAnswer(raw));
          } else if (name === 'retry') {
            raw = '';
            setPreview('');
          } else if (name === 'result') {
            const r = data as { assistant_message: Message; analysis: Analysis | null };
            if (r.analysis) {
              const analysis = r.analysis;
              setAnalyses((a) => ({ ...a, [analysis.id]: analysis }));
            }
            setMessages((m) => [...m, r.assistant_message]);
          } else if (name === 'error') {
            toast.show('error', (data as { message: string }).message);
          }
        },
        controller.signal,
      );
      await conversations.reload();
    } catch (e) {
      if (!controller.signal.aborted) toast.show('error', message(e));
    } finally {
      setBusy(false);
      setPreview('');
    }
  };

  return (
    <div className="grid gap-4 lg:grid-cols-[16rem_minmax(0,1fr)] xl:grid-cols-[300px_minmax(0,1fr)]">
      <div className="space-y-4 self-start">
        <div className="hidden xl:block">
          <RobotGreeter variant="assistant" />
        </div>
        <Card>
          <CardHeader
            title="Mes conversations"
            actions={
              <Button size="sm" icon={<Plus className="size-3.5" />} onClick={() => void open(null)}>
                Nouvelle
              </Button>
            }
          />
          <Async state={conversations}>
            {(rows) => (
              <ul className="max-h-[28rem] overflow-y-auto p-2">
                {rows.length === 0 && (
                  <li className="px-3 py-4 text-xs text-fg-muted">Aucune conversation.</li>
                )}
                {rows.map((c) => (
                  <li key={c.id} className="flex items-center gap-1">
                    <button
                      type="button"
                      onClick={() => void open(c.id)}
                      className={`min-w-0 flex-1 rounded-lg px-3 py-2 text-left text-sm ${c.id === current ? 'bg-surface-3 text-fg' : 'text-fg-muted hover:bg-surface-2'}`}
                    >
                      <span className="block truncate">{c.title}</span>
                      <span className="text-[11px] text-fg-subtle">{formatDate(c.updated_at)}</span>
                    </button>
                    <Button
                      size="sm"
                      variant="ghost"
                      aria-label={`Supprimer ${c.title}`}
                      icon={<Trash2 className="size-3.5" />}
                      onClick={() => void remove(c.id)}
                    />
                  </li>
                ))}
              </ul>
            )}
          </Async>
        </Card>
      </div>

      <Card className="flex min-h-[32rem] flex-col">
        <div className="min-h-72 flex-1 space-y-4 p-4" aria-live="polite">
          {messages.length === 0 && !busy && (
            <div className="flex flex-col items-center py-10 text-center">
              <span className="fx-float mb-4 flex size-16 items-center justify-center rounded-2xl border border-accent/50 bg-accent/10 text-accent shadow-[0_0_28px_-6px_var(--color-accent)]">
                <Bot className="size-8" aria-hidden />
              </span>
              <h2 className="text-xl font-semibold text-fg">Comment puis-je vous aider ?</h2>
              <p className="mt-1 max-w-md text-sm text-fg-muted">
                Une question sur vos actifs, vos risques, la menace quantique ou les textes de la base de
                connaissances.
              </p>
              <div className="fx-stagger mt-6 grid w-full max-w-2xl gap-2.5 sm:grid-cols-2">
                {SUGGESTIONS.map((s) => (
                  <button
                    key={s}
                    type="button"
                    onClick={() => setQuestion(s)}
                    className="rounded-xl border border-line bg-surface/70 px-4 py-3 text-left text-sm text-fg-muted transition duration-200 hover:-translate-y-0.5 hover:border-accent/70 hover:text-fg hover:shadow-[0_0_18px_-6px_var(--color-accent)]"
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}
          {messages.map((m) => (
            <div key={m.id} className={`fx-modal ${m.role === 'user' ? 'flex justify-end' : ''}`}>
              <div
                className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm whitespace-pre-wrap ${m.role === 'user' ? 'rounded-br-md bg-[image:var(--qairos-action)] text-white shadow-[0_0_18px_-6px_var(--color-accent)]' : 'rounded-bl-md border border-accent/30 bg-surface text-fg shadow-[var(--shadow-card)]'}`}
              >
                {m.role !== 'user' && m.intent && ROUTE_LABEL[m.intent] && (
                  <span className="mb-1 block text-[11px] font-semibold tracking-wide text-accent uppercase">
                    {ROUTE_LABEL[m.intent]}
                  </span>
                )}
                {m.content}
                {m.role !== 'user' && m.analysis_id && (
                  <AnalysisDetails id={m.analysis_id} initial={analyses[m.analysis_id]} />
                )}
              </div>
            </div>
          ))}
          {busy && (
            <div className="max-w-[85%] rounded-2xl border border-dashed border-line px-4 py-3 text-sm">
              <span className="mb-2 flex gap-1.5" aria-hidden>
                {[0, 1, 2].map((i) => (
                  <span
                    key={i}
                    className="animate-pulse-dot size-2 rounded-full bg-accent"
                    style={{ animationDelay: `${i * 0.25}s` }}
                  />
                ))}
              </span>
              <p className="text-xs text-fg-muted">
                Génération en cours ({seconds} s). Sur ce poste sans carte graphique, comptez quelques
                minutes.
              </p>
              {preview && <p className="mt-2 text-fg-muted whitespace-pre-wrap">{preview}</p>}
              {preview && <p className="mt-1 text-[11px] text-warning">Aperçu non vérifié.</p>}
            </div>
          )}
        </div>
        <form onSubmit={(e) => void send(e)} className="flex flex-wrap gap-2 border-t border-line p-3">
          <Select
            aria-label="Contexte à joindre"
            value={entity}
            onChange={(e) => setEntity(e.target.value)}
            className="sm:!w-56"
          >
            <option value="">Sans contexte précis</option>
            {entities.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </Select>
          <Input
            aria-label="Votre question"
            value={question}
            maxLength={2000}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Votre question…"
            className="min-w-40 flex-1"
          />
          {busy ? (
            <Button icon={<Square className="size-3.5" />} onClick={() => abort.current?.abort()}>
              Arrêter
            </Button>
          ) : (
            <Button
              type="submit"
              variant="primary"
              icon={<Send className="size-4" />}
              disabled={!question.trim()}
            >
              Envoyer
            </Button>
          )}
        </form>
      </Card>
    </div>
  );
}

const PLAN_STATUS: Record<string, [string, Tone]> = {
  draft: ['Brouillon', 'warning'],
  approved: ['Approuvé', 'success'],
  rejected: ['Rejeté', 'neutral'],
};

function Plans() {
  const plans = useApi<Plan[]>('/ai/migration-plans');
  const assets = useApi<Asset[]>('/assets');
  const { can } = useAuth();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const name = (id: string) => assets.data?.find((a) => a.id === id)?.name ?? id.slice(0, 8);

  const generate = async () => {
    setBusy(true);
    try {
      await streamEvents('/ai/migration-plan/stream', {}, (event, data) => {
        if (event === 'error') toast.show('error', (data as { message: string }).message);
        if (event === 'result') toast.show('success', 'Plan généré (brouillon à relire).');
      });
      await plans.reload();
    } catch (e) {
      toast.show('error', message(e));
    } finally {
      setBusy(false);
    }
  };
  const decide = async (id: string, action: 'approve' | 'reject') => {
    try {
      await api.post(`/ai/migration-plans/${id}/${action}`, {});
      await plans.reload();
    } catch (e) {
      toast.show('error', message(e));
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <Button variant="primary" loading={busy} onClick={() => void generate()}>
          Proposer un plan de migration
        </Button>
        <p className="text-xs text-fg-muted">
          Le Core vérifie chaque étape ; seul un RSSI ou la direction peut approuver.
        </p>
      </div>
      <Async state={plans}>
        {(rows) =>
          rows.length === 0 ? (
            <Card className="px-5 py-8 text-center text-sm text-fg-muted">Aucun plan pour le moment.</Card>
          ) : (
            <div className="space-y-4">
              {rows.map((p) => {
                const [label, tone] = PLAN_STATUS[p.status] ?? [p.status, 'neutral' as Tone];
                return (
                  <Card key={p.id}>
                    <CardHeader
                      title={`Plan du ${formatDate(p.created_at)}`}
                      subtitle={p.decision_note}
                      actions={
                        <>
                          <Badge tone={tone} dot>
                            {label}
                          </Badge>
                          {p.status === 'draft' && can('plan.approve') && (
                            <>
                              <Button
                                size="sm"
                                variant="primary"
                                onClick={() => void decide(p.id, 'approve')}
                              >
                                Approuver
                              </Button>
                              <Button size="sm" variant="danger" onClick={() => void decide(p.id, 'reject')}>
                                Rejeter
                              </Button>
                            </>
                          )}
                        </>
                      }
                    />
                    <ol className="divide-y divide-line">
                      {p.steps.map((s) => (
                        <li key={s.order} className="flex flex-wrap items-center gap-3 px-5 py-3 text-sm">
                          <span className="text-fg-subtle">{s.order}.</span>
                          <span className="font-medium text-fg">{name(s.asset_id)}</span>
                          <span className="text-fg-muted">→ {s.target_algorithm}</span>
                          {s.planned_end && (
                            <span className="text-xs text-fg-subtle">
                              avant le {new Date(s.planned_end).toLocaleDateString('fr-FR')}
                            </span>
                          )}
                          <span className="ml-auto">
                            <Badge tone={s.validation.ok ? 'success' : 'danger'}>
                              {s.validation.ok ? 'Conforme' : 'Rejetée par les règles'}
                            </Badge>
                          </span>
                          {!s.validation.ok && (
                            <span className="w-full text-xs text-danger">
                              {s.validation.errors.join(' ; ')}
                            </span>
                          )}
                        </li>
                      ))}
                    </ol>
                  </Card>
                );
              })}
            </div>
          )
        }
      </Async>
    </div>
  );
}

export function AssistantPage() {
  const status = useApi<{ enabled: boolean; reachable: boolean; model?: string }>('/ai/status');
  const ready = status.data?.enabled && status.data.reachable;
  return (
    <>
      <PageHeader
        icon={<Bot className="size-7" />}
        title="Assistant IA"
        description="Réponses avec sources et brouillons à valider : l’IA ne décide rien à votre place."
        badges={
          status.data && (
            <span className="rounded-full bg-surface">
              <Badge tone={ready ? 'success' : 'warning'} dot>
                {ready
                  ? `IA disponible${status.data.model ? ` — ${status.data.model}` : ''}`
                  : 'IA indisponible'}
              </Badge>
            </span>
          )
        }
      />
      <Tabs
        tabs={[
          { id: 'chat', label: 'Discussion', content: <Chat /> },
          { id: 'plans', label: 'Plans de migration', content: <Plans /> },
        ]}
      />
    </>
  );
}
