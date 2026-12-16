import { BadgeCheck, ClipboardCheck, ShieldAlert } from 'lucide-react';
import { DataTable, type Column } from '../../components/blocks/DataTable';
import { KpiCard } from '../../components/blocks/KpiCard';
import { Async } from '../../components/ui/Async';
import { Badge, BandBadge, bandKey, type Tone } from '../../components/ui/Badge';
import { Card, CardHeader } from '../../components/ui/Card';
import { PageHeader } from '../../components/ui/PageHeader';
import { ProgressBar } from '../../components/ui/States';
import { useApi } from '../../hooks/useApi';
import { formatDate } from '../../services/format';
import type { Mission, Risk } from '../../types/api';

const RISK_STATUS: Record<string, [string, Tone]> = {
  open: ['Ouvert', 'warning'],
  treated: ['Traité', 'accent'],
  accepted: ['Accepté', 'neutral'],
  closed: ['Clos', 'success'],
};

export function RisksPage() {
  const state = useApi<Risk[]>('/risks');
  const columns: Column<Risk>[] = [
    {
      key: 'title',
      header: 'Risque',
      sort: (a, b) => a.title.localeCompare(b.title),
      render: (r) => <span className="font-semibold text-fg">{r.title}</span>,
    },
    {
      key: 'level',
      header: 'Niveau',
      sort: (a, b) => a.level - b.level,
      render: (r) => (
        <div className="flex items-center gap-2">
          <BandBadge band={r.band} />
          <span className="text-xs text-fg-subtle">
            {r.likelihood}×{r.impact} = {r.level}
          </span>
        </div>
      ),
    },
    {
      key: 'res',
      header: 'Résiduel',
      sort: (a, b) => (a.residual_level ?? 0) - (b.residual_level ?? 0),
      render: (r) =>
        r.residual_level == null ? (
          <span className="text-fg-subtle">—</span>
        ) : (
          <div className="flex items-center gap-2">
            <BandBadge band={r.residual_band} />
            <span className="text-xs text-fg-subtle">{r.residual_level}</span>
          </div>
        ),
    },
    {
      key: 'status',
      header: 'Statut',
      sort: (a, b) => a.status.localeCompare(b.status),
      render: (r) => {
        const [l, t] = RISK_STATUS[r.status] ?? [r.status, 'neutral' as Tone];
        return (
          <Badge tone={t} dot>
            {l}
          </Badge>
        );
      },
    },
    {
      key: 'src',
      header: 'Origine',
      render: (r) => (r.source === 'ai' ? <Badge tone="primary">Brouillon IA</Badge> : 'Humain'),
    },
    {
      key: 'rev',
      header: 'Revue',
      sort: (a, b) => (a.review_date ?? '').localeCompare(b.review_date ?? ''),
      render: (r) => (r.review_date ? new Date(r.review_date).toLocaleDateString('fr-FR') : '—'),
    },
  ];
  return (
    <>
      <PageHeader
        icon={<ShieldAlert className="size-7" />}
        title="Gestion des risques"
        description="Registre des risques (probabilité × impact), niveau résiduel et statut. L’acceptation d’un risque est une décision humaine (RSSI ou direction)."
        live
      />
      <Async state={state}>
        {(rows) => (
          <div className="space-y-6">
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <KpiCard label="Risques" value={rows.length} icon={<ShieldAlert className="size-6" />} />
              <KpiCard
                label="Ouverts"
                value={rows.filter((r) => r.status === 'open').length}
                tone="text-warning"
              />
              <KpiCard
                label="Critiques ou élevés"
                value={
                  rows.filter(
                    (r) =>
                      r.status === 'open' && (bandKey(r.band) === 'critical' || bandKey(r.band) === 'high'),
                  ).length
                }
                tone="text-sev-high"
              />
              <KpiCard label="Acceptés" value={rows.filter((r) => r.status === 'accepted').length} />
            </div>
            <Card>
              <DataTable
                rows={rows}
                columns={columns}
                label="Risques"
                getId={(r) => r.id}
                searchText={(r) => `${r.title} ${r.status} ${r.band}`}
                searchPlaceholder="Rechercher un risque…"
                empty="Aucun risque enregistré."
              />
            </Card>
          </div>
        )}
      </Async>
    </>
  );
}

interface FrameworkSummary {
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
  compliance_rate: number | null;
  coverage_rate: number | null;
}
const pctOf = (v: number | null) => (v === null ? '—' : `${Math.round(v * 100)} %`);

export function CompliancePage() {
  const state = useApi<FrameworkSummary[]>('/compliance/summary');
  return (
    <>
      <PageHeader
        icon={<BadgeCheck className="size-7" />}
        title="Conformité"
        description="Taux de conformité et de couverture par référentiel. Les référentiels ne contiennent que des identifiants et intitulés courts, jamais le texte des normes."
        live
      />
      <Async state={state}>
        {(rows) =>
          rows.length === 0 ? (
            <Card>
              <p className="px-6 py-12 text-center text-sm text-fg-muted">
                Aucun référentiel importé pour cette organisation.
              </p>
            </Card>
          ) : (
            <div className="grid gap-4 lg:grid-cols-2">
              {rows.map((f) => (
                <Card key={f.framework_id}>
                  <CardHeader
                    title={f.name}
                    subtitle={`${f.code}${f.version ? ` · ${f.version}` : ''} · ${f.applicable} exigence(s) applicable(s) sur ${f.requirements_total}`}
                    actions={
                      f.unverified_sources > 0 ? (
                        <Badge tone="warning" title="Intitulés non encore confrontés au texte officiel">
                          {f.unverified_sources} source(s) non vérifiée(s)
                        </Badge>
                      ) : (
                        <Badge tone="success" dot>
                          Sources vérifiées
                        </Badge>
                      )
                    }
                  />
                  <div className="space-y-4 px-5 py-4">
                    <div>
                      <div className="mb-1 flex justify-between text-xs">
                        <span className="text-fg-muted">Conformité</span>
                        <span className="font-semibold text-fg">{pctOf(f.compliance_rate)}</span>
                      </div>
                      <ProgressBar value={(f.compliance_rate ?? 0) * 100} tone="success" />
                    </div>
                    <div>
                      <div className="mb-1 flex justify-between text-xs">
                        <span className="text-fg-muted">Couverture par des contrôles</span>
                        <span className="font-semibold text-fg">{pctOf(f.coverage_rate)}</span>
                      </div>
                      <ProgressBar value={(f.coverage_rate ?? 0) * 100} />
                    </div>
                    <div className="flex flex-wrap gap-2 pt-1">
                      <Badge tone="success" dot>
                        {f.counts.compliant} conformes
                      </Badge>
                      <Badge tone="warning" dot>
                        {f.counts.partial} partielles
                      </Badge>
                      <Badge tone="critical" dot>
                        {f.counts.non_compliant} non conformes
                      </Badge>
                      <Badge tone="neutral">{f.counts.not_assessed} non évaluées</Badge>
                      <Badge tone="neutral">{f.counts.not_covered} sans contrôle</Badge>
                    </div>
                  </div>
                </Card>
              ))}
            </div>
          )
        }
      </Async>
    </>
  );
}

const MISSION_STATUS: Record<string, [string, Tone]> = {
  planned: ['Planifiée', 'neutral'],
  in_progress: ['En cours', 'accent'],
  completed: ['Terminée', 'success'],
  closed: ['Clôturée', 'success'],
  cancelled: ['Annulée', 'neutral'],
};
export function AuditsPage() {
  const state = useApi<Mission[]>('/audits');
  const columns: Column<Mission>[] = [
    {
      key: 'name',
      header: 'Mission',
      sort: (a, b) => a.name.localeCompare(b.name),
      render: (m) => <span className="font-semibold text-fg">{m.name}</span>,
    },
    {
      key: 'tpl',
      header: 'Modèle',
      render: (m) =>
        m.template === 'pqc_readiness' ? (
          <Badge tone="primary">Préparation PQC</Badge>
        ) : (
          <Badge tone="neutral">Standard</Badge>
        ),
    },
    { key: 'camp', header: 'Campagne', render: (m) => m.campaign },
    {
      key: 'st',
      header: 'Statut',
      sort: (a, b) => a.status.localeCompare(b.status),
      render: (m) => {
        const [l, t] = MISSION_STATUS[m.status] ?? [m.status, 'neutral' as Tone];
        return (
          <Badge tone={t} dot>
            {l}
          </Badge>
        );
      },
    },
    { key: 'done', header: 'Terminée le', render: (m) => formatDate(m.completed_at) },
  ];
  return (
    <>
      <PageHeader
        icon={<ClipboardCheck className="size-7" />}
        title="Audits"
        description="Missions d’audit, tests de contrôles et constats. Le statut ne peut être modifié que par un humain autorisé."
        live
      />
      <Async state={state}>
        {(rows) => (
          <Card>
            <DataTable
              rows={rows}
              columns={columns}
              label="Missions d’audit"
              getId={(m) => m.id}
              searchText={(m) => `${m.name} ${m.campaign} ${m.status}`}
              searchPlaceholder="Rechercher une mission…"
              empty="Aucune mission d’audit."
            />
          </Card>
        )}
      </Async>
    </>
  );
}
