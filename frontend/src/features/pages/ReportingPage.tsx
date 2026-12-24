import { Download, FileBarChart } from 'lucide-react';
import { useState, type FormEvent } from 'react';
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
    <>
      <PageHeader
        icon={<FileBarChart className="size-7" />}
        title="Reporting"
        description="Rapport de synthèse, inventaire cryptographique et comparaison avant / après."
        live
      />
      {!allowed && (
        <Card className="mb-4">
          <p className="px-5 py-4 text-sm text-fg-muted">
            Les rapports de synthèse et les instantanés sont réservés au RSSI, à l’auditeur, à la direction et
            à l’administrateur.
          </p>
        </Card>
      )}
      <div className={allowed ? 'grid gap-4 lg:grid-cols-2' : 'hidden'}>
        <Card>
          <CardHeader
            title="Exports"
            subtitle="Le rapport inclut la comparaison si deux instantanés sont choisis."
          />
          <div className="flex flex-wrap gap-2 px-5 py-4">
            <Button
              variant="primary"
              icon={<Download className="size-4" />}
              onClick={() => void report('pdf')}
            >
              Rapport PDF
            </Button>
            <Button icon={<Download className="size-4" />} onClick={() => void report('html')}>
              Rapport HTML
            </Button>
            <Button
              icon={<Download className="size-4" />}
              onClick={() => void get('/crypto/cbom', 'qairos-cbom.json')}
            >
              CBOM CycloneDX
            </Button>
          </div>
        </Card>
        <Card>
          <CardHeader title="Instantanés" subtitle="Photographie des indicateurs à un instant donné." />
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
        </Card>
      </div>
      <Card className={allowed ? 'mt-4' : 'hidden'}>
        <CardHeader title="Comparer deux instantanés" />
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
        {comparing && comparison.data && (
          <div className="border-t border-line px-5 py-4 text-sm">
            <p className="text-xs text-fg-muted">
              {comparison.data.changed.length} indicateur(s) modifié(s), {comparison.data.unchanged}{' '}
              inchangé(s).
            </p>
            <ul className="mt-2 divide-y divide-line">
              {comparison.data.changed.map((c) => (
                <li key={c.indicator} className="flex flex-wrap justify-between gap-2 py-1.5">
                  <span className="text-fg">{c.indicator}</span>
                  <span className="text-fg-muted">
                    {c.before ?? '—'} → {c.after ?? '—'}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </Card>
    </>
  );
}
