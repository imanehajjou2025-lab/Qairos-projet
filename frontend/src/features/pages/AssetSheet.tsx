import {
  ArrowDownRight,
  ArrowUpRight,
  Atom,
  Briefcase,
  Bug,
  Globe,
  History,
  KeyRound,
  Lock,
  Server,
} from 'lucide-react';
import type { ReactNode } from 'react';
import {
  DetailHero,
  Empty,
  Gauge,
  Gauges,
  InfoGrid,
  Section,
  Spotlight,
} from '../../components/blocks/Detail';
import { Tabs } from '../../components/blocks/Tabs';
import { Badge } from '../../components/ui/Badge';
import { useApi } from '../../hooks/useApi';
import { formatDate } from '../../services/format';
import type { Asset } from '../../types/api';
import { TYPE_ICON, TYPE_LABEL } from './assetLabels';

interface Confidentiality {
  x_years: number | null;
  contributions?: {
    service_id: string;
    service_name: string;
    confidentiality_years: number;
    direct: boolean;
    path: { name: string }[];
  }[];
}
interface Clock {
  vulnerable: boolean;
  y_years: number;
  p_exposure: number;
  deadline_date: string | null;
  late: boolean;
  state: string;
  computed_at: string;
}
interface Crypto {
  id: string;
  protocol: string;
  port: number | null;
  algorithm: string;
  usage: string;
  quantum_vulnerable: boolean;
  pqc_status: string;
}
interface Finding {
  id: string;
  cve_id: string;
  product: string | null;
  version: string | null;
  status: string;
  priority_score: number;
  in_kev: boolean;
}
interface Dependency {
  source_asset_id: string;
  target_asset_id: string;
}

const STATE: Record<string, [string, string]> = {
  late: ['Migration en retard', 'var(--qairos-sev-critical)'],
  urgent: ['Migration urgente', 'var(--qairos-sev-high)'],
  planned: ['Migration à planifier', 'var(--qairos-accent)'],
  not_applicable: ['Données non exposées au quantique', 'var(--qairos-sev-low)'],
};
const USAGE: Record<string, string> = {
  key_exchange: 'Échange de clés',
  signature: 'Signature',
  encryption: 'Chiffrement',
  hash: 'Empreinte',
};

/** Fiche 360° d'un actif : identité, exposition quantique, cryptographie, failles, liens et historique. */
export function AssetSheet({
  asset,
  assets,
  actions,
  historyKey,
}: {
  asset: Asset;
  assets: Asset[];
  actions?: ReactNode;
  historyKey: number;
}) {
  const x = useApi<Confidentiality>(`/assets/${asset.id}/confidentiality`);
  const clock = useApi<Clock>(`/quantum/clock/${asset.id}`);
  const crypto = useApi<Crypto[]>(`/crypto/assets?asset_id=${asset.id}&limit=200`);
  const findings = useApi<Finding[]>(`/findings?asset_id=${asset.id}&limit=1000`);
  const dependencies = useApi<Dependency[]>('/dependencies');
  const history = useApi<{ diff: Record<string, unknown>; created_at: string }[]>(
    `/assets/${asset.id}/history?v=${historyKey}`,
  );

  const Icon = TYPE_ICON[asset.type] ?? Server;
  const name = (id: string) => assets.find((a) => a.id === id)?.name ?? 'Actif archivé';
  const uses = (dependencies.data ?? []).filter((d) => d.source_asset_id === asset.id);
  const usedBy = (dependencies.data ?? []).filter((d) => d.target_asset_id === asset.id);
  const services = x.data?.contributions ?? [];
  const algorithms = crypto.data ?? [];
  const weak = algorithms.filter((c) => c.quantum_vulnerable).length;
  const open = (findings.data ?? [])
    .filter((f) => f.status === 'open')
    .sort((a, b) => b.priority_score - a.priority_score);
  const state = clock.data ? (STATE[clock.data.state] ?? [clock.data.state, 'var(--qairos-accent)']) : null;
  const exposure = clock.data ? Math.round(clock.data.p_exposure * 100) : 0;

  const identity: [string, string | null | undefined][] = [
    ['Nom d’hôte', asset.hostname],
    ['Adresse IP', asset.ip],
    ['Nom de domaine', asset.fqdn],
    ['Responsable', asset.owner],
  ];

  const overview = (
    <div className="space-y-5">
      <Spotlight
        ratio={exposure / 100}
        value={clock.data ? `${exposure} %` : '—'}
        color={state?.[1]}
        kicker="Horloge quantique"
        title={state?.[0] ?? 'Pas encore évalué'}
      >
        {clock.data
          ? `${clock.data.deadline_date ? `Commencer avant le ${new Date(clock.data.deadline_date).toLocaleDateString('fr-FR')} · ` : ''}durée de migration ${clock.data.y_years} an(s) · évalué le ${formatDate(clock.data.computed_at)}`
          : 'Lancez une évaluation depuis la page Horloge quantique.'}
      </Spotlight>
      <InfoGrid items={identity} />
      <Section title="Services métier portés" icon={<Briefcase className="size-4" />}>
        {services.length === 0 ? (
          <Empty icon={<Briefcase className="size-6" />}>Aucun service rattaché à cet actif.</Empty>
        ) : (
          <ul className="space-y-2">
            {services.map((s) => (
              <li
                key={s.service_id}
                className="flex items-center justify-between gap-3 rounded-xl border border-line bg-surface px-3 py-2"
              >
                <span className="min-w-0">
                  <span className="block font-semibold text-fg">{s.service_name}</span>
                  <span className="block truncate text-xs text-fg-muted">
                    {s.direct ? 'Rattachement direct' : s.path.map((p) => p.name).join(' → ')}
                  </span>
                </span>
                <Badge tone="accent">{s.confidentiality_years} ans</Badge>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </div>
  );

  const cryptography =
    algorithms.length === 0 ? (
      <Empty icon={<KeyRound className="size-6" />}>Aucune cryptographie inventoriée. Lancez un scan.</Empty>
    ) : (
      <div className="space-y-3">
        <p className="text-fg-muted">
          <strong className="text-fg">{weak}</strong> vulnérable(s) au quantique sur {algorithms.length}{' '}
          algorithme(s) observé(s).
        </p>
        <ul className="space-y-1.5">
          {[...algorithms]
            .sort((a, b) => Number(b.quantum_vulnerable) - Number(a.quantum_vulnerable))
            .map((c) => (
              <li
                key={c.id}
                className="flex items-center justify-between gap-3 rounded-xl border border-line bg-surface px-3 py-2"
              >
                <span className="min-w-0">
                  <span className="block truncate font-mono text-xs font-semibold text-fg">
                    {c.algorithm}
                  </span>
                  <span className="text-xs text-fg-muted">
                    {USAGE[c.usage] ?? c.usage} · {c.protocol.toUpperCase()} {c.port ?? ''}
                  </span>
                </span>
                <Badge
                  tone={
                    c.quantum_vulnerable
                      ? 'danger'
                      : c.pqc_status === 'not_applicable'
                        ? 'neutral'
                        : 'success'
                  }
                >
                  {c.quantum_vulnerable
                    ? 'Vulnérable'
                    : c.pqc_status === 'hybrid'
                      ? 'Hybride'
                      : c.pqc_status === 'pqc'
                        ? 'Post-quantique'
                        : 'Symétrique'}
                </Badge>
              </li>
            ))}
        </ul>
      </div>
    );

  const vulnerabilities =
    open.length === 0 ? (
      <Empty icon={<Bug className="size-6" />}>Aucune vulnérabilité ouverte connue.</Empty>
    ) : (
      <div className="space-y-3">
        <p className="text-fg-muted">
          <strong className="text-fg">{open.length}</strong> ouverte(s), dont{' '}
          <strong className="text-fg">{open.filter((f) => f.in_kev).length}</strong> exploitée(s) activement.
          Les plus prioritaires :
        </p>
        <ul className="space-y-1.5">
          {open.slice(0, 8).map((f) => (
            <li
              key={f.id}
              className="flex items-center justify-between gap-3 rounded-xl border border-line bg-surface px-3 py-2"
            >
              <span className="min-w-0">
                <span className="block font-mono text-xs font-semibold text-fg">{f.cve_id}</span>
                <span className="block truncate text-xs text-fg-muted">
                  {f.product} {f.version}
                </span>
              </span>
              <Badge tone={f.in_kev ? 'critical' : 'neutral'}>Priorité {Math.round(f.priority_score)}</Badge>
            </li>
          ))}
        </ul>
      </div>
    );

  const links = (title: string, icon: ReactNode, ids: string[]) => (
    <Section title={title} icon={icon}>
      {ids.length === 0 ? (
        <p className="text-fg-muted">Aucun.</p>
      ) : (
        <ul className="flex flex-wrap gap-2">
          {ids.map((id) => (
            <li
              key={id}
              className="rounded-full border border-line bg-surface px-3 py-1.5 font-semibold text-fg"
            >
              {name(id)}
            </li>
          ))}
        </ul>
      )}
    </Section>
  );

  const timeline = (
    <ol className="space-y-4 border-l-2 border-line pl-4">
      {(history.data ?? []).map((h, i) => (
        <li key={i} className="relative">
          <span className="absolute top-1 -left-[22px] size-2.5 rounded-full bg-accent" aria-hidden />
          <p className="font-semibold text-fg">
            {'created' in h.diff ? 'Création de l’actif' : 'Modification'}
          </p>
          <p className="text-xs text-fg-muted">
            {formatDate(h.created_at)}
            {'created' in h.diff ? '' : ` · ${Object.keys(h.diff).join(', ')}`}
          </p>
        </li>
      ))}
      {history.data?.length === 0 && <li className="text-fg-muted">Aucune modification.</li>}
    </ol>
  );

  return (
    <div className="space-y-4 text-sm">
      <DetailHero
        icon={<Icon aria-hidden />}
        actions={actions}
        badges={
          <>
            <Badge tone="accent">{TYPE_LABEL[asset.type] ?? asset.type}</Badge>
            {asset.internet_exposed ? (
              <Badge tone="warning">
                <Globe className="size-3" /> Exposé à Internet
              </Badge>
            ) : (
              <Badge tone="neutral">
                <Lock className="size-3" /> Interne
              </Badge>
            )}
          </>
        }
      />
      <Gauges>
        <Gauge label="Criticité" ratio={asset.criticality / 4} text={`${asset.criticality} / 4`} />
        <Gauge label="Niveau DGSSI" ratio={asset.dgssi_level / 4} text={`${asset.dgssi_level} / 4`} />
        <Gauge
          label="Secret à préserver"
          ratio={(x.data?.x_years ?? 0) / 25}
          text={x.data?.x_years == null ? '—' : `${x.data.x_years} ans`}
        />
      </Gauges>
      <Tabs
        tabs={[
          { id: 'overview', label: 'Aperçu', content: overview },
          { id: 'crypto', label: 'Cryptographie', count: algorithms.length, content: cryptography },
          { id: 'vulns', label: 'Failles', count: open.length, content: vulnerabilities },
          {
            id: 'links',
            label: 'Liens',
            count: uses.length + usedBy.length,
            content: (
              <div className="space-y-5">
                {links(
                  'Dépend de',
                  <ArrowUpRight className="size-4" />,
                  uses.map((d) => d.target_asset_id),
                )}
                {links(
                  'Utilisé par',
                  <ArrowDownRight className="size-4" />,
                  usedBy.map((d) => d.source_asset_id),
                )}
              </div>
            ),
          },
          {
            id: 'history',
            label: 'Historique',
            content: (
              <Section title="Journal de l’actif" icon={<History className="size-4" />}>
                {timeline}
              </Section>
            ),
          },
        ]}
      />
      {clock.data?.vulnerable && (
        <p className="flex items-start gap-2 text-xs text-fg-muted">
          <Atom className="mt-0.5 size-4 shrink-0 text-accent" aria-hidden />
          La probabilité d’exposition repose sur les hypothèses affichées dans l’Horloge quantique.
        </p>
      )}
    </div>
  );
}
