import {
  ArrowRight,
  Atom,
  Boxes,
  CalendarClock,
  Camera,
  CheckCircle2,
  Files,
  Download,
  FileBarChart,
  FileCode2,
  FileText,
  ListChecks,
  Scale,
  ShieldCheck,
} from 'lucide-react';
import { useState, type FormEvent, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { Constellation, SectionTitle, SolidTile } from '../../components/blocks/DashboardArt';
import { Button } from '../../components/ui/Button';
import { Card, CardHeader } from '../../components/ui/Card';
import { Field, Input, Select } from '../../components/ui/Form';
import { PageHeader } from '../../components/ui/PageHeader';
import { useToast } from '../../components/ui/Toast';
import { useApi } from '../../hooks/useApi';
import { api, ApiError, downloadFile } from '../../services/api';
import { useAuth } from '../auth/AuthContext';
import { formatDate } from '../../services/format';

interface Snapshot {
  id: string;
  label: string;
  created_at: string;
}
interface Report {
  id: string;
  format: 'pdf' | 'html';
  comparison: string | null;
  size: number;
  sha256: string;
  created_at: string;
  author: string | null;
}
interface Comparison {
  changed: { indicator: string; before: number | null; after: number | null; delta: number | null }[];
  unchanged: number;
}
/** Synthèse complète renvoyée par le Core (`/dashboard/report`). */
interface Summary {
  sections: {
    inventory: { assets: number; internet_exposed: number; critical_assets: number };
    findings: { open: number; open_kev: number; remediated: number };
    quantum: { assessed_assets: number; vulnerable_assets: number; late_assets: number };
    risks: { open: number; accepted: number; max_level: number };
    remediations: { total: number; overdue: number; awaiting_validation: number };
    audits: { open_findings: number };
    ledger: { blocks: number; pending_entries: number };
    compliance: {
      frameworks: {
        code: string;
        name: string;
        compliance_rate: number | null;
        coverage_rate: number | null;
      }[];
    };
  };
}

const INDICATORS: Record<string, string> = {
  'inventory.assets': 'Actifs suivis',
  'inventory.internet_exposed': 'Actifs exposés à Internet',
  'inventory.critical_assets': 'Actifs critiques',
  'findings.open': 'Vulnérabilités ouvertes',
  'findings.open_kev': 'Failles exploitées activement',
  'findings.remediated': 'Vulnérabilités corrigées',
  'quantum.assessed_assets': 'Actifs évalués (quantique)',
  'quantum.vulnerable_assets': 'Actifs vulnérables au quantique',
  'quantum.late_assets': 'Migrations en retard',
  'risks.total': 'Risques enregistrés',
  'risks.open': 'Risques ouverts',
  'risks.accepted': 'Risques acceptés',
  'risks.max_level': 'Niveau de risque maximal',
  'remediations.total': 'Actions correctives',
  'remediations.overdue': 'Corrections en retard',
  'remediations.awaiting_validation': 'Corrections à valider',
  'audits.open_findings': 'Constats d’audit ouverts',
  'ledger.blocks': 'Blocs scellés',
  'ledger.pending_entries': 'Preuves à sceller',
};
const GROUPS: Record<string, string> = {
  findings: 'Vulnérabilités',
  quantum: 'Quantique',
  risks: 'Risques',
  remediations: 'Corrections',
  audits: 'Audits',
};
const VALUES: Record<string, string> = {
  '1': 'priorité faible',
  '2': 'priorité moyenne',
  '3': 'priorité élevée',
  '4': 'priorité critique',
  low: 'niveau faible',
  medium: 'niveau moyen',
  high: 'niveau élevé',
  critical: 'niveau critique',
  closed: 'clôturées',
  applicable: 'à traiter',
  overdue: 'en retard',
};
const indicatorLabel = (key: string) => {
  const known = INDICATORS[key];
  if (known) return known;
  const [group = '', , ...rest] = key.split('.');
  const values = rest.map((v) => VALUES[v] ?? v).join(' ');
  return `${GROUPS[group] ?? group} : ${values || key}`;
};

const mean = (values: (number | null)[]) => {
  const known = values.filter((v): v is number => v !== null);
  return known.length ? known.reduce((a, b) => a + b, 0) / known.length : null;
};

const message = (e: unknown) => (e instanceof ApiError ? e.detail : String(e));

export function ReportingPage() {
  const { user } = useAuth();
  // Même règle que le Core : rapports et instantanés sont réservés à ces rôles.
  const allowed = ['rssi', 'auditor', 'executive', 'admin'].includes(user?.role ?? '');
  const snapshots = useApi<Snapshot[]>(allowed ? '/snapshots' : null);
  const toast = useToast();
  const [label, setLabel] = useState('');
  const [before, setBefore] = useState('');
  const [after, setAfter] = useState('');
  const comparing = before && after && before !== after;
  const comparison = useApi<Comparison>(
    comparing ? `/snapshots/compare?before=${before}&after=${after}` : null,
  );

  const get = async (path: string, filename: string) => {
    try {
      await downloadFile(path, filename);
    } catch (e) {
      toast.show('error', message(e));
    }
  };
  const capture = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await api.post('/snapshots', { label });
      setLabel('');
      await snapshots.reload();
    } catch (err) {
      toast.show('error', message(err));
    }
  };
  const summary = useApi<Summary>(allowed ? '/dashboard/report' : null);
  const history = useApi<Report[]>(allowed ? '/reports' : null);
  const [busy, setBusy] = useState(false);
  const download = (r: Report) => get(`/reports/${r.id}/download`, `qairos-rapport.${r.format}`);
  // Le rapport est d'abord enregistré par le Core (date, auteur, empreinte), puis téléchargé.
  const report = async (format: 'pdf' | 'html') => {
    if (busy) return;
    setBusy(true);
    try {
      const made = await api.post<Report>('/reports', {
        format,
        ...(comparing ? { before, after } : {}),
      });
      await history.reload();
      await download(made);
    } catch (e) {
      toast.show('error', message(e));
    } finally {
      setBusy(false);
    }
  };
  const reports = history.data ?? [];
  const latest = reports[0];
  const choices = (snapshots.data ?? []).map((s) => (
    <option key={s.id} value={s.id}>
      {s.label} — {formatDate(s.created_at)}
    </option>
  ));

  return (
    <div className="dashboard">
      <PageHeader
        icon={<FileBarChart className="size-7" />}
        title="Reporting"
        description="Des rapports clairs qui montrent le chemin parcouru, prêts pour la direction."
        live
        actions={
          allowed ? (
            <Button
              variant="primary"
              icon={<Download className="size-4" />}
              onClick={() => void report('pdf')}
            >
              Télécharger le rapport
            </Button>
          ) : undefined
        }
      />
      {!allowed && (
        <Card className="mb-4">
          <p className="px-5 py-4 text-sm text-fg-muted">
            Les rapports de synthèse et les instantanés sont réservés au RSSI, à l’auditeur, à la direction et
            à l’administrateur.
          </p>
        </Card>
      )}
      {allowed && summary.data && <Executive data={summary.data.sections} />}
      {allowed && (
        <div className="mb-4 flex flex-wrap gap-4">
          <SolidTile
            label="Rapports enregistrés"
            value={reports.length}
            hint={`${reports.filter((r) => r.format === 'pdf').length} au format PDF`}
            icon={<Files />}
            color="blue"
            to="#historique"
          />
          <SolidTile
            label="Dernier rapport"
            value={
              latest
                ? new Date(latest.created_at).toLocaleDateString('fr-FR', {
                    day: '2-digit',
                    month: '2-digit',
                  })
                : '—'
            }
            hint={latest ? formatDate(latest.created_at) : 'aucun rapport généré'}
            icon={<CalendarClock />}
            color="teal"
            to="#historique"
          />
          <SolidTile
            label="Instantanés"
            value={snapshots.data?.length ?? 0}
            hint="points de comparaison"
            icon={<Camera />}
            color="navy"
            to="#avant-apres"
          />
          <SolidTile
            label="Preuves scellées"
            value={summary.data?.sections.ledger.blocks ?? 0}
            hint="bloc(s) signé(s) ML-DSA"
            icon={<ShieldCheck />}
            color="green"
            to="/ledger"
          />
        </div>
      )}
      <div className={allowed ? 'space-y-4' : 'hidden'}>
        <SectionTitle hint="Choisissez le format selon votre lecteur">Vos livrables</SectionTitle>
        <div className="grid gap-4 md:grid-cols-3">
          <Deliverable
            icon={<FileText className="size-6" />}
            title="Rapport PDF"
            audience="Pour la direction et l’audit"
            text="La synthèse mise en page, prête à imprimer ou à joindre à un dossier."
            onClick={() => void report('pdf')}
          />
          <Deliverable
            icon={<FileCode2 className="size-6" />}
            title="Rapport HTML"
            audience="Pour partager à l’écran"
            text="Le même rapport, lisible dans n’importe quel navigateur."
            onClick={() => void report('html')}
          />
          <Deliverable
            icon={<Boxes className="size-6" />}
            title="CBOM CycloneDX"
            audience="Pour les équipes techniques"
            text="L’inventaire cryptographique au format standard, exploitable par d’autres outils."
            onClick={() => void get('/crypto/cbom', 'qairos-cbom.cdx.json')}
          />
        </div>

        <SectionTitle hint="Chaque rapport généré est conservé avec sa date, son auteur et son empreinte">
          <span id="historique">Rapports enregistrés</span>
        </SectionTitle>
        <Card>
          {reports.length === 0 ? (
            <p className="px-5 py-10 text-center text-sm text-fg-muted">
              Aucun rapport pour l’instant : générez-en un ci-dessus.
            </p>
          ) : (
            <div className="max-h-96 overflow-auto">
              <table className="w-full min-w-[40rem] text-sm">
                <thead className="sticky top-0 bg-surface text-left text-xs text-fg-subtle uppercase">
                  <tr>
                    {['Date et heure', 'Format', 'Comparaison', 'Généré par', 'Taille', 'Empreinte', ''].map(
                      (h) => (
                        <th key={h} className="px-4 py-3 font-semibold">
                          {h}
                        </th>
                      ),
                    )}
                  </tr>
                </thead>
                <tbody>
                  {reports.map((r) => (
                    <tr key={r.id} className="border-t border-line transition hover:bg-surface-2">
                      <td className="px-4 py-2.5 font-medium whitespace-nowrap text-fg">
                        {formatDate(r.created_at)}
                      </td>
                      <td className="px-4 py-2.5">
                        <span className="rounded-full border border-accent/40 bg-accent/10 px-2 py-0.5 text-xs font-bold text-fg uppercase">
                          {r.format}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 text-fg-muted">{r.comparison ?? '—'}</td>
                      <td className="px-4 py-2.5 text-fg-muted">{r.author ?? '—'}</td>
                      <td className="px-4 py-2.5 whitespace-nowrap text-fg-muted">
                        {Math.ceil(r.size / 1024)} Ko
                      </td>
                      <td className="px-4 py-2.5 font-mono text-xs text-fg-subtle" title={r.sha256}>
                        {r.sha256.slice(0, 12)}…
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        <Button
                          icon={<Download className="size-4" />}
                          aria-label={`Télécharger le rapport du ${formatDate(r.created_at)}`}
                          onClick={() => void download(r)}
                        >
                          Télécharger
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <SectionTitle hint="Prouvez vos progrès d’une date à l’autre">
          <span id="avant-apres">Avant / après</span>
        </SectionTitle>
        <div className="grid gap-4 lg:grid-cols-[1fr_1.6fr]">
          <Card>
            <CardHeader title="Instantanés" subtitle="Photographiez vos indicateurs aujourd’hui." />
            <form className="flex flex-wrap gap-2 px-5 py-4" onSubmit={(e) => void capture(e)}>
              <Input
                aria-label="Nom de l’instantané"
                placeholder="Ex. Avant migration"
                value={label}
                maxLength={100}
                onChange={(e) => setLabel(e.target.value)}
                className="min-w-40 flex-1"
              />
              <Button type="submit" variant="primary" disabled={!label.trim()}>
                Capturer
              </Button>
            </form>
            <ol className="mx-5 mb-5 max-h-64 overflow-y-auto border-l-2 border-line">
              {(snapshots.data ?? []).map((snap) => (
                <li key={snap.id} className="relative pb-3 pl-4 text-sm last:pb-0">
                  <span
                    className="bg-signature absolute top-1.5 -left-[5px] size-2 rounded-full"
                    aria-hidden
                  />
                  <span className="block font-medium text-fg">{snap.label}</span>
                  <span className="text-xs text-fg-subtle">{formatDate(snap.created_at)}</span>
                </li>
              ))}
            </ol>
          </Card>
          <Card>
            <CardHeader
              title="Comparer deux instantanés"
              subtitle="La comparaison choisie est ajoutée aux rapports PDF et HTML."
            />
            <div className="grid gap-3 px-5 py-4 sm:grid-cols-2">
              <Field label="Avant" htmlFor="snap-before">
                <Select id="snap-before" value={before} onChange={(e) => setBefore(e.target.value)}>
                  <option value="">Choisir…</option>
                  {choices}
                </Select>
              </Field>
              <Field label="Après" htmlFor="snap-after">
                <Select id="snap-after" value={after} onChange={(e) => setAfter(e.target.value)}>
                  <option value="">Choisir…</option>
                  {choices}
                </Select>
              </Field>
            </div>
            {comparing && comparison.data ? (
              <div className="border-t border-line px-5 py-4 text-sm">
                <p className="text-xs text-fg-muted">
                  {comparison.data.changed.length} indicateur(s) modifié(s), {comparison.data.unchanged}{' '}
                  inchangé(s).
                </p>
                <ul className="mt-3 space-y-3">
                  {comparison.data.changed.map((c) => (
                    <Change key={c.indicator} {...c} />
                  ))}
                </ul>
              </div>
            ) : (
              <p className="border-t border-line px-5 py-8 text-center text-sm text-fg-muted">
                Choisissez deux instantanés différents pour voir ce qui a changé.
              </p>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}

const URGENCY = [
  { label: 'Urgent', color: 'var(--qairos-sev-critical)' },
  { label: 'Important', color: 'var(--qairos-sev-high)' },
  { label: 'À planifier', color: 'var(--qairos-accent)' },
] as const;
const verdict = (v: number | null) =>
  v === null ? 'Non mesuré' : v >= 0.8 ? 'Solide' : v >= 0.4 ? 'À renforcer' : 'À lancer';

/** La synthèse lisible par la direction : bulletin de posture et feuille de route. */
function Executive({ data }: { data: Summary['sections'] }) {
  const { findings, quantum, risks, remediations, audits, ledger, compliance } = data;
  const conformity = mean(compliance.frameworks.map((f) => f.compliance_rate));
  const coverage = mean(compliance.frameworks.map((f) => f.coverage_rate));
  const safe = quantum.assessed_assets
    ? (quantum.assessed_assets - quantum.vulnerable_assets) / quantum.assessed_assets
    : null;
  // [nombre, verbe, sujet, urgence, page]
  const actions = [
    [quantum.late_assets, 'Migrer', 'actif(s) en retard post-quantique', 0, '/quantum'],
    [findings.open_kev, 'Corriger', 'faille(s) exploitée(s) activement', 0, '/q-threat'],
    [remediations.overdue, 'Relancer', 'correction(s) en retard', 1, '/q-control'],
    [risks.open, 'Décider', 'risque(s) ouvert(s) à traiter', 1, '/risks'],
    [findings.open, 'Planifier', 'vulnérabilité(s) à corriger', 2, '/q-threat'],
    [audits.open_findings, 'Traiter', 'constat(s) d’audit', 2, '/audits'],
    [ledger.pending_entries, 'Sceller', 'preuve(s) en attente', 2, '/ledger'],
  ] as const;
  const todo = actions.filter(([n]) => n > 0).slice(0, 4);
  const gauges = [
    ['Résistance quantique', safe, `${quantum.assessed_assets} actif(s) évalué(s)`, Atom],
    ['Conformité', conformity, `moyenne de ${compliance.frameworks.length} référentiel(s)`, Scale],
    ['Couverture des contrôles', coverage, 'part des exigences évaluées', ListChecks],
  ] as const;
  return (
    <div className="mb-4 space-y-4">
      <SectionTitle hint="Calculée à partir de vos données actuelles">L’essentiel en un regard</SectionTitle>
      <div className="grid gap-4 lg:grid-cols-2">
        <section className="relative overflow-hidden rounded-2xl bg-[linear-gradient(140deg,#0E2547,#173B70_55%,#0F6F73)] p-4 text-white shadow-lg dark:bg-[linear-gradient(140deg,#081426,#10294F_55%,#0C4F53)]">
          <Constellation className="right-0 bottom-0 h-3/4 w-2/3 text-[#8ff0e6] opacity-25" />
          <p className="relative text-[11px] font-semibold tracking-[0.18em] text-[#8ff0e6] uppercase">
            Bulletin de posture
          </p>
          <ul className="relative mt-3 space-y-2.5">
            {gauges.map(([name, value, hint, Icon]) => (
              <li key={name} className="flex items-center gap-3">
                <span className="flex size-9 shrink-0 items-center justify-center rounded-xl border border-white/25 bg-white/10">
                  <Icon className="size-4.5 text-[#8ff0e6]" aria-hidden />
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex items-baseline justify-between gap-2">
                    <span className="font-semibold">{name}</span>
                    <span className="text-lg font-bold">
                      {value === null ? '—' : `${Math.round(value * 100)} %`}
                    </span>
                  </div>
                  <div className="mt-1 h-1.5 rounded-full bg-white/15">
                    <div
                      className="h-1.5 rounded-full bg-[linear-gradient(90deg,#5EEAD4,#93C5FD)] shadow-[0_0_12px_rgb(94_234_212/0.8)]"
                      style={{ width: `${value ? Math.max(value * 100, 2) : 0}%` }}
                    />
                  </div>
                  <div className="mt-1 flex justify-between gap-2 text-xs text-white/70">
                    <span>{hint}</span>
                    <span className="font-semibold text-white/90">{verdict(value)}</span>
                  </div>
                </div>
              </li>
            ))}
          </ul>
        </section>
        <Card className="flex flex-col">
          <CardHeader title="Feuille de route" subtitle="Vos prochaines décisions, par urgence" />
          {todo.length === 0 ? (
            <p className="flex flex-col items-center gap-2 px-5 py-10 text-sm text-fg-muted">
              <CheckCircle2 className="size-8 text-success" aria-hidden />
              Aucune action urgente.
            </p>
          ) : (
            <ol className="grid flex-1 gap-2 p-3 sm:auto-cols-fr sm:grid-flow-col">
              {todo.map(([n, verb, subject, urgency, to], i) => {
                const level = URGENCY[urgency];
                return (
                  <li key={subject}>
                    <Link
                      to={to}
                      className="group relative flex h-full flex-col overflow-hidden rounded-xl border px-3 py-2.5 transition duration-300 hover:-translate-y-1 hover:shadow-lg"
                      style={{
                        borderColor: `color-mix(in srgb, ${level.color} 45%, transparent)`,
                        background: `color-mix(in srgb, ${level.color} 9%, var(--qairos-surface))`,
                      }}
                    >
                      <span
                        className="pointer-events-none absolute -right-2 -bottom-3 text-5xl font-black opacity-10"
                        style={{ color: level.color }}
                        aria-hidden
                      >
                        {i + 1}
                      </span>
                      <span className="flex items-center gap-1.5 text-[11px] font-bold tracking-wide text-fg-muted uppercase">
                        <span
                          className="size-2 rounded-full"
                          style={{ background: level.color }}
                          aria-hidden
                        />
                        {level.label}
                      </span>
                      <span className="mt-1 text-xl font-bold text-fg">{n}</span>
                      <span className="text-xs text-fg-muted">{subject}</span>
                      <span className="mt-auto flex items-center gap-1.5 pt-3 text-sm font-semibold text-fg">
                        {verb}
                        <ArrowRight className="size-4 transition group-hover:translate-x-1" aria-hidden />
                      </span>
                    </Link>
                  </li>
                );
              })}
            </ol>
          )}
        </Card>
      </div>
    </div>
  );
}

function Deliverable({
  icon,
  title,
  audience,
  text,
  onClick,
}: {
  icon: ReactNode;
  title: string;
  audience: string;
  text: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="group flex flex-col items-start gap-3 rounded-3xl border border-line bg-surface p-5 text-left shadow-[var(--shadow-card)] transition duration-300 hover:-translate-y-1.5 hover:border-accent hover:shadow-xl"
    >
      <span className="flex size-12 items-center justify-center rounded-2xl bg-[linear-gradient(135deg,#173B70,#159A91)] text-white shadow-md transition group-hover:scale-110 group-hover:-rotate-6">
        {icon}
      </span>
      <span>
        <span className="block text-base font-bold text-fg">{title}</span>
        <span className="text-xs font-semibold text-accent">{audience}</span>
      </span>
      <span className="text-sm text-fg-muted">{text}</span>
      <span className="mt-auto flex items-center gap-1.5 text-sm font-semibold text-fg">
        <Download className="size-4" aria-hidden />
        Télécharger
      </span>
    </button>
  );
}

function Change({ indicator, before, after }: Comparison['changed'][number]) {
  const max = Math.max(before ?? 0, after ?? 0) || 1;
  const bar = (value: number | null, name: string, color: string) => (
    <div className="flex items-center gap-2 text-xs">
      <span className="w-10 text-fg-subtle">{name}</span>
      <span className="h-2 flex-1 rounded-full bg-surface-2">
        <span
          className={`block h-2 rounded-full ${color}`}
          style={{ width: `${((value ?? 0) / max) * 100}%` }}
        />
      </span>
      <span className="w-10 text-right font-semibold text-fg">{value ?? '—'}</span>
    </div>
  );
  return (
    <li>
      <p className="mb-1 font-medium text-fg">{indicatorLabel(indicator)}</p>
      {bar(before, 'Avant', 'bg-[#8a97ad]')}
      {bar(after, 'Après', 'bg-[#159A91]')}
    </li>
  );
}
