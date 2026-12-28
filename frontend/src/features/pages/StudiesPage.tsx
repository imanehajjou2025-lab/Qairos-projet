import {
  ArrowRight,
  Boxes,
  Building2,
  Check,
  Clock3,
  FileBarChart,
  FolderKanban,
  Layers,
  Network,
  PackageOpen,
  Plus,
  ScrollText,
  ShieldAlert,
  ShieldCheck,
  Target,
  Users,
  Wrench,
  type LucideIcon,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { Async } from '../../components/ui/Async';
import { Button } from '../../components/ui/Button';
import { Card } from '../../components/ui/Card';
import { PageHeader } from '../../components/ui/PageHeader';
import { useToast } from '../../components/ui/Toast';
import { DeleteDossier } from '../../components/blocks/DeleteDossier';
import { FormButton } from '../../components/blocks/FormDialog';
import { useApi } from '../../hooks/useApi';
import { api, tokenStore } from '../../services/api';
import { formatDate } from '../../services/format';

interface Step {
  key: string;
  label: string;
  path: string;
  count: number;
}
interface Study {
  id: string;
  name: string;
  sector: string | null;
  contact: string | null;
  objective: string | null;
  status: 'open' | 'delivered';
  created_at: string;
  steps: Step[];
}

const done = (s: Study) => s.steps.filter((x) => x.count > 0).length;
const percent = (s: Study) => Math.round((100 * done(s)) / s.steps.length);
const HERO = 'bg-[linear-gradient(120deg,#14254f,#173b70_55%,#127a78)] text-white';

const ICONS: Record<string, LucideIcon> = {
  team: Users,
  assets: Boxes,
  services: Layers,
  map: Network,
  scope: Target,
  collect: PackageOpen,
  quantum: Clock3,
  risks: ShieldAlert,
  compliance: ShieldCheck,
  actions: Wrench,
  ledger: ScrollText,
  report: FileBarChart,
};

/** Les douze étapes racontées en quatre chapitres. */
const CHAPTERS = [
  {
    title: 'Découvrir',
    line: 'Connaître l’entreprise',
    color: '#3f6fb5',
    keys: ['team', 'assets', 'services', 'map'],
  },
  {
    title: 'Collecter',
    line: 'Observer sans rien supposer',
    color: '#127a78',
    keys: ['scope', 'collect', 'quantum'],
  },
  {
    title: 'Décider',
    line: 'Mesurer puis corriger',
    color: '#b7791f',
    keys: ['risks', 'compliance', 'actions'],
  },
  { title: 'Prouver', line: 'Sceller et remettre', color: '#6d4fc2', keys: ['ledger', 'report'] },
];

const chapterSteps = (study: Study, keys: string[]) => study.steps.filter((s) => keys.includes(s.key));

function Ring({ value, size, light }: { value: number; size: number; light?: boolean }) {
  const r = 42;
  const len = 2 * Math.PI * r;
  return (
    <span className="relative inline-flex shrink-0" style={{ width: size, height: size }}>
      <svg viewBox="0 0 100 100" className="-rotate-90" aria-hidden>
        <circle
          cx="50"
          cy="50"
          r={r}
          fill="none"
          strokeWidth="9"
          className={light ? 'stroke-white/15' : 'stroke-line'}
        />
        <circle
          cx="50"
          cy="50"
          r={r}
          fill="none"
          strokeWidth="9"
          strokeLinecap="round"
          stroke={light ? '#5eead4' : '#127a78'}
          strokeDasharray={len}
          strokeDashoffset={len * (1 - value / 100)}
          opacity={value ? 1 : 0}
        />
      </svg>
      <span
        className={`absolute inset-0 flex items-center justify-center font-black ${light ? 'text-white' : 'text-fg'}`}
        style={{ fontSize: size / 4.6 }}
      >
        {value} %
      </span>
    </span>
  );
}

/** Le dossier ouvert : un voyage en quatre chapitres. */
function Journey({ study }: { study: Study }) {
  const next = study.steps.find((s) => s.count === 0);
  const NextIcon = next ? (ICONS[next.key] ?? Check) : Check;
  return (
    <section className="flex min-h-0 flex-1 flex-col" aria-label={`Parcours de ${study.name}`}>
      <div className={`relative shrink-0 overflow-hidden rounded-3xl px-6 py-3 ${HERO}`}>
        <span className="pointer-events-none absolute -top-24 right-40 size-72 rounded-full border border-white/10" />
        <span className="pointer-events-none absolute -bottom-32 right-16 size-80 rounded-full border border-white/10" />
        <div className="relative flex flex-wrap items-center gap-6">
          <Ring value={percent(study)} size={76} light />
          <div className="min-w-0 flex-1">
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-teal-200">Dossier en cours</p>
            <h2 className="font-serif text-2xl font-bold">{study.name}</h2>
            <p className="text-sm text-white/75">
              {[study.sector, study.objective].filter(Boolean).join(' · ') ||
                `${done(study)} étapes sur ${study.steps.length} franchies`}
            </p>
          </div>
          {next && (
            <Link
              to={next.path}
              className="group flex items-center gap-3 rounded-2xl bg-white/10 p-3 pr-5 ring-1 ring-white/20 backdrop-blur transition hover:bg-white/20"
            >
              <span className="flex size-12 items-center justify-center rounded-xl bg-white text-[#173b70]">
                <NextIcon className="size-6" aria-hidden />
              </span>
              <span>
                <span className="block text-[11px] uppercase tracking-widest text-teal-200">
                  À vous de jouer
                </span>
                <span className="block font-bold">{next.label}</span>
              </span>
              <ArrowRight className="size-5 transition group-hover:translate-x-1" aria-hidden />
            </Link>
          )}
        </div>
      </div>
      <div className="mt-3 grid gap-3 md:grid-cols-2 lg:min-h-0 lg:flex-1 xl:grid-cols-4">
        {CHAPTERS.map((c, ci) => {
          const steps = chapterSteps(study, c.keys);
          const made = steps.filter((s) => s.count > 0).length;
          return (
            <Card key={c.title} className="relative min-h-0 overflow-x-hidden overflow-y-auto p-3">
              <span className="absolute inset-x-0 top-0 h-1.5" style={{ background: c.color }} />
              <span
                className="pointer-events-none absolute -top-3 right-2 font-serif text-7xl font-black opacity-10"
                style={{ color: c.color }}
                aria-hidden
              >
                {ci + 1}
              </span>
              <h3 className="font-serif text-xl font-bold text-fg">{c.title}</h3>
              <p className="mb-2 text-xs text-fg-muted">
                {c.line} · {made}/{steps.length}
              </p>
              <ol>
                {steps.map((s, i) => {
                  const Icon = ICONS[s.key] ?? Check;
                  const active = s === next;
                  return (
                    <li key={s.key} className="relative pb-1 last:pb-0">
                      {i < steps.length - 1 && (
                        <span
                          className="absolute top-10 bottom-0 left-[1.45rem] border-l-2 border-dashed"
                          style={{ borderColor: s.count ? c.color : 'var(--color-line, #d9d5c8)' }}
                        />
                      )}
                      <Link
                        to={s.path}
                        className={`relative flex items-center gap-3 rounded-2xl p-1.5 transition hover:translate-x-1 hover:bg-surface-2 ${
                          active ? 'bg-surface-2' : ''
                        }`}
                      >
                        <span
                          className="relative flex size-9 shrink-0 items-center justify-center rounded-full border-2"
                          style={
                            s.count
                              ? { background: c.color, borderColor: c.color, color: '#fff' }
                              : {
                                  borderColor: active ? c.color : 'var(--color-line, #d9d5c8)',
                                  color: c.color,
                                }
                          }
                        >
                          <Icon className="size-4" aria-hidden />
                          {s.count > 0 && (
                            <span className="absolute -right-1 -bottom-1 flex size-4 items-center justify-center rounded-full bg-success text-white">
                              <Check className="size-3" aria-hidden />
                            </span>
                          )}
                        </span>
                        <span className="min-w-0">
                          <span className="block text-sm font-semibold leading-tight text-fg">{s.label}</span>
                          <span className="block text-xs text-fg-muted">
                            {s.count ? `${s.count} enregistré(s)` : active ? 'Prochaine étape' : 'À venir'}
                          </span>
                        </span>
                      </Link>
                    </li>
                  );
                })}
              </ol>
            </Card>
          );
        })}
      </div>
    </section>
  );
}

/** Une pochette de dossier : onglet, anneau d'avancement et les quatre chapitres. */
function Folder({
  study,
  onOpen,
  onToggle,
  onDeleted,
}: {
  study: Study;
  onOpen: () => void;
  onToggle: () => void;
  onDeleted: () => Promise<unknown>;
}) {
  const next = study.steps.find((x) => x.count === 0);
  const delivered = study.status === 'delivered';
  return (
    <article className="group relative pt-5 transition hover:-translate-y-1.5">
      <span
        className={`absolute top-0 left-0 flex h-8 items-center gap-2 rounded-t-2xl px-4 text-xs font-bold ${HERO}`}
      >
        <Building2 className="size-3.5" aria-hidden />
        {study.sector || 'Entreprise'}
      </span>
      <Card className="relative mt-2 overflow-hidden rounded-tl-none p-5 shadow-md group-hover:shadow-xl">
        <span className={`absolute inset-x-0 top-0 h-2 ${HERO}`} />
        {delivered && (
          <span className="pointer-events-none absolute top-16 right-4 -rotate-12 rounded-lg border-4 border-success/60 px-3 py-1 text-lg font-black uppercase tracking-widest text-success/70">
            Remis
          </span>
        )}
        <div className="flex items-center gap-4">
          <Ring value={percent(study)} size={84} />
          <div className="min-w-0">
            <h3 className="truncate font-serif text-2xl font-bold text-fg">{study.name}</h3>
            <p className="text-xs text-fg-muted">Ouvert le {formatDate(study.created_at).slice(0, 10)}</p>
            <p className="mt-1 text-sm text-fg-muted">
              {next ? `Prochaine : ${next.label}` : 'Parcours complet'}
            </p>
          </div>
        </div>
        <ul className="mt-4 grid grid-cols-4 gap-2" aria-label="Avancement par chapitre">
          {CHAPTERS.map((c) => {
            const steps = chapterSteps(study, c.keys);
            const made = steps.filter((x) => x.count > 0).length;
            return (
              <li key={c.title}>
                <span className="block h-1.5 overflow-hidden rounded-full bg-surface-2">
                  <span
                    className="block h-full rounded-full"
                    style={{ width: `${(100 * made) / (steps.length || 1)}%`, background: c.color }}
                  />
                </span>
                <span className="mt-1 block text-center text-[11px] font-semibold text-fg-muted">
                  {c.title}
                </span>
              </li>
            );
          })}
        </ul>
        <div className="mt-4 flex items-center justify-between gap-2">
          <Button variant="primary" icon={<ArrowRight className="size-4" />} onClick={onOpen}>
            Ouvrir le dossier
          </Button>
          <Button variant="ghost" size="sm" onClick={onToggle}>
            {delivered ? 'Rouvrir' : 'Marquer remis'}
          </Button>
          {done(study) === 0 && (
            <DeleteDossier name={study.name} path={`/studies/${study.id}`} onDeleted={onDeleted} />
          )}
        </div>
      </Card>
    </article>
  );
}

/** La méthode, en un coup d'œil : ce que chaque dossier va traverser. */
export function Method() {
  return (
    <section
      className={`relative mt-6 overflow-hidden rounded-3xl px-6 py-6 text-center ${HERO}`}
      aria-label="Notre méthode"
    >
      <span className="pointer-events-none absolute -right-16 -bottom-40 size-96 rounded-full border border-white/10" />
      <p className="text-xs font-semibold uppercase tracking-[0.2em] text-teal-200">Notre méthode</p>
      <h2 className="font-serif text-2xl font-bold">De l’inconnu à la preuve, en quatre chapitres</h2>
      <ol className="relative mt-6 grid gap-5 sm:grid-cols-2 xl:grid-cols-4">
        <span className="absolute top-6 right-[12.5%] left-[12.5%] hidden border-t-2 border-dashed border-white/25 xl:block" />
        {CHAPTERS.map((c, i) => (
          <li key={c.title} className="relative flex flex-col items-center">
            <span
              className="flex size-12 items-center justify-center rounded-full font-serif text-xl font-black text-white ring-4 ring-white/20"
              style={{ background: c.color }}
            >
              {i + 1}
            </span>
            <h3 className="mt-3 text-lg font-bold">{c.title}</h3>
            <p className="text-sm text-white/70">{c.line}</p>
            <ul className="mt-2 flex justify-center gap-2">
              {c.keys.map((k) => {
                const Icon = ICONS[k] ?? Check;
                return (
                  <li key={k} className="flex size-9 items-center justify-center rounded-xl bg-white/10">
                    <Icon className="size-4" aria-hidden />
                  </li>
                );
              })}
            </ul>
          </li>
        ))}
      </ol>
    </section>
  );
}

export function Dossiers() {
  const state = useApi<Study[]>('/studies');
  const toast = useToast();
  const fail = (e: unknown) => toast.show('error', (e as Error).message);
  const open = async (id: string) => {
    try {
      const { access_token } = await api.post<{ access_token: string }>(`/studies/${id}/open`);
      tokenStore.enter(access_token);
      window.location.assign('/parcours');
    } catch (e) {
      fail(e);
    }
  };
  return (
    <Async state={state}>
      {(rows) => (
        <div className="grid items-stretch gap-6 md:grid-cols-2 xl:grid-cols-3">
          {rows.map((s) => (
            <Folder
              key={s.id}
              study={s}
              onOpen={() => void open(s.id)}
              onDeleted={state.reload}
              onToggle={() =>
                void api
                  .patch(`/studies/${s.id}`, {
                    status: s.status === 'delivered' ? 'open' : 'delivered',
                  })
                  .then(() => state.reload())
                  .catch(fail)
              }
            />
          ))}
          <div className="flex min-h-64 flex-col items-center justify-center gap-3 rounded-3xl border-2 border-dashed border-accent/40 bg-surface/60 p-6 text-center transition hover:border-accent">
            <span className={`flex size-16 items-center justify-center rounded-full ${HERO}`}>
              <Plus className="size-8" aria-hidden />
            </span>
            <p className="font-serif text-xl font-bold text-fg">Une nouvelle entreprise ?</p>
            <p className="max-w-64 text-sm text-fg-muted">
              Un espace cloisonné, douze étapes guidées, un rapport à remettre.
            </p>
            <FormButton
              title="Ouvrir une nouvelle étude"
              intro="Un espace cloisonné est créé pour cette entreprise : rien n’est partagé avec les autres."
              fields={[
                { name: 'name', label: 'Nom de l’entreprise', required: true, minLength: 2 },
                { name: 'sector', label: 'Secteur d’activité' },
                { name: 'contact', label: 'Personne contact' },
                { name: 'objective', label: 'Objectif de l’étude', type: 'textarea' },
              ]}
              submit={(b) => api.post('/studies', b)}
              success="Dossier ouvert."
              confirmLabel="Créer le dossier"
              onDone={() => state.reload()}
            >
              Nouvelle étude
            </FormButton>
          </div>
        </div>
      )}
    </Async>
  );
}

/** Dans un dossier ouvert : où en est l'étude. */
export function JourneyPage() {
  const current = useApi<Study | null>('/studies/current');
  return (
    <>
      <PageHeader
        compact
        icon={<FolderKanban className="size-7" />}
        title="Parcours de l’étude"
        description="De la première visite au rapport final, étape par étape."
        live
      />
      <Async state={current}>
        {(study) =>
          study ? (
            <Journey study={study} />
          ) : (
            <Card className="p-8 text-center text-fg-muted">
              Cet espace n’est rattaché à aucun dossier d’étude.
            </Card>
          )
        }
      </Async>
    </>
  );
}
