import { BookOpen, Upload, Quote, Sparkles } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { DataTable, type Column } from '../../components/blocks/DataTable';
import { FormButton, options } from '../../components/blocks/FormDialog';
import { Async } from '../../components/ui/Async';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Card } from '../../components/ui/Card';
import { Input } from '../../components/ui/Form';
import { PageHeader } from '../../components/ui/PageHeader';
import { useToast } from '../../components/ui/Toast';
import { useApi } from '../../hooks/useApi';
import { api } from '../../services/api';
import { useAuth } from '../auth/AuthContext';

interface Doc {
  id: string;
  org_id: string | null;
  title: string;
  kind: string;
  classification: string;
  chunk_count: number;
  embedded_count: number;
  version: string | null;
}
interface Hit {
  document_title?: string;
  title?: string;
  page?: number | null;
  section?: string | null;
  text?: string;
  excerpt?: string;
  score?: number;
}

const CLASSES = options([
  ['public', 'Public'],
  ['internal', 'Interne'],
  ['confidential', 'Confidentiel'],
]);

function Search() {
  const toast = useToast();
  const [query, setQuery] = useState('');
  const [hits, setHits] = useState<Hit[] | null>(null);
  const [busy, setBusy] = useState(false);
  async function run(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const out = await api.post<Hit[] | { hits?: Hit[]; results?: Hit[] }>('/knowledge/search', { query });
      setHits(Array.isArray(out) ? out : (out.hits ?? out.results ?? []));
    } catch (err) {
      toast.show('error', err instanceof Error ? err.message : String(err));
    }
    setBusy(false);
  }
  return (
    <Card className="mb-6 p-4">
      <form onSubmit={(e) => void run(e)} className="flex gap-2">
        <Input
          aria-label="Rechercher dans les documents"
          placeholder="Rechercher dans le texte des documents…"
          value={query}
          minLength={2}
          required
          onChange={(e) => setQuery(e.target.value)}
        />
        <Button type="submit" variant="primary" loading={busy}>
          Rechercher
        </Button>
      </form>
      {hits && (
        <ul className="mt-3 divide-y divide-line text-sm">
          {hits.map((h, i) => (
            <li key={i} className="py-2">
              <p className="font-semibold text-fg">
                {h.document_title ?? h.title}
                {h.page ? ` · page ${h.page}` : ''}
                {h.section ? ` · ${h.section}` : ''}
              </p>
              <p className="line-clamp-3 text-fg-muted">{h.excerpt ?? h.text}</p>
            </li>
          ))}
          {hits.length === 0 && <li className="py-2 text-fg-muted">Aucun passage assez pertinent.</li>}
        </ul>
      )}
    </Card>
  );
}

export function KnowledgePage() {
  const state = useApi<Doc[]>('/knowledge/documents');
  const { can } = useAuth();
  const toast = useToast();
  const columns: Column<Doc>[] = [
    {
      key: 'title',
      header: 'Document',
      sort: (a, b) => a.title.localeCompare(b.title),
      render: (d) => (
        <div>
          <p className="font-semibold text-fg">{d.title}</p>
          <p className="text-[11px] text-fg-subtle">{d.org_id ? 'Organisation' : 'Corpus commun'}</p>
        </div>
      ),
    },
    {
      key: 'class',
      header: 'Classification',
      render: (d) => (
        <Badge tone={d.classification === 'confidential' ? 'warning' : 'neutral'}>
          {CLASSES.find((c) => c.value === d.classification)?.label ?? d.classification}
        </Badge>
      ),
    },
    {
      key: 'chunks',
      header: 'Passages indexés',
      sort: (a, b) => a.chunk_count - b.chunk_count,
      render: (d) => `${d.embedded_count} / ${d.chunk_count}`,
    },
    {
      key: 'act',
      header: '',
      render: (d) =>
        d.org_id &&
        can('knowledge.write') && (
          <Button
            size="sm"
            variant="ghost"
            onClick={() =>
              void api.post(`/knowledge/documents/${d.id}/archive`).then(
                () => state.reload(),
                (e: Error) => toast.show('error', e.message),
              )
            }
          >
            Archiver
          </Button>
        ),
    },
  ];
  return (
    <>
      <PageHeader
        icon={<BookOpen className="size-7" />}
        title="Base de connaissances"
        description="La mémoire de votre conformité : des textes de référence que l’assistant cite pour vous."
        live
        actions={
          can('knowledge.write') && (
            <FormButton
              title="Ajouter un document"
              icon={<Upload className="size-4" />}
              fields={[
                { name: 'file', label: 'Fichier (PDF, texte, Markdown)', type: 'file', required: true },
                { name: 'title', label: 'Titre' },
                {
                  name: 'classification',
                  label: 'Classification',
                  type: 'select',
                  options: CLASSES,
                  initial: 'internal',
                },
                { name: 'rights_confirmed', label: 'J’ai le droit d’utiliser ce document', type: 'checkbox' },
              ]}
              submit={(b) => api.post('/knowledge/documents', b)}
              success="Document ajouté."
              confirmLabel="Ajouter"
              onDone={() => state.reload()}
            >
              Ajouter un document
            </FormButton>
          )
        }
      />
      <Search />
      <Async state={state}>
        {(rows) => (
          <Card>
            <DataTable
              rows={rows}
              columns={columns}
              label="Documents"
              insights={(all) => [
                { label: 'Corpus', value: all.length, hint: 'documents consultables', icon: <BookOpen /> },
                {
                  label: 'Passages indexés',
                  value: all.reduce((t, d) => t + d.chunk_count, 0),
                  hint: 'extraits citables par l’assistant',
                  icon: <Quote />,
                },
                {
                  label: 'Indexation',
                  value: `${Math.round((all.reduce((t, d) => t + d.embedded_count, 0) / (all.reduce((t, d) => t + d.chunk_count, 0) || 1)) * 100)} %`,
                  hint: 'recherche sémantique prête',
                  icon: <Sparkles />,
                  ratio:
                    all.reduce((t, d) => t + d.embedded_count, 0) /
                    (all.reduce((t, d) => t + d.chunk_count, 0) || 1),
                  tone: 'good',
                },
              ]}
              facets={[
                { label: 'Nature', value: (d) => d.kind },
                { label: 'Classification', value: (d) => d.classification },
              ]}
              getId={(d) => d.id}
              searchText={(d) => d.title}
              searchPlaceholder="Filtrer les documents…"
              empty="Aucun document."
            />
          </Card>
        )}
      </Async>
    </>
  );
}
