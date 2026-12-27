import {
  Atom,
  Bot,
  FileText,
  PenLine,
  Plus,
  Rocket,
  Route,
  Scale,
  Send,
  ShieldCheck,
  Sparkles,
  Square,
  Target,
  Trash2,
  X,
} from 'lucide-react';
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { Async } from '../../components/ui/Async';
import { Badge, type Tone } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Card, CardHeader } from '../../components/ui/Card';
import { Input } from '../../components/ui/Form';
import { PageHeader } from '../../components/ui/PageHeader';
import { RobotGreeter } from '../../components/ui/RobotGreeter';
import { ProgressBar } from '../../components/ui/States';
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

const message = (e: unknown) => (e instanceof ApiError ? e.detail : String(e));

function AnalysisDetails({ id, initial }: { id: string; initial?: Analysis }) {
  const state = useApi<Analysis>(initial ? null : `/ai/analyses/${id}`);
  const [updated, setUpdated] = useState<Analysis>();
  const { can } = useAuth();
  const toast = useToast();
  const a = updated ?? initial ?? state.data;
  if (!a) return state.error ? <p className="text-xs text-danger">{state.error.detail}</p> : null;
  const citations: Citation[] = a.citations ?? [];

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
      toast.show('success', 'Action corrective créée : il reste à l’affecter.');
    } catch (e) {
      toast.show('error', message(e));
    }
  };

  return (
    <div className="mt-3 space-y-3 border-t border-line pt-3 text-sm">
      {a.status !== 'draft' && (
        <Badge tone={a.status === 'acknowledged' ? 'success' : 'neutral'} dot>
          {a.status === 'acknowledged' ? 'Réponse validée' : 'Réponse écartée'}
        </Badge>
      )}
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
            Valider la réponse
          </Button>
          <Button size="sm" variant="ghost" onClick={() => void review('dismissed')}>
            Écarter
          </Button>
        </div>
      )}
    </div>
  );
}

type Entity = { value: string; name: string; kind: 'Actif' | 'Risque' };

/** Actifs et risques que l'assistant peut reconnaître dans la question. */
function useEntities(): Entity[] {
  const assets = useApi<Asset[]>('/assets');
  const risks = useApi<Risk[]>('/risks');
  return [
    ...(assets.data ?? []).map((a) => ({ value: `asset:${a.id}`, name: a.name, kind: 'Actif' as const })),
    ...(risks.data ?? []).map((r) => ({ value: `risk:${r.id}`, name: r.title, kind: 'Risque' as const })),
  ];
}

const plain = (v: string) =>
  v
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();

/** Le sujet cité dans la question (nom le plus long), joint automatiquement. */
function detect(question: string, entities: Entity[]): Entity | undefined {
  const q = plain(question);
  return entities
    .filter((e) => e.name.length > 2 && q.includes(plain(e.name)))
    .sort((a, b) => b.name.length - a.name.length)[0];
}

const IDEAS: { theme: string; icon: typeof Scale; question: string }[] = [
  { theme: 'Conformité', icon: Scale, question: 'Que demande la loi 05-20 sur la classification ?' },
  { theme: 'Priorités', icon: Rocket, question: 'Quels actifs doivent migrer en premier, et pourquoi ?' },
  {
    theme: 'Quantique',
    icon: Atom,
    question: 'Qu’est-ce que la collecte maintenant, déchiffrement plus tard ?',
  },
  { theme: 'Contrôles', icon: ShieldCheck, question: 'Quels contrôles sont non conformes ?' },
];

function Chat() {
  const conversations = useApi<Conversation[]>('/ai/conversations');
  const entities = useEntities();
  const toast = useToast();
  const [current, setCurrent] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [analyses, setAnalyses] = useState<Record<string, Analysis>>({});
  const [question, setQuestion] = useState('');
  const [ignored, setIgnored] = useState('');
  const [ideas, setIdeas] = useState(false);
  const scroller = useRef<HTMLDivElement>(null);
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState('');
  const abort = useRef<AbortController | null>(null);

  useEffect(() => () => abort.current?.abort(), []);
  useEffect(() => {
    const box = scroller.current;
    if (box && (messages.length || preview)) box.scrollTop = box.scrollHeight;
  }, [messages, preview, busy]);
  const found = detect(question, entities);
  const target = found && found.value !== ignored ? found : undefined;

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
    setPreview('');
    try {
      let id = current;
      if (!id) {
        id = (await api.post<Conversation>('/ai/conversations')).id;
        setCurrent(id);
      }
      let raw = '';
      const [type, entityId] = target?.value.split(':') ?? [];
      await streamEvents(
        `/ai/conversations/${id}/messages/stream`,
        { question: text, entities: target ? [{ type, id: entityId }] : [] },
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
    <div className="grid gap-4 lg:min-h-0 lg:flex-1 lg:grid-cols-[16rem_minmax(0,1fr)] lg:grid-rows-[minmax(0,1fr)] xl:grid-cols-[290px_minmax(0,1fr)]">
      <div className="flex min-h-0 flex-col gap-3">
        <div className="hidden shrink-0 xl:[@media(min-height:860px)]:block">
          <RobotGreeter variant="assistant" />
        </div>
        <Card className="flex min-h-0 flex-1 flex-col">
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
              <ul className="max-h-60 min-h-0 flex-1 overflow-y-auto p-2 lg:max-h-none">
                {rows.length === 0 && (
                  <li className="px-3 py-4 text-xs text-fg-muted">Vos échanges apparaîtront ici.</li>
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

      <Card className="flex h-[34rem] min-h-0 flex-col overflow-hidden lg:h-full">
        <div ref={scroller} className="min-h-0 flex-1 space-y-4 overflow-y-auto p-4" aria-live="polite">
          {messages.length === 0 && !busy && (
            <div className="flex min-h-full flex-col items-center justify-center py-4 text-center">
              <span className="fx-float mb-4 flex size-16 items-center justify-center rounded-2xl border border-accent/50 bg-accent/10 text-accent shadow-[0_0_28px_-6px_var(--color-accent)]">
                <Bot className="size-8" aria-hidden />
              </span>
              <h2 className="text-xl font-semibold text-fg">Que voulez-vous protéger aujourd’hui ?</h2>
              <p className="mt-1 max-w-md text-sm text-fg-muted">
                Interrogez vos actifs, vos risques et vos textes de référence : chaque réponse vient avec ses
                sources.
              </p>
              <div className="fx-stagger mt-6 grid w-full max-w-2xl gap-2.5 sm:grid-cols-2">
                {IDEAS.map(({ theme, icon: Icon, question: idea }) => (
                  <button
                    key={idea}
                    type="button"
                    onClick={() => setQuestion(idea)}
                    className="group flex items-start gap-3 rounded-2xl border border-line bg-surface/70 px-4 py-3 text-left transition duration-200 hover:-translate-y-0.5 hover:border-accent/70 hover:shadow-[0_0_18px_-6px_var(--color-accent)]"
                  >
                    <span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-accent/12 text-accent transition group-hover:bg-accent group-hover:text-white">
                      <Icon className="size-4.5" aria-hidden />
                    </span>
                    <span>
                      <span className="block text-[11px] font-bold tracking-wide text-accent uppercase">
                        {theme}
                      </span>
                      <span className="text-sm text-fg-muted group-hover:text-fg">{idea}</span>
                    </span>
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
              {preview ? (
                <p className="whitespace-pre-wrap text-fg-muted">{preview}</p>
              ) : (
                <p className="text-xs text-fg-muted">QAIROS croise vos données et vos textes de référence…</p>
              )}
            </div>
          )}
        </div>
        {target && (
          <div className="flex items-center gap-2 border-t border-line px-4 pt-2.5 text-xs text-fg-muted">
            <Target className="size-3.5 text-accent" aria-hidden />
            Sujet reconnu et joint :
            <span className="inline-flex items-center gap-1.5 rounded-full bg-accent/12 px-2.5 py-1 font-semibold text-fg">
              {target.kind} · {target.name}
              <button type="button" aria-label="Ne pas joindre" onClick={() => setIgnored(target.value)}>
                <X className="size-3" />
              </button>
            </span>
          </div>
        )}
        <form
          onSubmit={(e) => void send(e)}
          className="relative flex flex-wrap gap-2 border-t border-line p-3"
        >
          <Button
            type="button"
            aria-expanded={ideas}
            icon={<Sparkles className="size-4" />}
            onClick={() => setIdeas((v) => !v)}
          >
            Inspirez-moi
          </Button>
          {ideas && (
            <div className="fx-modal absolute bottom-full left-3 z-10 mb-2 w-[min(30rem,90%)] rounded-2xl border border-line bg-surface p-2 shadow-xl">
              {[
                ...entities
                  .filter((e) => e.kind === 'Actif')
                  .slice(0, 3)
                  .map((e) => `Quels sont les risques de l’actif ${e.name}, et que faire ?`),
                ...IDEAS.map((i) => i.question),
              ].map((idea) => (
                <button
                  key={idea}
                  type="button"
                  onClick={() => {
                    setQuestion(idea);
                    setIdeas(false);
                  }}
                  className="block w-full rounded-xl px-3 py-2 text-left text-sm text-fg-muted hover:bg-surface-2 hover:text-fg"
                >
                  {idea}
                </button>
              ))}
            </div>
          )}
          <Input
            aria-label="Votre question"
            value={question}
            maxLength={2000}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Posez votre question, citez un actif ou un risque…"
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
  draft: ['En attente d’arbitrage', 'warning'],
  approved: ['Feuille de route validée', 'success'],
  rejected: ['Écartée', 'neutral'],
};

const PIPELINE = [
  {
    icon: Sparkles,
    title: 'L’IA propose',
    text: 'Un algorithme cible et un calendrier pour chaque actif exposé.',
  },
  {
    icon: ShieldCheck,
    title: 'Les règles contrôlent',
    text: 'Standards FIPS, niveau DGSSI et échéance vérifiés.',
  },
  { icon: PenLine, title: 'Vous arbitrez', text: 'Le RSSI ou la direction approuve la feuille de route.' },
];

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
        if (event === 'result') toast.show('success', 'Feuille de route prête : à vous d’arbitrer.');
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
    <div className="min-h-0 space-y-4 lg:flex-1 lg:overflow-y-auto lg:pr-1">
      <section className="relative overflow-hidden rounded-3xl bg-[linear-gradient(120deg,#14254f,#173b70_55%,#127a78)] p-5 text-white">
        <Route className="pointer-events-none absolute -right-6 -bottom-8 size-44 text-white/8" aria-hidden />
        <div className="relative flex flex-wrap items-center gap-4">
          <div className="min-w-0 flex-1">
            <h2 className="text-lg font-bold">Votre feuille de route post-quantique</h2>
            <p className="text-sm text-white/80">De l’actif exposé à la migration datée, en trois temps.</p>
          </div>
          <Button
            variant="primary"
            loading={busy}
            icon={<Rocket className="size-4" />}
            onClick={() => void generate()}
          >
            Construire ma feuille de route
          </Button>
        </div>
        <ol className="relative mt-4 grid gap-3 md:grid-cols-3">
          {PIPELINE.map(({ icon: Icon, title, text }, i) => (
            <li key={title} className="rounded-2xl border border-white/20 bg-white/10 p-3">
              <span className="flex items-center gap-2 text-sm font-bold">
                <Icon className="size-4 text-[#8ff0e6]" aria-hidden />
                {i + 1}. {title}
              </span>
              <span className="mt-1 block text-xs text-white/75">{text}</span>
            </li>
          ))}
        </ol>
      </section>
      <Async state={plans}>
        {(rows) =>
          rows.length === 0 ? (
            <Card className="px-5 py-8 text-center text-sm text-fg-muted">
              Aucune feuille de route pour l’instant : lancez la première.
            </Card>
          ) : (
            <div className="grid gap-4 xl:grid-cols-2">
              {rows.map((p) => {
                const [label, tone] = PLAN_STATUS[p.status] ?? [p.status, 'neutral' as Tone];
                const ok = p.steps.filter((s) => s.validation.ok).length;
                return (
                  <Card key={p.id} className="self-start">
                    <CardHeader
                      title={`Feuille de route du ${formatDate(p.created_at)}`}
                      subtitle={p.decision_note || `${ok} étape(s) sur ${p.steps.length} prêtes à engager`}
                      actions={
                        <Badge tone={tone} dot>
                          {label}
                        </Badge>
                      }
                    />
                    <div className="px-5 pt-3">
                      <ProgressBar value={(ok / (p.steps.length || 1)) * 100} tone="success" />
                    </div>
                    <ol className="space-y-0 px-5 py-3">
                      {p.steps.map((s, i) => (
                        <li key={s.order} className="relative flex gap-3 pb-4 last:pb-1">
                          {i < p.steps.length - 1 && (
                            <span
                              className="absolute top-8 bottom-0 left-4 w-px bg-line-strong"
                              aria-hidden
                            />
                          )}
                          <span
                            className={`z-10 flex size-8 shrink-0 items-center justify-center rounded-full text-xs font-bold text-white ${s.validation.ok ? 'bg-success' : 'bg-sev-critical'}`}
                          >
                            {s.order}
                          </span>
                          <div className="min-w-0 flex-1 text-sm">
                            <p className="font-semibold text-fg">{name(s.asset_id)}</p>
                            <p className="flex flex-wrap items-center gap-2 text-xs text-fg-muted">
                              <span className="rounded-full bg-accent/12 px-2 py-0.5 font-mono text-fg">
                                {s.target_algorithm}
                              </span>
                              {s.planned_end && (
                                <span>avant le {new Date(s.planned_end).toLocaleDateString('fr-FR')}</span>
                              )}
                              <span className={s.validation.ok ? 'text-success' : 'text-danger'}>
                                {s.validation.ok ? 'Règles respectées' : s.validation.errors.join(' ; ')}
                              </span>
                            </p>
                          </div>
                        </li>
                      ))}
                    </ol>
                    {p.status === 'draft' && can('plan.approve') && (
                      <div className="flex gap-2 border-t border-line px-5 py-3">
                        <Button size="sm" variant="primary" onClick={() => void decide(p.id, 'approve')}>
                          Approuver
                        </Button>
                        <Button size="sm" variant="danger" onClick={() => void decide(p.id, 'reject')}>
                          Écarter
                        </Button>
                      </div>
                    )}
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
  const [view, setView] = useState<'chat' | 'plans'>('chat');
  return (
    <>
      <PageHeader
        compact
        icon={<Bot className="size-7" />}
        title="Assistant IA"
        description="Posez la question, obtenez la réponse et sa source. L’IA propose, vous décidez."
        badges={
          status.data && (
            <span className="rounded-full bg-surface" title={status.data.model}>
              <Badge tone={ready ? 'success' : 'warning'} dot>
                {ready ? 'IA privée · 100 % locale' : 'IA en pause'}
              </Badge>
            </span>
          )
        }
        actions={
          <>
            {(
              [
                ['chat', 'Discussion'],
                ['plans', 'Feuille de route'],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                aria-pressed={view === id}
                onClick={() => setView(id)}
                className={`rounded-full px-4 py-2 text-sm font-semibold transition ${view === id ? 'bg-white! text-[#14254f]!' : 'border border-white/30 text-white hover:bg-white/15'}`}
              >
                {label}
              </button>
            ))}
          </>
        }
      />
      {view === 'chat' ? <Chat /> : <Plans />}
    </>
  );
}
