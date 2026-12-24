import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Search } from 'lucide-react';
import { useAuth } from '../features/auth/AuthContext';
import { visibleSections } from './navigation';

/** Recherche rapide (Ctrl+K) sur les modules et pages. La recherche d'actifs se fait dans la page Actifs. */
export function GlobalSearch({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const { user } = useAuth();
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);

  const results = useMemo(() => {
    const q = query.trim().toLowerCase();
    const items = visibleSections(user?.permissions ?? []).flatMap((s) =>
      s.items.map((i) => ({ ...i, section: s.title })),
    );
    if (!q) return items.slice(0, 8);
    return items
      .filter((i) => `${i.label} ${i.section} ${i.summary ?? ''}`.toLowerCase().includes(q))
      .slice(0, 10);
  }, [query, user]);

  const go = (path: string) => {
    onClose();
    navigate(path);
  };
  return (
    <div
      className="fx-overlay fixed inset-0 z-50 flex items-start justify-center bg-brand-slate/50 p-4 pt-[14vh] backdrop-blur-[3px]"
      onMouseDown={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Recherche"
        onMouseDown={(e) => e.stopPropagation()}
        className="fx-modal w-full max-w-xl overflow-hidden rounded-2xl border border-accent/55 bg-surface shadow-[0_0_46px_-10px_var(--color-accent)]"
      >
        <div className="flex items-center gap-3 border-b border-line px-4">
          <Search className="size-4 text-fg-subtle" />
          <input
            autoFocus
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setActive(0);
            }}
            onKeyDown={(e) => {
              if (e.key === 'Escape') onClose();
              if (e.key === 'ArrowDown') setActive((a) => Math.min(a + 1, results.length - 1));
              if (e.key === 'ArrowUp') setActive((a) => Math.max(a - 1, 0));
              const hit = results[active];
              if (e.key === 'Enter' && hit) go(hit.path);
            }}
            placeholder="Rechercher un module ou une page…"
            aria-label="Rechercher un module ou une page"
            className="h-12 flex-1 bg-transparent text-sm text-fg placeholder:text-fg-subtle focus:outline-none"
          />
        </div>
        <ul role="listbox" className="max-h-80 overflow-y-auto py-1.5">
          {results.length === 0 && (
            <li className="px-4 py-6 text-center text-sm text-fg-muted">Aucun résultat.</li>
          )}
          {results.map((r, i) => {
            const Icon = r.icon;
            return (
              <li key={r.key} role="option" aria-selected={i === active}>
                <button
                  type="button"
                  onMouseEnter={() => setActive(i)}
                  onClick={() => go(r.path)}
                  className={`flex w-full items-center gap-3 px-4 py-2.5 text-left text-sm ${i === active ? 'bg-primary/14 text-fg' : 'text-fg-muted'}`}
                >
                  <Icon className="size-4 shrink-0" />
                  <span className="flex-1 truncate">{r.label}</span>
                  <span className="text-[11px] text-fg-subtle">{r.section}</span>
                </button>
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );
}
