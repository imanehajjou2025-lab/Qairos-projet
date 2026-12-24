import { useEffect, useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { Sidebar, SIDEBAR_COLLAPSED, SIDEBAR_EXPANDED } from './Sidebar';
import { Topbar } from './Topbar';
import { findNav } from './navigation';

const STORAGE_KEY = 'qairos.sidebarCollapsed';

/** Squelette : sidebar fixe, topbar fixe, seule la zone principale défile. Aucun défilement horizontal global. */
export function AppLayout() {
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem(STORAGE_KEY) === 'true');
  const { pathname } = useLocation();

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, String(collapsed));
  }, [collapsed]);

  // Réduction automatique sur petit écran
  useEffect(() => {
    const mq = window.matchMedia('(max-width: 900px)');
    const apply = () => mq.matches && setCollapsed(true);
    apply();
    mq.addEventListener('change', apply);
    return () => mq.removeEventListener('change', apply);
  }, []);

  useEffect(() => {
    const found = findNav(pathname);
    document.title = found ? `${found.item.label} · QAIROS` : 'QAIROS';
  }, [pathname]);

  const width = collapsed ? SIDEBAR_COLLAPSED : SIDEBAR_EXPANDED;
  return (
    <div className="fx-canvas h-full overflow-hidden">
      <Sidebar collapsed={collapsed} onToggle={() => setCollapsed((c) => !c)} />
      <Topbar left={width} />
      <main
        id="main"
        style={{ marginLeft: width }}
        className="h-full overflow-x-hidden overflow-y-auto pt-14 transition-[margin] duration-200 [scrollbar-gutter:stable]"
      >
        <div key={pathname} className="fx-page mx-auto w-full max-w-[1500px] px-6 pt-6 pb-16">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
