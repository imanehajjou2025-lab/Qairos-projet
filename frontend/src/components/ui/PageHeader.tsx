import type { ReactNode } from 'react';

/** En-tête commun des pages : bloc icône lumineux, titre, description, capsules et action (style ARGYX). */
export function PageHeader({
  icon,
  title,
  description,
  badges,
  actions,
  live = false,
}: {
  icon: ReactNode;
  title: string;
  description?: ReactNode;
  badges?: ReactNode;
  actions?: ReactNode;
  live?: boolean;
}) {
  return (
    <header className="relative mb-6 overflow-hidden rounded-3xl bg-[linear-gradient(115deg,#173b70_0%,#1f4d91_55%,#159a91_120%)] px-5 py-4 text-white shadow-[0_18px_40px_-22px_rgb(23_59_112/0.7)]">
      <div
        className="pointer-events-none absolute -top-20 -right-10 size-56 rounded-full bg-white/10 blur-3xl"
        aria-hidden
      />
      <div
        className="pointer-events-none absolute -bottom-24 left-1/3 size-56 rounded-full bg-accent/30 blur-3xl"
        aria-hidden
      />
      <div className="relative grid items-center gap-x-6 gap-y-3 xl:grid-cols-[minmax(0,1fr)_auto_auto]">
        <div className="flex min-w-0 items-center gap-4">
          <div className="flex size-14 shrink-0 items-center justify-center rounded-2xl border border-white/25 bg-white/12 text-white">
            {icon}
          </div>
          <div className="min-w-0">
            <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
            {description && <p className="mt-0.5 max-w-2xl text-sm text-white/80">{description}</p>}
          </div>
        </div>
        <div className="flex flex-wrap items-center justify-start gap-2 xl:justify-center">
          {live && (
            <span className="inline-flex items-center gap-2 rounded-full border border-white/30 bg-white/12 px-3 py-1 text-xs font-medium text-white">
              <span className="relative flex size-2">
                <span className="absolute inline-flex size-full animate-ping rounded-full bg-[#7be0b0] opacity-70" />
                <span className="relative inline-flex size-2 rounded-full bg-[#7be0b0]" />
              </span>
              Données du Core
            </span>
          )}
          {badges}
        </div>
        {actions && (
          <div className="flex flex-wrap items-center gap-2 [&_button:not(:disabled)]:shadow-none [&_button]:border-white/30 [&_button.bg-primary]:bg-white [&_button.bg-primary]:text-primary [&_button.bg-primary:hover]:bg-brand-beige [&_button.bg-surface-2]:bg-white/15 [&_button.bg-surface-2]:text-white [&_button.bg-surface-2:hover]:bg-white/25">
            {actions}
          </div>
        )}
      </div>
    </header>
  );
}
