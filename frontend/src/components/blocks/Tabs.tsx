import { useState, type ReactNode } from 'react';

export interface TabDef {
  id: string;
  label: string;
  count?: number;
  content: ReactNode;
}

export function Tabs({ tabs, initial }: { tabs: TabDef[]; initial?: string }) {
  const [active, setActive] = useState(initial ?? tabs[0]?.id);
  const current = tabs.find((t) => t.id === active) ?? tabs[0];
  return (
    <div>
      <div
        role="tablist"
        className="flex w-fit max-w-full flex-wrap gap-1 rounded-2xl border border-line bg-surface/80 p-1.5 shadow-[var(--shadow-card)]"
      >
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={t.id === current?.id}
            onClick={() => setActive(t.id)}
            className={`fx-btn flex items-center rounded-xl px-4 py-2 text-sm font-semibold ${t.id === current?.id ? 'fx-btn-primary text-white' : 'text-fg-muted hover:bg-accent/10 hover:text-fg'}`}
          >
            {t.label}
            {t.count !== undefined && (
              <span
                className={`ml-2 rounded-full px-1.5 py-0.5 text-[10px] ${t.id === current?.id ? 'bg-white/25 text-white' : 'bg-surface-3 text-fg-muted'}`}
              >
                {t.count}
              </span>
            )}
          </button>
        ))}
      </div>
      <div role="tabpanel" key={current?.id} className="fx-page pt-4">
        {current?.content}
      </div>
    </div>
  );
}
