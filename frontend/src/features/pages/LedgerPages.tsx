import { useState } from 'react';
import {
  BadgeCheck,
  Download,
  FilePlus2,
  ScrollText,
  ShieldCheck,
  ShieldX,
  Link2,
  Lock,
  Hourglass,
  CalendarClock,
} from 'lucide-react';
import { DataTable, type Column } from '../../components/blocks/DataTable';
import { DetailHero, Gauge, Gauges } from '../../components/blocks/Detail';
import { Drawer } from '../../components/blocks/Drawer';
import { Async } from '../../components/ui/Async';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Card, CardHeader } from '../../components/ui/Card';
import { Field, Input } from '../../components/ui/Form';
import { ConfirmDialog, Modal } from '../../components/ui/Overlay';
import { PageHeader } from '../../components/ui/PageHeader';
import { useToast } from '../../components/ui/Toast';
import { useApi } from '../../hooks/useApi';
import { ApiError, api, downloadFile } from '../../services/api';
import { formatDate } from '../../services/format';
import type { Block, LedgerVerify } from '../../types/api';
import { useAuth } from '../auth/AuthContext';

const short = (h: string) => `${h.slice(0, 10)}…${h.slice(-6)}`;
const message = (e: unknown) => (e instanceof ApiError ? e.detail : String(e));

export function LedgerPage() {
  const { can } = useAuth();
  const toast = useToast();
  const blocks = useApi<Block[]>('/ledger/blocks');
  const pending = useApi<{ id: string }[]>('/ledger/entries?pending=true');
  const [verify, setVerify] = useState<LedgerVerify | null>(null);
  const [busy, setBusy] = useState<'verify' | 'seal' | null>(null);
  const [confirmSeal, setConfirmSeal] = useState(false);

  const runVerify = async () => {
    setBusy('verify');
    try {
      setVerify(await api.get<LedgerVerify>('/ledger/verify?external=true'));
    } catch (e) {
      toast.show('error', 'Vérification impossible', message(e));
    } finally {
      setBusy(null);
    }
  };
  const seal = async () => {
    setBusy('seal');
    try {
      await api.post('/ledger/seal');
      toast.show('success', 'Bloc scellé', 'Les preuves en attente ont été signées en ML-DSA-65.');
      setConfirmSeal(false);
      await Promise.all([blocks.reload(), pending.reload()]);
    } catch (e) {
      toast.show('error', 'Scellement impossible', message(e));
    } finally {
      setBusy(null);
    }
  };

  const columns: Column<Block>[] = [
    {
      key: 'idx',
      header: 'Bloc',
      sort: (a, b) => a.index - b.index,
      render: (b) => <span className="font-semibold text-fg">#{b.index}</span>,
    },
    {
      key: 'entries',
      header: 'Preuves',
      sort: (a, b) => a.entries_count - b.entries_count,
      render: (b) => b.entries_count,
    },
    {
      key: 'merkle',
      header: 'Racine de Merkle',
      render: (b) => (
        <span className="font-mono text-xs" title={b.merkle_root}>
          {short(b.merkle_root)}
        </span>
      ),
    },
    {
      key: 'hash',
      header: 'Empreinte du bloc',
      render: (b) => (
        <span className="font-mono text-xs" title={b.block_hash}>
          {short(b.block_hash)}
        </span>
      ),
    },
    { key: 'alg', header: 'Signature', render: (b) => <Badge tone="primary">{b.algorithm}</Badge> },
    {
      key: 'date',
      header: 'Scellé le',
      sort: (a, b) => a.created_at.localeCompare(b.created_at),
      render: (b) => formatDate(b.created_at),
    },
  ];
  return (
    <>
      <PageHeader
        icon={<ScrollText className="size-7" />}
        title="Registre signé"
        description="La confiance se prouve : des preuves scellées en signature post-quantique, infalsifiables."
        live
        actions={
          <>
            <Button
              variant="secondary"
              icon={<ShieldCheck className="size-4" />}
              loading={busy === 'verify'}
              onClick={() => void runVerify()}
            >
              Vérifier l’intégrité
            </Button>
            <Button
              variant="secondary"
              onClick={() =>
                void downloadFile('/ledger/export', 'registre.json').catch((e: unknown) =>
                  toast.show('error', 'Export impossible', message(e)),
                )
              }
            >
              Exporter
            </Button>
            {can('ledger.seal') && (
              <Button
                variant="primary"
                icon={<ScrollText className="size-4" />}
                onClick={() => setConfirmSeal(true)}
                disabled={!pending.data?.length}
              >
                Sceller ({pending.data?.length ?? 0})
              </Button>
            )}
          </>
        }
      />
      {verify && (
        <Card className={`mb-6 ${verify.ok ? 'border-success/50' : 'border-danger/60'}`}>
          <div className="flex items-start gap-3 px-5 py-4" role="status">
            {verify.ok ? (
              <ShieldCheck className="mt-0.5 size-6 shrink-0 text-success" />
            ) : (
              <ShieldX className="mt-0.5 size-6 shrink-0 text-danger" />
            )}
            <div className="min-w-0 text-sm">
              <p className={`font-semibold ${verify.ok ? 'text-success' : 'text-danger'}`}>
                {verify.ok
                  ? 'Registre intègre : empreintes, racines, chaînage et signatures vérifiés.'
                  : 'Anomalie détectée dans le registre.'}
              </p>
              {!verify.ok && verify.first_invalid && (
                <p className="mt-1 text-fg-muted">
                  Premier élément invalide : bloc {verify.first_invalid.block_index ?? '—'} —{' '}
                  {verify.first_invalid.reason}
                </p>
              )}
              {verify.warnings?.map((w) => (
                <p key={w} className="mt-1 text-xs text-warning">
                  {w}
                </p>
              ))}
            </div>
          </div>
        </Card>
      )}
      <Async state={blocks}>
        {(rows) => (
          <div className="space-y-6">
            <Card>
              <CardHeader title="Blocs" subtitle="Du plus ancien au plus récent" />
              <DataTable
                rows={rows}
                columns={columns}
                label="Blocs du registre"
                insights={(all) => [
                  {
                    label: 'Chaîne de blocs',
                    value: all.length,
                    hint: 'blocs chaînés et signés ML-DSA-65',
                    icon: <Link2 />,
                  },
                  {
                    label: 'Preuves scellées',
                    value: all.reduce((t, b) => t + b.entries_count, 0),
                    hint: 'devenues infalsifiables',
                    icon: <Lock />,
                    tone: 'good',
                  },
                  {
                    label: 'En attente',
                    value: pending.data?.length ?? 0,
                    hint: 'à sceller dans le prochain bloc',
                    icon: <Hourglass />,
                    tone: pending.data?.length ? 'warn' : 'good',
                  },
                  {
                    label: 'Dernier scellement',
                    value: new Date(Math.max(...all.map((b) => Date.parse(b.created_at)))).toLocaleDateString(
                      'fr-FR',
                    ),
                    hint: 'bloc le plus récent',
                    icon: <CalendarClock />,
                  },
                ]}
                getId={(b) => b.id}
                pageSize={10}
                empty="Aucun bloc : le registre est vide."
              />
            </Card>
          </div>
        )}
      </Async>
      <ConfirmDialog
        open={confirmSeal}
        title="Sceller les preuves en attente"
        confirmLabel="Sceller"
        busy={busy === 'seal'}
        onConfirm={() => void seal()}
        onClose={() => setConfirmSeal(false)}
      >
        {pending.data?.length ?? 0} preuve(s) vont former un nouveau bloc signé en ML-DSA-65. Un bloc scellé
        ne peut plus être modifié.
      </ConfirmDialog>
    </>
  );
}

interface CertItem {
  evidence_id: string;
  title: string;
  sha256: string;
  created_at: string;
}
interface Certificate {
  certificate_id?: string;
  title: string;
  statement?: string;
  issued_at?: string;
  organization?: { name: string };
  evidence?: { title?: string; sha256: string }[];
  anchors?: { sink: string; reference?: string; status?: string }[];
  signature?: unknown;
}
interface EntryItem {
  id: string;
  evidence_id: string;
  sha256: string;
  added_at: string;
}

export function CertificatesPage() {
  const { can } = useAuth();
  const toast = useToast();
  const list = useApi<CertItem[]>('/ledger/certificates');
  const sealed = useApi<EntryItem[]>(can('ledger.seal') ? '/ledger/entries?pending=false' : null);
  const [open, setOpen] = useState<{ item: CertItem; cert: Certificate } | null>(null);
  const [issuing, setIssuing] = useState(false);
  const [title, setTitle] = useState('');
  const [statement, setStatement] = useState('');
  const [chosen, setChosen] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  const view = async (item: CertItem) => {
    try {
      setOpen({ item, cert: await api.get<Certificate>(`/ledger/certificates/${item.evidence_id}`) });
    } catch (e) {
      toast.show('error', 'Lecture impossible', message(e));
    }
  };
  const download = (c: Certificate, name: string) => {
    const url = URL.createObjectURL(new Blob([JSON.stringify(c, null, 2)], { type: 'application/json' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = `${name.replace(/[^\w-]+/g, '_')}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };
  const issue = async () => {
    setBusy(true);
    try {
      await api.post('/ledger/certificates', { title, statement, evidence_ids: chosen });
      toast.show('success', 'Certificat émis', 'Signé en ML-DSA-65 ; il sera scellé au prochain bloc.');
      setIssuing(false);
      setTitle('');
      setStatement('');
      setChosen([]);
      await list.reload();
    } catch (e) {
      toast.show('error', 'Émission impossible', message(e));
    } finally {
      setBusy(false);
    }
  };

  const columns: Column<CertItem>[] = [
    {
      key: 't',
      header: 'Certificat',
      sort: (a, b) => a.title.localeCompare(b.title),
      render: (c) => <span className="font-semibold text-fg">{c.title}</span>,
    },
    {
      key: 'h',
      header: 'Empreinte SHA-256',
      render: (c) => (
        <span className="font-mono text-xs" title={c.sha256}>
          {short(c.sha256)}
        </span>
      ),
    },
    {
      key: 'd',
      header: 'Émis le',
      sort: (a, b) => a.created_at.localeCompare(b.created_at),
      render: (c) => formatDate(c.created_at),
    },
  ];
  return (
    <>
      <PageHeader
        icon={<ShieldCheck className="size-7" />}
        title="Preuves vérifiables"
        description="Donnez à vos partenaires la preuve, pas seulement votre parole : des certificats qu’ils vérifient seuls."
        live
        actions={
          can('ledger.seal') && (
            <Button
              variant="primary"
              icon={<FilePlus2 className="size-4" />}
              onClick={() => setIssuing(true)}
            >
              Émettre un certificat
            </Button>
          )
        }
      />
      <Async state={list}>
        {(rows) => (
          <Card>
            <DataTable
              rows={rows}
              columns={columns}
              label="Certificats"
              insights={(all) => [
                {
                  label: 'Certificats émis',
                  value: all.length,
                  hint: 'vérifiables par un tiers',
                  icon: <BadgeCheck />,
                  tone: 'good',
                },
                {
                  label: 'Dernière émission',
                  value: new Date(Math.max(...all.map((v) => Date.parse(v.created_at)))).toLocaleDateString(
                    'fr-FR',
                  ),
                  hint: 'certificat le plus récent',
                  icon: <CalendarClock />,
                },
              ]}
              getId={(c) => c.evidence_id}
              onRowClick={(c) => void view(c)}
              searchText={(c) => c.title}
              searchPlaceholder="Rechercher un certificat…"
              empty="Aucun certificat émis."
            />
          </Card>
        )}
      </Async>
      <Drawer
        open={!!open}
        onClose={() => setOpen(null)}
        title={open?.item.title ?? ''}
        subtitle={open?.cert.issued_at ? `Émis le ${formatDate(open.cert.issued_at)}` : undefined}
      >
        {open && (
          <div className="space-y-5 text-sm">
            <DetailHero
              icon={<BadgeCheck aria-hidden />}
              badges={<Badge tone="success">Certificat signé</Badge>}
            />
            <p className="rounded-xl border border-line bg-surface-2 p-3 text-fg">{open.cert.statement}</p>
            <Gauges>
              <Gauge label="Preuves" ratio={1} text={open.cert.evidence?.length ?? 0} />
              <Gauge
                label="Ancrages"
                ratio={(open.cert.anchors?.length ?? 0) / 4}
                text={open.cert.anchors?.length ?? 0}
              />
              <Gauge
                label="Organisation"
                ratio={1}
                text={<span className="text-sm">{open.cert.organization?.name}</span>}
              />
            </Gauges>
            <div>
              <p className="mb-2 text-xs font-semibold tracking-wider text-fg-subtle uppercase">
                Preuves couvertes
              </p>
              <ul className="space-y-1.5">
                {open.cert.evidence?.map((e) => (
                  <li key={e.sha256} className="rounded-lg border border-line bg-surface-2/50 px-3 py-2">
                    <p className="text-fg">{e.title ?? 'Preuve'}</p>
                    <p className="font-mono text-[11px] text-fg-subtle">{e.sha256}</p>
                  </li>
                ))}
              </ul>
            </div>
            <div>
              <p className="mb-2 text-xs font-semibold tracking-wider text-fg-subtle uppercase">
                Ancrages externes
              </p>
              {open.cert.anchors?.length ? (
                <div className="flex flex-wrap gap-2">
                  {open.cert.anchors.map((a, i) => (
                    <Badge key={i} tone="accent" dot>
                      {a.sink.toUpperCase()}
                      {a.status ? ` · ${a.status}` : ''}
                    </Badge>
                  ))}
                </div>
              ) : (
                <p className="text-fg-muted">Aucun ancrage externe à ce jour.</p>
              )}
            </div>
            <Button
              icon={<Download className="size-4" />}
              onClick={() => download(open.cert, open.item.title)}
            >
              Télécharger le certificat (JSON)
            </Button>
            <p className="text-xs text-fg-subtle">
              Vérification par un tiers :{' '}
              <code className="font-mono">
                python scripts/qairos_verify_certificate.py certificat.json --public-key &lt;clé obtenue hors
                bande&gt;
              </code>
            </p>
          </div>
        )}
      </Drawer>
      <Modal
        open={issuing}
        title="Émettre un certificat de conformité"
        onClose={() => setIssuing(false)}
        width="max-w-2xl"
        footer={
          <>
            <Button variant="ghost" onClick={() => setIssuing(false)} disabled={busy}>
              Annuler
            </Button>
            <Button
              variant="primary"
              loading={busy}
              disabled={title.trim().length < 3 || statement.trim().length < 3 || chosen.length === 0}
              onClick={() => void issue()}
            >
              Émettre et signer
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          <Field label="Titre" htmlFor="c-title">
            <Input id="c-title" value={title} onChange={(e) => setTitle(e.target.value)} />
          </Field>
          <Field
            label="Énoncé"
            htmlFor="c-stmt"
            hint="Ce que vous attestez, par exemple « Migration du VPN en TLS hybride effectuée »."
          >
            <Input id="c-stmt" value={statement} onChange={(e) => setStatement(e.target.value)} />
          </Field>
          <div>
            <p className="mb-2 text-xs font-semibold text-fg-muted">Preuves scellées à inclure</p>
            {sealed.data?.length ? (
              <ul className="max-h-56 space-y-1 overflow-y-auto rounded-lg border border-line p-2">
                {sealed.data.map((e) => (
                  <li key={e.id}>
                    <label className="flex cursor-pointer items-center gap-2 rounded px-2 py-1.5 text-xs hover:bg-surface-2">
                      <input
                        type="checkbox"
                        checked={chosen.includes(e.evidence_id)}
                        onChange={(ev) =>
                          setChosen((c) =>
                            ev.target.checked ? [...c, e.evidence_id] : c.filter((x) => x !== e.evidence_id),
                          )
                        }
                      />
                      <span className="font-mono text-fg-muted">{short(e.sha256)}</span>
                      <span className="text-fg-subtle">{formatDate(e.added_at)}</span>
                    </label>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="rounded-lg border border-line px-3 py-4 text-xs text-fg-muted">
                Aucune preuve scellée disponible. Scellez d’abord des preuves dans le registre.
              </p>
            )}
          </div>
        </div>
      </Modal>
    </>
  );
}
