import { useState, type ReactNode } from 'react';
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
  KeyRound,
  Anchor,
  Check,
  ChevronRight,
} from 'lucide-react';
import { DataTable, type Column } from '../../components/blocks/DataTable';
import { DetailHero, Gauge, Gauges } from '../../components/blocks/Detail';
import { Drawer } from '../../components/blocks/Drawer';
import { Async } from '../../components/ui/Async';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Card } from '../../components/ui/Card';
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
interface LedgerKey {
  key_id: string;
  algorithm: string;
  status: string;
  created_at: string;
}
interface AnchorItem {
  id: string;
  sink: string;
  status: string;
  block_index: number | null;
  anchored_at: string | null;
}

const Panel = ({ title, icon, children }: { title: string; icon: ReactNode; children: ReactNode }) => (
  <Card className="p-4">
    <h2 className="mb-2 flex items-center gap-2 text-sm font-bold text-fg">
      <span className="flex size-8 items-center justify-center rounded-xl bg-[image:var(--qairos-action)] text-white [&>svg]:size-4">
        {icon}
      </span>
      {title}
    </h2>
    {children}
  </Card>
);

const CHECKS = [
  ['Empreintes', 'chaque preuve est recalculée (SHA-256)'],
  ['Chaînage', 'chaque bloc porte l’empreinte du précédent'],
  ['Signatures', 'chaque bloc est signé en ML-DSA-65'],
] as const;

const message = (e: unknown) => (e instanceof ApiError ? e.detail : String(e));

export function LedgerPage() {
  const { can } = useAuth();
  const toast = useToast();
  const blocks = useApi<Block[]>('/ledger/blocks');
  const pending = useApi<{ id: string }[]>('/ledger/entries?pending=true');
  const keys = useApi<LedgerKey[]>('/ledger/keys');
  const anchors = useApi<AnchorItem[]>('/ledger/anchors?limit=50');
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
      await Promise.all([blocks.reload(), pending.reload(), keys.reload(), anchors.reload()]);
    } catch (e) {
      toast.show('error', 'Scellement impossible', message(e));
    } finally {
      setBusy(null);
    }
  };

  const [picked, setPicked] = useState<Block | null>(null);
  return (
    <>
      <PageHeader
        compact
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
      <section
        className={`relative mb-3 shrink-0 overflow-hidden rounded-3xl px-5 py-3 text-white ${verify && !verify.ok ? 'bg-[linear-gradient(120deg,#5b1220,#8f2335)]' : 'bg-[linear-gradient(120deg,#14254f,#173b70_55%,#127a78)]'}`}
      >
        <Lock className="pointer-events-none absolute -right-6 -bottom-10 size-48 text-white/8" aria-hidden />
        <div className="relative flex flex-wrap items-center gap-5" role="status">
          <span className="flex size-12 shrink-0 items-center justify-center rounded-full border-2 border-white/30 bg-white/10">
            {verify && !verify.ok ? <ShieldX className="size-8" /> : <ShieldCheck className="size-8" />}
          </span>
          <div className="min-w-0 flex-1">
            <h2 className="text-xl font-bold">
              {!verify ? 'Votre chaîne de confiance' : verify.ok ? 'Intégrité prouvée' : 'Anomalie détectée'}
            </h2>
            <p className="text-sm text-white/80">
              {!verify
                ? 'Un clic pour recalculer chaque empreinte, chaque chaînage et chaque signature.'
                : verify.ok
                  ? 'Empreintes, racines, chaînage et signatures vérifiés.'
                  : `Bloc ${verify.first_invalid?.block_index ?? '—'} : ${verify.first_invalid?.reason ?? ''}`}
            </p>
            {verify?.warnings?.map((w) => (
              <p key={w} className="text-xs text-[#ffd98a]">
                {w}
              </p>
            ))}
          </div>
          <dl className="flex gap-6 text-center">
            {[
              ['Blocs', blocks.data?.length ?? 0],
              ['Preuves scellées', blocks.data?.reduce((t, b) => t + b.entries_count, 0) ?? 0],
              ['En attente', pending.data?.length ?? 0],
            ].map(([label, value]) => (
              <div key={label}>
                <dd className="text-2xl font-black">{value}</dd>
                <dt className="text-[10px] tracking-wider text-white/70 uppercase">{label}</dt>
              </div>
            ))}
          </dl>
        </div>
      </section>
      <div className="grid gap-4 lg:min-h-0 lg:flex-1 lg:grid-cols-[minmax(0,1fr)_22rem] lg:grid-rows-[minmax(0,1fr)]">
        <div className="flex min-h-0 flex-col [&>div]:flex [&>div]:min-h-0 [&>div]:flex-1 [&>div]:flex-col">
          <Async state={blocks}>
            {(rows) => {
              const sorted = [...rows].sort((a, b) => b.index - a.index);
              const largest = Math.max(1, ...rows.map((b) => b.entries_count));
              const waiting = pending.data?.length ?? 0;
              return (
                <Card className="flex min-h-0 flex-col p-4">
                  <h2 className="mb-3 shrink-0 text-base font-bold text-fg">
                    La chaîne, du plus récent au plus ancien
                  </h2>
                  <ol className="fx-stagger flex min-h-0 flex-1 flex-col overflow-y-auto pr-1">
                    {waiting > 0 && (
                      <li className="relative pb-3 pl-12">
                        <span
                          className="absolute top-8 bottom-0 left-[17px] w-0.5 bg-line-strong"
                          aria-hidden
                        />
                        <span className="absolute top-2 left-0 flex size-9 items-center justify-center rounded-full border-2 border-dashed border-warning bg-surface text-warning">
                          <Hourglass className="size-4" aria-hidden />
                        </span>
                        <div className="rounded-2xl border-2 border-dashed border-warning/50 px-4 py-2.5">
                          <p className="text-sm font-bold text-fg">Prochain bloc</p>
                          <p className="text-xs text-fg-muted">
                            {waiting} preuve(s) prête(s) à être scellée(s)
                          </p>
                        </div>
                      </li>
                    )}
                    {sorted.map((b, i) => (
                      <li key={b.id} className="relative flex flex-1 flex-col pb-3 pl-12 last:pb-0">
                        {i < sorted.length - 1 && (
                          <span
                            className="absolute top-1/2 -bottom-6 left-[17px] w-0.5 bg-accent"
                            aria-hidden
                          />
                        )}
                        <span className="absolute top-1/2 left-0 flex size-9 -translate-y-1/2 items-center justify-center rounded-full bg-accent text-white">
                          <Link2 className="size-4" aria-hidden />
                        </span>
                        <button
                          type="button"
                          onClick={() => setPicked(b)}
                          className="group flex min-h-20 flex-1 items-center gap-4 rounded-2xl border border-line bg-surface px-4 py-3 text-left transition hover:border-accent hover:shadow-lg"
                        >
                          <span className="w-14 shrink-0 text-2xl font-black text-fg">#{b.index}</span>
                          <span className="min-w-0 flex-1">
                            <span className="flex flex-wrap items-center justify-between gap-x-3">
                              <span className="text-sm font-semibold text-fg">
                                {b.entries_count} preuve(s)
                              </span>
                              <span className="text-xs text-fg-muted">{formatDate(b.created_at)}</span>
                            </span>
                            <span className="mt-1.5 block h-2 overflow-hidden rounded-full bg-surface-2">
                              <span
                                className="block h-full rounded-full bg-[image:var(--qairos-action)]"
                                style={{ width: `${(b.entries_count / largest) * 100}%` }}
                              />
                            </span>
                            <span className="mt-1.5 flex flex-wrap items-center gap-x-4 font-mono text-[11px] text-fg-muted">
                              <span>empreinte {short(b.block_hash)}</span>
                              <span>précédent {b.index === 0 ? 'origine' : short(b.prev_hash)}</span>
                            </span>
                          </span>
                          <Lock className="size-4 shrink-0 text-success" aria-label="Scellé" />
                          <ChevronRight
                            className="size-4 shrink-0 text-fg-subtle transition group-hover:translate-x-1"
                            aria-hidden
                          />
                        </button>
                      </li>
                    ))}
                  </ol>
                </Card>
              );
            }}
          </Async>
        </div>
        <div className="flex min-h-0 flex-col gap-3 lg:overflow-y-auto">
          <Panel title="Trois contrôles" icon={<ShieldCheck />}>
            <ul className="space-y-1.5">
              {CHECKS.map(([name, hint]) => (
                <li key={name} className="flex items-center gap-2 text-xs">
                  <span
                    className={`flex size-5 shrink-0 items-center justify-center rounded-full ${verify?.ok ? 'bg-success text-white' : 'border border-line-strong text-fg-subtle'}`}
                  >
                    {verify?.ok && <Check className="size-3" strokeWidth={3} aria-label="Vérifié" />}
                  </span>
                  <span>
                    <strong className="text-fg">{name}</strong>
                    <span className="text-fg-muted"> — {hint}</span>
                  </span>
                </li>
              ))}
            </ul>
          </Panel>
          <Panel title="Clé de signature" icon={<KeyRound />}>
            {keys.data?.length ? (
              <ul className="space-y-2">
                {keys.data.map((k) => (
                  <li key={k.key_id} className="flex items-center justify-between gap-2 text-xs">
                    <span className="min-w-0">
                      <span className="block font-semibold text-fg">{k.algorithm}</span>
                      <span className="block truncate font-mono text-[11px] text-fg-muted" title={k.key_id}>
                        {k.key_id}
                      </span>
                    </span>
                    <Badge tone={k.status === 'active' ? 'success' : 'neutral'} dot>
                      {k.status === 'active' ? 'Active' : k.status === 'revoked' ? 'Révoquée' : 'Retirée'}
                    </Badge>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-fg-muted">La clé sera créée au premier scellement.</p>
            )}
          </Panel>
          <Panel title="Témoins extérieurs" icon={<Anchor />}>
            {anchors.data?.length ? (
              <ul className="space-y-1.5">
                {anchors.data.slice(0, 6).map((x) => (
                  <li key={x.id} className="flex items-center justify-between gap-2 text-xs">
                    <span className="text-fg">
                      <strong>{x.sink.toUpperCase()}</strong>
                      {x.block_index !== null && (
                        <span className="text-fg-muted"> · bloc #{x.block_index}</span>
                      )}
                    </span>
                    <Badge tone={x.status === 'anchored' ? 'success' : 'warning'} dot>
                      {x.status === 'anchored' ? 'Ancré' : x.status === 'failed' ? 'Échec' : 'En attente'}
                    </Badge>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-fg-muted">
                Aucun témoin extérieur enregistré : la chaîne repose sur ses signatures.
              </p>
            )}
          </Panel>
        </div>
      </div>
      <Drawer
        open={!!picked}
        onClose={() => setPicked(null)}
        title={picked ? `Bloc #${picked.index}` : ''}
        subtitle={picked ? `Scellé le ${formatDate(picked.created_at)}` : undefined}
      >
        {picked && (
          <dl className="space-y-3 text-sm">
            {[
              ['Preuves contenues', String(picked.entries_count)],
              ['Signature', picked.algorithm],
              ['Empreinte du bloc', picked.block_hash],
              ['Racine de Merkle', picked.merkle_root],
            ].map(([label, value]) => (
              <div key={label} className="rounded-2xl border border-line px-4 py-3">
                <dt className="text-xs text-fg-muted">{label}</dt>
                <dd className="font-mono text-xs break-all text-fg">{value}</dd>
              </div>
            ))}
          </dl>
        )}
      </Drawer>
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
