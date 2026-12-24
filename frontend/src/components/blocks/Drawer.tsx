import { createPortal } from 'react-dom';
import { useEffect, type ReactNode } from 'react';
import { X } from 'lucide-react';

/** Panneau latéral de détail : fiche d'un objet métier sans quitter la liste. */
export function Drawer({
  open,
  title,
  subtitle,
  onClose,
  children,
  width = 'max-w-3xl',
}: {
  open: boolean;
  title: ReactNode;
  subtitle?: ReactNode;
  onClose: () => void;
  children: ReactNode;
  width?: string;
}) {
  useEffect(() => {
    if (!open) return;
    const h = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }, [open, onClose]);
  if (!open) return null;
  return createPortal(
    <div
      className="fx-overlay fixed inset-0 z-50 flex justify-end bg-brand-slate/45 backdrop-blur-[1px]"
      onMouseDown={onClose}
    >
      <aside
        role="dialog"
        aria-modal="true"
        aria-label={typeof title === 'string' ? title : 'Détail'}
        onMouseDown={(e) => e.stopPropagation()}
        className={`fx-drawer flex h-full w-full ${width} flex-col border-l border-line-strong bg-surface shadow-[var(--shadow-pop)]`}
      >
        <header className="relative flex items-start justify-between gap-4 overflow-hidden border-b border-primary/30 bg-[linear-gradient(115deg,#173b70_0%,#1f4d91_55%,#159a91_100%)] px-5 py-4">
          <div className="min-w-0">
            <h2 className="truncate text-xl font-bold tracking-tight text-white">{title}</h2>
            {subtitle && <div className="mt-1 text-sm font-medium text-white/90">{subtitle}</div>}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Fermer le détail"
            className="rounded-full border border-white/30 bg-white/10 p-1.5 text-white transition hover:rotate-90 hover:bg-white/25"
          >
            <X className="size-4" />
          </button>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">{children}</div>
      </aside>
    </div>,
    document.body,
  );
}
