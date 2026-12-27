import {
  ArrowRight,
  Boxes,
  CheckCircle2,
  Clock3,
  Download,
  FileBarChart,
  FileCode2,
  FileText,
  ShieldAlert,
  Wrench,
} from 'lucide-react';
import { useState, type FormEvent, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { SectionTitle, SolidTile } from '../../components/blocks/DashboardArt';
import { Ring } from '../../components/blocks/DashboardCharts';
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
  const report = (format: 'pdf' | 'html') =>
    get(
      `/reports/summary?format=${format}${comparing ? `&before=${before}&after=${after}` : ''}`,
      `qairos-rapport.${format}`,
    );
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
            onClick={() => void get('/crypto/cbom', 'qairos-cbom.json')}
          />
        </div>

        <SectionTitle hint="Prouvez vos progrès d’une date à l’autre">Avant / après</SectionTitle>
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

/** La synthèse lisible par la direction : trois jauges, les chiffres clés et les actions conseillées. */
function Executive({ data }: { data: Summary['sections'] }) {
  const { inventory, findings, quantum, risks, remediations, audits, ledger, compliance } = data;
  const conformity = mean(compliance.frameworks.map((f) => f.compliance_rate));
  const coverage = mean(compliance.frameworks.map((f) => f.coverage_rate));
  const safe = quantum.assessed_assets
    ? (quantum.assessed_assets - quantum.vulnerable_assets) / quantum.assessed_assets
    : null;
  const actions = [
    [
      quantum.late_assets,
      `Lancer la migration post-quantique de ${quantum.late_assets} actif(s) en retard.`,
      '/quantum',
    ],
    [
      findings.open_kev,
      `Corriger en priorité ${findings.open_kev} faille(s) exploitée(s) activement.`,
      '/q-threat',
    ],
    [remediations.overdue, `Relancer ${remediations.overdue} correction(s) en retard.`, '/q-control'],
    [risks.open, `Décider du traitement de ${risks.open} risque(s) ouvert(s).`, '/risks'],
    [findings.open, `Planifier la correction de ${findings.open} vulnérabilité(s) ouverte(s).`, '/q-threat'],
    [audits.open_findings, `Traiter ${audits.open_findings} constat(s) d’audit.`, '/audits'],
    [
      coverage !== null && coverage < 0.5 ? 1 : 0,
      'Évaluer davantage de contrôles : la couverture moyenne est encore faible.',
      '/compliance',
    ],
    [ledger.pending_entries, `Sceller ${ledger.pending_entries} preuve(s) en attente.`, '/ledger'],
  ] as const;
  const todo = actions.filter(([n]) => n > 0).slice(0, 5);
  const gauges = [
    ['Actifs évalués hors menace quantique', safe, `${quantum.assessed_assets} actif(s) évalué(s)`],
    ['Conformité moyenne', conformity, `${compliance.frameworks.length} référentiel(s)`],
    ['Couverture des évaluations', coverage, 'part des exigences évaluées'],
  ] as const;
  return (
    <div className="mb-4 space-y-4">
      <SectionTitle hint="Calculée à partir de vos données actuelles">L’essentiel en un regard</SectionTitle>
      <div className="grid gap-4 lg:grid-cols-[1.3fr_1fr]">
        <Card>
          <ul className="grid h-full gap-4 px-5 py-6 sm:grid-cols-3">
            {gauges.map(([name, value, hint]) => (
              <li key={name} className="flex flex-col items-center text-center">
                <Ring value={value} size={124} label={name} />
                <span className="mt-2 text-sm font-semibold text-fg">{name}</span>
                <span className="text-xs text-fg-subtle">{hint}</span>
              </li>
            ))}
          </ul>
        </Card>
        <Card>
          <CardHeader title="Actions conseillées" subtitle="Par ordre d’urgence" />
          {todo.length === 0 ? (
            <p className="flex flex-col items-center gap-2 px-5 py-8 text-sm text-fg-muted">
              <CheckCircle2 className="size-8 text-success" aria-hidden />
              Aucune action urgente.
            </p>
          ) : (
            <ol className="space-y-1.5 px-4 py-4">
              {todo.map(([, text, to], i) => (
                <li key={text}>
                  <Link
                    to={to}
                    className="group flex items-center gap-3 rounded-xl px-2 py-2 text-sm transition hover:bg-surface-2"
                  >
                    <span className="bg-signature flex size-7 shrink-0 items-center justify-center rounded-full text-xs font-bold text-white">
                      {i + 1}
                    </span>
                    <span className="flex-1 text-fg">{text}</span>
                    <ArrowRight
                      className="size-4 text-fg-subtle transition group-hover:translate-x-1"
                      aria-hidden
                    />
                  </Link>
                </li>
              ))}
            </ol>
          )}
        </Card>
      </div>
      <div className="flex flex-wrap gap-4">
        <SolidTile
          label="Actifs suivis"
          value={inventory.assets}
          hint={`${inventory.internet_exposed} exposés à Internet`}
          icon={<Boxes />}
          color="blue"
          to="/assets"
        />
        <SolidTile
          label="Vulnérables au quantique"
          value={quantum.vulnerable_assets}
          hint={`${quantum.late_assets} en retard`}
          icon={<Clock3 />}
          color={quantum.vulnerable_assets ? 'red' : 'teal'}
          to="/quantum"
        />
        <SolidTile
          label="Risques ouverts"
          value={risks.open}
          hint={`niveau max ${risks.max_level}`}
          icon={<ShieldAlert />}
          color={risks.max_level >= 15 ? 'red' : 'navy'}
          to="/risks"
        />
        <SolidTile
          label="Actions correctives"
          value={remediations.total}
          hint={`${remediations.overdue} en retard`}
          icon={<Wrench />}
          color="green"
          to="/q-control"
        />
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
