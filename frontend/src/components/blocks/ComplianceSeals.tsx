import {
  BookOpenCheck,
  Cloud,
  Compass,
  Fingerprint,
  Gauge,
  KeyRound,
  Landmark,
  ListChecks,
  Network,
  Scale,
  ShieldCheck,
  Sparkles,
  UserCheck,
  type LucideIcon,
} from 'lucide-react';
import { useId } from 'react';

export interface FrameworkSummary {
  framework_id: string;
  code: string;
  name: string;
  version: string | null;
  requirements_total: number;
  not_applicable: number;
  applicable: number;
  unverified_sources: number;
  counts: {
    compliant: number;
    partial: number;
    non_compliant: number;
    not_assessed: number;
    not_covered: number;
  };
  coverage_rate: number | null;
  compliance_rate: number | null;
}

/** L'identité de chaque référentiel : un mot, un symbole, une couleur. */
const IDENTITY: Record<string, [string, LucideIcon, string]> = {
  'ISO-27001': ['Gouvernance', Landmark, '#2F67B3'],
  'ISO-27001-ANNEXA': ['Mesures', ListChecks, '#4F55C9'],
  'ISO-27002': ['Bonnes pratiques', BookOpenCheck, '#1D87B8'],
  'ISO-27005': ['Risques', Gauge, '#D97B29'],
  'MA-LOI-05-20': ['Cybersécurité', ShieldCheck, '#159A91'],
  'MA-LOI-09-08': ['Vie privée', Fingerprint, '#B4478F'],
  'MA-DECRET-2-08-518': ['Signature', KeyRound, '#B08918'],
  'MA-DECRET-2-09-165': ['Données perso.', UserCheck, '#C9546C'],
  'MA-DECRET-2-21-406': ['Application cyber', Network, '#2E8B57'],
  'MA-DECRET-2-24-921': ['Cloud', Cloud, '#3A93D4'],
  'NIST-CSF': ['Cadre cyber', Compass, '#7C5CBF'],
};
const identity = (code: string): [string, LucideIcon, string] =>
  IDENTITY[code] ?? [code, ShieldCheck, '#5B6B82'];

const short = (name: string) =>
  (name.split(' — ')[0] ?? name)
    .replace('NIST Cybersecurity Framework', 'NIST CSF')
    .replace('ISO/IEC', 'ISO')
    .replace('marocaine ', '')
    .replace('n° ', '')
    .replace('Annexe A', '· Annexe A');

/** Le geste le plus utile sur un référentiel, déduit de ses chiffres. */
function nextStep(f: FrameworkSummary): string {
  const n = f.counts;
  if (n.non_compliant) return `${n.non_compliant} écart(s) à corriger`;
  if (n.partial) return `${n.partial} exigence(s) à achever`;
  if (n.not_assessed) return `${n.not_assessed} contrôle(s) à évaluer`;
  if (n.not_covered) return `${n.not_covered} exigence(s) à protéger`;
  return 'Bouclier complet';
}

interface Branch {
  code: string;
  role: string;
  children?: Branch[];
  /** Texte de rattachement qui n'est pas chargé comme référentiel. */
  ghost?: string;
}

/** La hiérarchie : la loi puis ses textes d'application, la norme puis ses guides. */
const TREES: { title: string; subtitle: string; roots: Branch[] }[] = [
  {
    title: 'Droit marocain',
    subtitle: 'La loi, puis ses décrets d’application',
    roots: [
      {
        code: 'MA-LOI-05-20',
        role: 'Loi',
        children: [
          { code: 'MA-DECRET-2-21-406', role: 'Décret d’application' },
          { code: 'MA-DECRET-2-24-921', role: 'Décret · Cloud' },
        ],
      },
      {
        code: 'MA-LOI-09-08',
        role: 'Loi',
        children: [{ code: 'MA-DECRET-2-09-165', role: 'Décret d’application' }],
      },
      {
        code: 'LOI-53-05',
        role: 'Loi',
        ghost: 'Loi 53-05 · échanges électroniques',
        children: [{ code: 'MA-DECRET-2-08-518', role: 'Décret d’application' }],
      },
    ],
  },
  {
    title: 'Normes et cadres',
    subtitle: 'L’exigence certifiable, puis ses guides',
    roots: [
      {
        code: 'ISO-27001',
        role: 'Norme certifiable',
        children: [
          { code: 'ISO-27001-ANNEXA', role: 'Annexe des mesures' },
          { code: 'ISO-27002', role: 'Guide des mesures' },
          { code: 'ISO-27005', role: 'Guide des risques' },
        ],
      },
      { code: 'NIST-CSF', role: 'Cadre volontaire' },
    ],
  },
];
const PLACED = new Set(
  TREES.flatMap((t) => t.roots).flatMap(function codes(b: Branch): string[] {
    return [b.code, ...(b.children ?? []).flatMap(codes)];
  }),
);

/** Un sceau officiel : texte en couronne, symbole au centre, arc qui se remplit avec la conformité. */
function Seal({
  ratio,
  color,
  Icon,
  legend,
  size,
}: {
  ratio: number;
  color: string;
  Icon: LucideIcon;
  legend: string;
  size: string;
}) {
  const id = useId().replace(/:/g, '');
  const length = 2 * Math.PI * 57;
  return (
    <span className={`${size} relative block aspect-square`}>
      <svg viewBox="0 0 120 120" className="size-full overflow-visible" aria-hidden>
        {/* Bord cranté du cachet */}
        <circle cx="60" cy="60" r="52" fill={color} fillOpacity="0.09" />
        <circle
          className="seal-teeth"
          cx="60"
          cy="60"
          r="52"
          fill="none"
          stroke={color}
          strokeWidth="5"
          strokeDasharray="2.2 3.25"
        />
        <circle cx="60" cy="60" r="46" fill="none" stroke={color} strokeWidth="1.2" />
        <circle cx="60" cy="60" r="31" fill="none" stroke={color} strokeWidth="1" strokeDasharray="1 3" />
        <path id={id} d="M60 60 m-38.5 0 a38.5 38.5 0 1 1 77 0 a38.5 38.5 0 1 1 -77 0" fill="none" />
        <text fontSize="9" fontWeight="800" letterSpacing="1.4" fill={color}>
          <textPath href={`#${id}`} startOffset="25%" textAnchor="middle">
            {legend}
          </textPath>
          <textPath href={`#${id}`} startOffset="75%" textAnchor="middle">
            ★ QAIROS ★
          </textPath>
        </text>
        {ratio > 0 && (
          <circle
            cx="60"
            cy="60"
            r="57"
            fill="none"
            stroke="var(--qairos-success)"
            strokeWidth="4"
            strokeLinecap="round"
            strokeDasharray={`${length * ratio} ${length}`}
            transform="rotate(-90 60 60)"
          />
        )}
      </svg>
      <span className="absolute inset-0 flex flex-col items-center justify-center" style={{ color }}>
        <Icon className="size-[24%]" strokeWidth={1.7} aria-hidden />
        <span className="text-[13px] leading-tight font-black">{Math.round(ratio * 100)}%</span>
      </span>
    </span>
  );
}

function Node({
  branch,
  rows,
  open,
  root = false,
  tilt = 0,
}: {
  branch: Branch;
  rows: FrameworkSummary[];
  open: (id: string) => void;
  root?: boolean;
  tilt?: number;
}) {
  const f = rows.find((x) => x.code === branch.code);
  const [word, Icon, color] = identity(branch.code);
  const children = (branch.children ?? []).filter((c) => rows.some((x) => x.code === c.code));
  if (!f && !(branch.ghost && children.length)) return null;
  const size = root ? 'w-[clamp(6rem,17vh,9rem)]' : 'w-[clamp(4.8rem,13.5vh,7rem)]';
  return (
    <li className="compliance-branch flex flex-col items-center">
      {f ? (
        <button
          type="button"
          onClick={() => open(f.framework_id)}
          title={`${f.name} — ${branch.role} : ${nextStep(f)}`}
          className="group flex flex-col items-center gap-0.5 rounded-3xl px-1 text-center"
        >
          <span
            className="transition duration-300 group-hover:scale-110 group-hover:rotate-0! group-focus-visible:scale-110"
            style={{ rotate: `${tilt}deg` }}
          >
            <Seal
              ratio={f.compliance_rate ?? 0}
              color={color}
              Icon={Icon}
              legend={word.toUpperCase()}
              size={size}
            />
          </span>
          <span
            className={`${root ? 'text-sm' : 'text-xs'} whitespace-nowrap font-bold text-fg group-hover:text-accent`}
          >
            {short(f.name)}
          </span>
          <span className="text-[10px] tracking-wide text-fg-muted uppercase">{branch.role}</span>
        </button>
      ) : (
        <span
          className="flex flex-col items-center gap-0.5 px-1 text-center"
          title="Texte de rattachement, non chargé"
        >
          <span className={`${size} aspect-square p-[7%]`}>
            <span className="flex size-full items-center justify-center rounded-full border-2 border-dashed border-line-strong text-fg-subtle">
              <Scale className="size-[34%]" strokeWidth={1.5} aria-hidden />
            </span>
          </span>
          <span className="text-sm font-bold text-fg-muted">Loi 53-05</span>
          <span className="text-[10px] tracking-wide text-fg-muted uppercase">Loi · non chargée</span>
        </span>
      )}
      {children.length > 0 && (
        <ul className="compliance-children">
          {children.map((child, i) => (
            <Node key={child.code} branch={child} rows={rows} open={open} tilt={i % 2 ? 6 : -6} />
          ))}
        </ul>
      )}
    </li>
  );
}

/** La conformité en un regard : un diplôme où chaque texte est un sceau à décrocher. */
export function ComplianceSeals({ rows, open }: { rows: FrameworkSummary[]; open: (id: string) => void }) {
  // Un référentiel ajouté plus tard et absent de la hiérarchie reste visible.
  const others = rows.filter((f) => !PLACED.has(f.code)).map((f) => ({ code: f.code, role: 'Référentiel' }));
  const total = rows.reduce((t, f) => t + f.requirements_total, 0);
  const protectedCount = total - rows.reduce((t, f) => t + f.counts.not_covered, 0);
  const average = rows.reduce((t, f) => t + (f.compliance_rate ?? 0), 0) / (rows.length || 1);
  // La priorité : d'abord les écarts constatés, puis le travail déjà engagé.
  const engaged = (f: FrameworkSummary) =>
    (f.counts.non_compliant + f.counts.partial) * 1000 + f.counts.compliant + f.counts.not_assessed;
  const focus = [...rows].sort((a, b) => engaged(b) - engaged(a))[0] as FrameworkSummary;

  return (
    <section className="compliance-paper flex min-h-0 flex-col rounded-[2rem] p-3 lg:flex-1">
      <div className="compliance-frame flex min-h-0 flex-1 flex-col rounded-3xl px-4 py-3 lg:overflow-y-auto">
        <header className="flex flex-wrap items-center gap-4">
          <div className="min-w-0 flex-1">
            <h2 className="font-serif text-xl font-bold text-fg italic">Diplôme de conformité</h2>
            <p className="text-xs text-fg-muted">
              {protectedCount} exigence(s) sur {total} protégée(s) · {Math.round(average * 100)} % du diplôme
              décroché
            </p>
          </div>
          <button
            type="button"
            onClick={() => open(focus.framework_id)}
            className="flex items-center gap-2 rounded-full bg-[image:var(--qairos-action)] px-4 py-2 text-sm font-semibold text-white transition hover:-translate-y-0.5 hover:shadow-lg"
          >
            <Sparkles className="size-4" aria-hidden />
            Prochain sceau : {identity(focus.code)[0]}
          </button>
        </header>
        <div className="flex flex-1 flex-wrap items-center justify-center gap-x-3 gap-y-4 py-2">
          {TREES.map((tree, index) => (
            <div
              key={tree.title}
              className={`flex flex-col items-center gap-3 self-stretch ${index ? 'border-line border-l border-dashed pl-5' : 'pr-2'}`}
            >
              <h3 className="flex items-center gap-2 text-[11px] font-bold tracking-[0.2em] text-fg-muted uppercase">
                <span aria-hidden>❖</span>
                {tree.title}
                <span aria-hidden>❖</span>
              </h3>
              <ul className="fx-stagger flex flex-1 flex-wrap items-start justify-center gap-x-4 gap-y-3">
                {[...tree.roots, ...(index === 1 ? others : [])].map((branch) => (
                  <Node key={branch.code} branch={branch} rows={rows} open={open} root />
                ))}
              </ul>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
