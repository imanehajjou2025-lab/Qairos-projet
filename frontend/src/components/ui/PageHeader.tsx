import type { ReactNode } from 'react';

/** En-tête commun des pages : bloc icône lumineux, titre, description, capsules et action (style ARGYX). */
export function PageHeader({
  icon,
  title,
  description,
  badges,
  actions,
  live = false,
  compact = false,
}: {
  icon: ReactNode;
  title: string;
  description?: ReactNode;
  badges?: ReactNode;
  actions?: ReactNode;
  live?: boolean;
  compact?: boolean;
}) {
  return (
    <header
      className={`${compact ? 'mb-3 py-3' : 'mb-6 py-4'} relative shrink-0 overflow-hidden rounded-3xl border border-[#2cbdb2]/55 bg-[linear-gradient(115deg,#173b70_0%,#14254f_38%,#0f2f57_66%,#127a78_118%)] px-5 text-white shadow-[0_0_0_1px_rgb(44_189_178/0.12),0_0_30px_-8px_rgb(21_154_145/0.6),0_18px_40px_-22px_rgb(23_59_112/0.8)]`}
    >
      <div
        className="pointer-events-none absolute inset-x-8 top-0 h-px bg-[linear-gradient(90deg,transparent,#8ff0e6,transparent)]"
        aria-hidden
      />
      <div
        className="fx-float pointer-events-none absolute -top-20 -left-10 size-56 rounded-full bg-[#2f67b3]/45 blur-3xl"
        aria-hidden
      />
      <div
        className="pointer-events-none absolute -right-10 -bottom-24 size-60 rounded-full bg-[#2cbdb2]/35 blur-3xl"
        aria-hidden
      />
      <div className="relative grid items-center gap-x-6 gap-y-3 xl:grid-cols-[minmax(0,1fr)_auto_auto]">
        <div className="flex min-w-0 items-center gap-4">
          <div className="hidden size-14 shrink-0 items-center justify-center rounded-2xl border-2 sm:flex border-[#2cbdb2]/70 bg-[#2cbdb2]/15 text-[#a8f3ea] shadow-[inset_0_0_18px_rgb(44_189_178/0.45),0_0_18px_rgb(44_189_178/0.4)]">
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
              En direct
            </span>
          )}
          {badges}
        </div>
        {actions && <div className="header-actions flex flex-wrap items-center gap-2.5">{actions}</div>}
      </div>
    </header>
  );
}
