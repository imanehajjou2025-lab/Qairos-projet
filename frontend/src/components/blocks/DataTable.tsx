import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, Search } from 'lucide-react';
import { useMemo, useState, type ReactNode } from 'react';
import { Table, Td, Th, Tr } from '../ui/Table';
import { Input } from '../ui/Form';

export interface Column<T> {
  key: string;
  header: string;
  render: (row: T) => ReactNode;
  sort?: (a: T, b: T) => number;
  className?: string;
}

/** Tableau technique : recherche plein texte, tri par colonne, pagination, sélection de ligne. */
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
}) {
  const [query, setQuery] = useState('');
  const [sort, setSort] = useState<{ key: string; dir: 1 | -1 } | null>(null);
  const [page, setPage] = useState(0);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    let out = q && searchText ? rows.filter((r) => searchText(r).toLowerCase().includes(q)) : rows;
    const col = sort ? columns.find((c) => c.key === sort.key) : undefined;
    if (sort && col?.sort)
      out = [...out].sort((a, b) => (col.sort as (a: T, b: T) => number)(a, b) * sort.dir);
    return out;
  }, [rows, query, sort, searchText, columns]);

  const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const safePage = Math.min(page, pages - 1);
  const shown = filtered.slice(safePage * pageSize, safePage * pageSize + pageSize);

  return (
    <div>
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
        {toolbar && (
          <div className="flex flex-wrap items-center gap-3 [&_select]:w-full [&>*]:min-w-0">{toolbar}</div>
        )}
        <span
          key={filtered.length}
          className="fx-pop ml-auto rounded-full border border-accent/35 bg-accent/10 px-3 py-1 text-xs font-semibold text-accent"
        >
          {filtered.length} résultat{filtered.length > 1 ? 's' : ''}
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
    </div>
  );
}
