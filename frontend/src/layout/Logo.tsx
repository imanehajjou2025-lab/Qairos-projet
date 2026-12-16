/** Logo QAIROS : symbole (horloge quantique) + mot-symbole. */
export function Logo({ compact = false, size = 40 }: { compact?: boolean; size?: number }) {
  return (
    <div className="flex items-center gap-3" aria-label="QAIROS">
      <img src="/qairos-symbol.svg" alt="" width={size} height={size} draggable={false} />
      {!compact && (
        <div className="leading-tight">
          <div className="text-signature text-2xl font-extrabold tracking-[0.18em]">QAIROS</div>
          <div className="text-[9px] tracking-[0.12em] text-fg-subtle uppercase">Le bon moment pour agir</div>
        </div>
      )}
    </div>
  );
}
