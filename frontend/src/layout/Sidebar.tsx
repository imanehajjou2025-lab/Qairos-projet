import { tokenStore } from '../services/api';
import { useState } from 'react';
import { NavLink } from 'react-router-dom';
import { ArrowLeft, ChevronsLeft, ChevronsRight } from 'lucide-react';
import { useAuth } from '../features/auth/AuthContext';
import { Logo } from './Logo';
import { phaseOf, visibleSections, type NavItem } from './navigation';

export const SIDEBAR_EXPANDED = 272;
export const SIDEBAR_COLLAPSED = 76;

/** Info-bulle à position fixe : jamais coupée par le défilement de la sidebar. */
function useFloatingTip() {
  const [tip, setTip] = useState<{ label: string; top: number; left: number } | null>(null);
  const show = (label: string, el: HTMLElement) => {
    const r = el.getBoundingClientRect();
    setTip({ label, top: r.top + r.height / 2, left: r.right + 10 });
  };
  return { tip, show, hide: () => setTip(null) };
}

function NavEntry({
  item,
  collapsed,
  onTip,
  onHide,
}: {
  item: NavItem;
  collapsed: boolean;
  onTip: (l: string, el: HTMLElement) => void;
  onHide: () => void;
}) {
  const Icon = item.icon;
  const tipLabel = `${item.label}${item.status === 'soon' ? ' — bientôt' : ''}`;
  return (
    <NavLink
      to={item.path}
      aria-label={collapsed ? tipLabel : undefined}
      onMouseEnter={(e) => collapsed && onTip(tipLabel, e.currentTarget)}
      onMouseLeave={onHide}
      onFocus={(e) => collapsed && onTip(tipLabel, e.currentTarget)}
      onBlur={onHide}
      className={({ isActive }) =>
        `group relative mx-2 flex items-center gap-3 rounded-xl py-2 text-[13px] transition-all duration-200 ${collapsed ? 'justify-center px-0' : 'px-2.5'} ${isActive ? 'bg-[linear-gradient(90deg,rgb(var(--qairos-glow)/0.2),rgb(var(--qairos-glow-2)/0.08))] font-semibold text-fg shadow-[inset_0_0_0_1px_rgb(var(--qairos-glow)/0.35),0_0_18px_-8px_rgb(var(--qairos-glow))]' : 'text-fg-muted hover:translate-x-0.5 hover:bg-accent/10 hover:text-fg'}`
      }
    >
      {({ isActive }) => (
        <>
          {isActive && (
            <span
              className="fx-pop absolute top-1.5 bottom-1.5 left-0 w-[3px] rounded-full bg-accent shadow-[0_0_10px_var(--color-accent)]"
              aria-hidden
            />
          )}
          <Icon
            className={`size-[18px] shrink-0 transition-transform duration-200 group-hover:scale-125 ${isActive ? 'text-accent drop-shadow-[0_0_6px_var(--color-accent)]' : ''}`}
            aria-hidden
          />
          {!collapsed && (
            <>
              <span className="min-w-0 flex-1 truncate">{item.label}</span>
              {item.status === 'soon' && (
                <span
                  className="rounded border border-line-strong px-1 text-[9px] font-semibold tracking-wide text-fg-subtle uppercase"
                  title="Module non terminé"
                >
                  à venir
                </span>
              )}
            </>
          )}
        </>
      )}
    </NavLink>
  );
}

export function Sidebar({ collapsed, onToggle }: { collapsed: boolean; onToggle: () => void }) {
  const { user } = useAuth();
  const sections = visibleSections(user?.permissions ?? []);
  const { tip, show, hide } = useFloatingTip();
  return (
    <aside
      aria-label="Barre latérale"
      style={{ width: collapsed ? SIDEBAR_COLLAPSED : SIDEBAR_EXPANDED }}
      className="fixed inset-y-0 left-0 z-30 flex flex-col border-r border-line bg-sidebar transition-[width] duration-200"
    >
      <div
        className={`flex h-16 shrink-0 items-center justify-center border-b border-line bg-canvas ${collapsed ? 'px-1' : 'px-4'}`}
      >
        {collapsed ? (
          <Logo variant="icon" className="size-[52px]" />
        ) : (
          <Logo className="max-h-[60px] w-full max-w-[228px] object-contain" />
        )}
      </div>
      <nav
        aria-label="Navigation principale"
        className="min-h-0 flex-1 overflow-x-hidden overflow-y-auto py-3"
      >
        {tokenStore.hasHome() && (
          <button
            type="button"
            onClick={() => {
              tokenStore.goHome();
              window.location.assign('/studies');
            }}
            aria-label="Changer de dossier"
            title="Changer de dossier"
            className="mx-3 mb-3 flex w-[calc(100%-1.5rem)] shrink-0 items-center justify-center gap-2 rounded-xl bg-[linear-gradient(120deg,#173b70,#127a78)] py-2 text-xs font-semibold text-white transition hover:brightness-110"
          >
            <ArrowLeft className="size-4" aria-hidden />
            {!collapsed && 'Changer de dossier'}
          </button>
        )}
        {sections.map((section, i) => {
          const phase = phaseOf(section.step);
          const opens = phase && phase !== phaseOf(sections[i - 1]?.step);
          return (
            <div key={section.title} className="mb-2">
              {opens &&
                (collapsed ? (
                  <div
                    className="mx-4 mt-2 mb-2 h-1 rounded-full"
                    style={{ background: phase.color }}
                    title={phase.name}
                  />
                ) : (
                  <div
                    className="mx-3 mt-2 mb-2 flex items-center gap-2 rounded-xl px-3 py-1.5 text-[11px] font-black tracking-[0.18em] uppercase"
                    style={{ color: phase.color, background: `${phase.color}1f` }}
                  >
                    <span className="size-2 rounded-full" style={{ background: phase.color }} />
                    {phase.name}
                  </div>
                ))}
              <div
                className={phase && !collapsed ? 'ml-4 border-l-2 pt-0.5' : ''}
                style={phase ? { borderColor: `${phase.color}66` } : undefined}
              >
                {collapsed ? (
                  !opens && <div className="mx-4 mb-1.5 h-px bg-line" aria-hidden />
                ) : (
                  <div className="mb-1 px-4 text-[10px] font-semibold tracking-[0.16em] text-fg-subtle uppercase">
                    {section.title}
                  </div>
                )}
                <div className="space-y-0.5">
                  {section.items.map((item) => (
                    <NavEntry key={item.key} item={item} collapsed={collapsed} onTip={show} onHide={hide} />
                  ))}
                </div>
              </div>
            </div>
          );
        })}
      </nav>
      <button
        type="button"
        onClick={onToggle}
        aria-label={collapsed ? 'Déplier le menu' : 'Replier le menu'}
        className="flex h-11 shrink-0 items-center justify-center gap-2 border-t border-line text-xs text-fg-muted hover:bg-surface-2 hover:text-fg"
      >
        {collapsed ? <ChevronsRight className="size-4" /> : <ChevronsLeft className="size-4" />}
        {!collapsed && 'Replier'}
      </button>
      {tip && (
        <div
          role="tooltip"
          style={{ top: tip.top, left: tip.left }}
          className="fx-overlay pointer-events-none fixed z-50 -translate-y-1/2 rounded-lg border border-accent/60 bg-surface px-2.5 py-1.5 font-semibold text-xs whitespace-nowrap text-fg shadow-[var(--shadow-pop)]"
        >
          {tip.label}
        </div>
      )}
    </aside>
  );
}
