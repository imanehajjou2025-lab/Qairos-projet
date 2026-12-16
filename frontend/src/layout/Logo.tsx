/** Logo QAIROS : horloge quantique en SVG en ligne (suit le thème clair / sombre) + mot-symbole. */
export function Logo({ compact = false, size = 40 }: { compact?: boolean; size?: number }) {
  return (
    <div className="flex items-center gap-3" aria-label="QAIROS">
      <svg width={size} height={size} viewBox="0 0 64 64" role="img" aria-hidden>
        <defs>
          <linearGradient id="qairos-g" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="var(--qairos-primary-strong)" />
            <stop offset="1" stopColor="var(--qairos-accent)" />
          </linearGradient>
        </defs>
        <circle cx="30" cy="30" r="21" fill="none" stroke="url(#qairos-g)" strokeWidth="5" />
        <path
          d="M30 17v14l9 6"
          fill="none"
          stroke="var(--qairos-fg)"
          strokeWidth="4"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <path d="M42 42l12 12" stroke="url(#qairos-g)" strokeWidth="6" strokeLinecap="round" />
      </svg>
      {!compact && (
        <div className="leading-tight">
          <div className="text-signature text-2xl font-extrabold tracking-[0.18em]">QAIROS</div>
          <div className="text-[9px] tracking-[0.12em] text-fg-subtle uppercase">Le bon moment pour agir</div>
        </div>
      )}
    </div>
  );
}
