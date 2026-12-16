import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react';
import { CheckCircle2, X, XCircle } from 'lucide-react';

type Kind = 'success' | 'error';
interface ToastItem {
  id: number;
  kind: Kind;
  title: string;
  detail?: string;
}

const ToastContext = createContext<{ show: (kind: Kind, title: string, detail?: string) => void } | null>(
  null,
);

/** Retour clair après chaque action (IC-10.D). */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const dismiss = useCallback((id: number) => setItems((all) => all.filter((t) => t.id !== id)), []);
  const show = useCallback(
    (kind: Kind, title: string, detail?: string) => {
      const id = Date.now() + Math.random();
      setItems((all) => [...all.slice(-3), { id, kind, title, detail }]);
      window.setTimeout(() => dismiss(id), kind === 'error' ? 8000 : 4500);
    },
    [dismiss],
  );
  const value = useMemo(() => ({ show }), [show]);
  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        className="pointer-events-none fixed right-5 bottom-5 z-[60] flex w-80 flex-col gap-2"
        aria-live="polite"
      >
        {items.map((t) => (
          <div
            key={t.id}
            role={t.kind === 'error' ? 'alert' : 'status'}
            className={`pointer-events-auto flex gap-3 rounded-xl border bg-surface p-3 shadow-[var(--shadow-pop)] ${t.kind === 'error' ? 'border-danger/50' : 'border-success/45'}`}
          >
            {t.kind === 'error' ? (
              <XCircle className="size-5 shrink-0 text-danger" />
            ) : (
              <CheckCircle2 className="size-5 shrink-0 text-success" />
            )}
            <div className="min-w-0 flex-1">
              <p className="text-sm font-semibold text-fg">{t.title}</p>
              {t.detail && <p className="mt-0.5 text-xs break-words text-fg-muted">{t.detail}</p>}
            </div>
            <button
              type="button"
              onClick={() => dismiss(t.id)}
              aria-label="Fermer"
              className="self-start text-fg-subtle hover:text-fg"
            >
              <X className="size-4" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error('useToast doit être utilisé dans ToastProvider');
  return ctx;
}
