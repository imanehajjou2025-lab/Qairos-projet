import { ArrowDown, ArrowUp, ChevronDown, ChevronLeft, ChevronRight, Search, X } from 'lucide-react';
import { useMemo, useState, type ReactNode } from 'react';
import { Table, Td, Th, Tr } from '../ui/Table';
import { Input } from '../ui/Form';
import { Insights, type Insight } from './Insights';

export interface Column<T> {
  key: string;
  header: string;
  render: (row: T) => ReactNode;
  sort?: (a: T, b: T) => number;
  className?: string;
}

/** Filtre par valeur d'une colonne : les choix proposés viennent des lignes elles-mêmes. */
export interface Facet<T> {
  label: string;
  value: (row: T) => string | null | undefined;
  text?: (value: string) => string;
}

// Recherche sans accents ni casse.
const plain = (s: string) =>
  s
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
    .toLowerCase();

/** Tableau technique : recherche plein texte, filtres, tri par colonne, pagination, sélection de ligne. */
export function DataTable<T>({
  rows,
  columns,
  label,
  getId,
  searchText,
  pageSize = 10,
  onRowClick,
  selectedId,
  toolbar,
  empty = 'Aucun résultat.',
  searchPlaceholder = 'Rechercher…',
  facets = [],
  insights,
}: {
  rows: T[];
  columns: Column<T>[];
  label: string;
  getId: (row: T) => string;
  searchText?: (row: T) => string;
  pageSize?: number;
  onRowClick?: (row: T) => void;
  selectedId?: string | null;
  toolbar?: ReactNode;
  empty?: ReactNode;
  searchPlaceholder?: string;
  facets?: Facet<T>[];
  /** Indicateurs du module, calculés sur toutes les lignes. */
  insights?: (rows: T[]) => Insight[];
}) {
  const [query, setQuery] = useState('');
  const [sort, setSort] = useState<{ key: string; dir: 1 | -1 } | null>(null);
  const [page, setPage] = useState(0);
  const [chosen, setChosen] = useState<Record<string, string>>({});

  // Tous les mots saisis doivent apparaître, dans n'importe quel ordre.
  const searched = useMemo(() => {
    const words = plain(query).split(/\s+/).filter(Boolean);
    if (!words.length || !searchText) return rows;
    return rows.filter((r) => {
      const hay = plain(searchText(r));
      return words.every((w) => hay.includes(w));
    });
  }, [rows, query, searchText]);
  const keeps = (r: T, except?: string) =>
    facets.every((f) => f.label === except || !chosen[f.label] || f.value(r) === chosen[f.label]);
  // Choix d'un filtre : valeurs présentes et nombre de lignes, compte tenu des autres filtres.
  const menus = facets.map((f) => {
    const counts = new Map<string, number>();
    for (const r of searched) {
      const v = f.value(r);
      if (v && keeps(r, f.label)) counts.set(v, (counts.get(v) ?? 0) + 1);
    }
    const current = chosen[f.label] ?? '';
    if (current && !counts.has(current)) counts.set(current, 0);
    const text = f.text ?? ((v: string) => v);
    const options = [...counts].sort(([a], [b]) => text(a).localeCompare(text(b), 'fr', { numeric: true }));
    return {
      f,
      current,
      text,
      options,
      useful: !!current || new Set(rows.map(f.value).filter(Boolean)).size > 1,
    };
  });
  const filtering = !!query || Object.values(chosen).some(Boolean);

  let filtered = searched.filter((r) => keeps(r));
  const col = sort ? columns.find((c) => c.key === sort.key) : undefined;
  if (sort && col?.sort)
    filtered = [...filtered].sort((a, b) => (col.sort as (a: T, b: T) => number)(a, b) * sort.dir);

  const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const safePage = Math.min(page, pages - 1);
  const shown = filtered.slice(safePage * pageSize, safePage * pageSize + pageSize);

  const body = (
    <>
      <div className="flex flex-wrap items-center gap-3 border-b border-line/70 px-4 py-3">
        {searchText && (
          <div className="group relative w-full max-w-xs">
            <Search
              className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-fg-subtle transition group-focus-within:scale-110 group-focus-within:text-accent"
              aria-hidden
            />
            <Input
              aria-label={`Rechercher dans ${label}`}
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setPage(0);
              }}
              placeholder={searchPlaceholder}
              className="rounded-full! pl-10"
            />
          </div>
        )}
        {menus
          .filter((m) => m.useful)
          .map(({ f, current, text, options }) => (
            <span key={f.label} className="relative inline-flex">
              <select
                aria-label={`Filtrer par ${f.label}`}
                value={current}
                onChange={(e) => {
                  setChosen((c) => ({ ...c, [f.label]: e.target.value }));
                  setPage(0);
                }}
                className={`cursor-pointer appearance-none rounded-full border py-2 pr-8 pl-3.5 text-sm font-medium transition outline-none hover:border-accent focus-visible:border-accent ${
                  current ? 'border-accent bg-accent/10 text-fg' : 'border-line bg-surface text-fg-muted'
                }`}
              >
                <option value="">{f.label}</option>
                {options.map(([v, n]) => (
                  <option key={v} value={v}>
                    {text(v)} ({n})
                  </option>
                ))}
              </select>
              <ChevronDown
                className="pointer-events-none absolute top-1/2 right-3 size-3.5 -translate-y-1/2 text-fg-subtle"
                aria-hidden
              />
            </span>
          ))}
        {filtering && (
          <button
            type="button"
            onClick={() => {
              setQuery('');
              setChosen({});
              setPage(0);
            }}
            className="inline-flex items-center gap-1 text-sm font-semibold text-accent hover:underline"
          >
            <X className="size-3.5" aria-hidden /> Effacer
          </button>
        )}
        {toolbar && (
          <div className="flex flex-wrap items-center gap-3 [&_select]:w-full [&>*]:min-w-0">{toolbar}</div>
        )}
        <span className="ml-auto text-xs font-medium text-fg-muted" role="status">
          {filtering ? `${filtered.length} sur ${rows.length}` : `${rows.length} au total`}
        </span>
      </div>
      <Table label={label}>
        <thead>
          <tr>
            {columns.map((c) => (
              <Th
                key={c.key}
                className={c.className}
                aria-sort={sort?.key === c.key ? (sort.dir === 1 ? 'ascending' : 'descending') : undefined}
              >
                {c.sort ? (
                  <button
                    type="button"
                    className="inline-flex items-center gap-1 hover:text-fg"
                    onClick={() =>
                      setSort((s) =>
                        s?.key === c.key
                          ? s.dir === 1
                            ? { key: c.key, dir: -1 }
                            : null
                          : { key: c.key, dir: 1 },
                      )
                    }
                  >
                    {c.header}
                    {sort?.key === c.key &&
                      (sort.dir === 1 ? <ArrowUp className="size-3" /> : <ArrowDown className="size-3" />)}
                  </button>
                ) : (
                  c.header
                )}
              </Th>
            ))}
          </tr>
        </thead>
        <tbody>
          {shown.length === 0 ? (
            <tr>
              <td colSpan={columns.length} className="px-4 py-10 text-center text-sm text-fg-muted">
                {empty}
              </td>
            </tr>
          ) : (
            shown.map((r) => (
              <Tr
                key={getId(r)}
                onClick={onRowClick ? () => onRowClick(r) : undefined}
                selected={selectedId === getId(r)}
              >
                {columns.map((c) => (
                  <Td key={c.key} className={c.className}>
                    {c.render(r)}
                  </Td>
                ))}
              </Tr>
            ))
          )}
        </tbody>
      </Table>
      {pages > 1 && (
        <div className="flex items-center justify-between border-t border-line px-4 py-2.5 text-xs text-fg-muted">
          <span>
            Page {safePage + 1} sur {pages}
          </span>
          <div className="flex gap-1">
            <button
              type="button"
              aria-label="Page précédente"
              disabled={safePage === 0}
              onClick={() => setPage(safePage - 1)}
              className="fx-btn rounded-full border border-line bg-surface p-1.5 hover:border-accent hover:text-accent disabled:opacity-40"
            >
              <ChevronLeft className="size-4" />
            </button>
            <button
              type="button"
              aria-label="Page suivante"
              disabled={safePage >= pages - 1}
              onClick={() => setPage(safePage + 1)}
              className="fx-btn rounded-full border border-line bg-surface p-1.5 hover:border-accent hover:text-accent disabled:opacity-40"
            >
              <ChevronRight className="size-4" />
            </button>
          </div>
        </div>
      )}
    </>
  );
  if (!insights || rows.length === 0) return <div>{body}</div>;
  // Les indicateurs se posent sur le fond de page ; le tableau garde son cadre.
  return (
    <div className="module-frame space-y-4">
      <Insights items={insights(rows)} />
      <div className="overflow-hidden rounded-[var(--radius-card)] border border-line bg-surface shadow-[var(--shadow-card)]">
        {body}
      </div>
    </div>
  );
}
