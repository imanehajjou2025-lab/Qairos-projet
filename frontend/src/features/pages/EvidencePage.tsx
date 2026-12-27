import { FileCheck2, Upload, Fingerprint, HardDrive, CalendarClock, Layers } from 'lucide-react';
import { DataTable, type Column } from '../../components/blocks/DataTable';
import { FormButton, options } from '../../components/blocks/FormDialog';
import { Async } from '../../components/ui/Async';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Card } from '../../components/ui/Card';
import { PageHeader } from '../../components/ui/PageHeader';
import { useToast } from '../../components/ui/Toast';
import { useApi } from '../../hooks/useApi';
import { api, downloadFile } from '../../services/api';
import { formatDate } from '../../services/format';
import { useAuth } from '../auth/AuthContext';

interface Evidence {
  id: string;
  created_at: string;
  kind: string;
  title: string;
  original_filename: string;
  size_bytes: number;
  sha256: string;
}

const KINDS = options([
  ['document', 'Document'],
  ['tool_report', 'Rapport d’outil'],
  ['export', 'Export'],
  ['attestation', 'Attestation'],
  ['package', 'Paquet'],
]);

const size = (n: number) =>
  n < 1024 * 1024 ? `${Math.ceil(n / 1024)} Ko` : `${(n / 1048576).toFixed(1)} Mo`;

export function EvidencePage() {
  const state = useApi<Evidence[]>('/evidence');
  const { can } = useAuth();
  const toast = useToast();
  const fail = (e: Error) => toast.show('error', e.message);
  const verify = (id: string) =>
    void api
      .post<{ ok: boolean }>(`/evidence/${id}/verify`)
      .then(
        (r) =>
          r.ok
            ? toast.show('success', 'Fichier intact : son empreinte est identique.')
            : toast.show('error', 'Le fichier ne correspond plus à son empreinte.'),
        fail,
      );
  const columns: Column<Evidence>[] = [
    {
      key: 'title',
      header: 'Preuve',
      sort: (a, b) => a.title.localeCompare(b.title),
      render: (e) => (
        <div>
          <p className="font-semibold text-fg">{e.title}</p>
          <p className="text-[11px] text-fg-subtle">
            {e.original_filename} · {size(e.size_bytes)}
          </p>
        </div>
      ),
    },
    {
      key: 'kind',
      header: 'Nature',
      render: (e) => <Badge tone="accent">{KINDS.find((k) => k.value === e.kind)?.label ?? e.kind}</Badge>,
    },
    {
      key: 'sha',
      header: 'Empreinte SHA-256',
      render: (e) => (
        <span className="font-mono text-[11px] text-fg-muted" title={e.sha256}>
          {e.sha256.slice(0, 16)}…
        </span>
      ),
    },
    {
      key: 'date',
      header: 'Déposée le',
      sort: (a, b) => a.created_at.localeCompare(b.created_at),
      render: (e) => formatDate(e.created_at),
    },
    {
      key: 'act',
      header: '',
      render: (e) => (
        <div className="flex gap-1">
          <Button size="sm" variant="ghost" onClick={() => verify(e.id)}>
            Vérifier
          </Button>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => void downloadFile(`/evidence/${e.id}/download`, e.original_filename).catch(fail)}
          >
            Télécharger
          </Button>
        </div>
      ),
    },
  ];
  return (
    <>
      <PageHeader
        icon={<FileCheck2 className="size-7" />}
        title="Preuves et fichiers"
        description="Vos preuves toujours prêtes pour l’audit, empreintées dès leur dépôt."
        live
        actions={
          can('evidence.write') && (
            <FormButton
              title="Déposer une preuve"
              icon={<Upload className="size-4" />}
              fields={[
                { name: 'file', label: 'Fichier', type: 'file', required: true },
                { name: 'title', label: 'Intitulé' },
                { name: 'kind', label: 'Nature', type: 'select', options: KINDS, initial: 'document' },
              ]}
              submit={(b) => api.post('/evidence', b)}
              success="Preuve déposée."
              confirmLabel="Déposer"
              onDone={() => state.reload()}
            >
              Déposer
            </FormButton>
          )
        }
      />
      <Async state={state}>
        {(rows) => (
          <Card>
            <DataTable
              rows={rows}
              columns={columns}
              label="Preuves"
              insights={(all) => [
                {
                  label: 'Pièces au dossier',
                  value: all.length,
                  hint: 'chacune avec son empreinte SHA-256',
                  icon: <Fingerprint />,
                },
                {
                  label: 'Volume conservé',
                  value: `${Math.ceil(all.reduce((t, e) => t + e.size_bytes, 0) / 1024)} Ko`,
                  hint: 'fichiers stockés',
                  icon: <HardDrive />,
                },
                {
                  label: 'Dernière collecte',
                  value: new Date(Math.max(...all.map((e) => Date.parse(e.created_at)))).toLocaleDateString(
                    'fr-FR',
                  ),
                  hint: 'preuve la plus récente',
                  icon: <CalendarClock />,
                },
                {
                  label: 'Natures couvertes',
                  value: new Set(all.map((e) => e.kind)).size,
                  hint: 'types de preuves',
                  icon: <Layers />,
                },
              ]}
              facets={[
                { label: 'Nature', value: (e) => e.kind },
                {
                  label: 'Mois',
                  value: (e) => e.created_at.slice(0, 7),
                  text: (v) => `${v.slice(5)}/${v.slice(0, 4)}`,
                },
              ]}
              getId={(e) => e.id}
              searchText={(e) => `${e.title} ${e.original_filename} ${e.sha256}`}
              searchPlaceholder="Rechercher une preuve…"
              empty="Aucune preuve."
            />
          </Card>
        )}
      </Async>
    </>
  );
}
