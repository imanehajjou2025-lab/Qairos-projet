import { useEffect, useState } from 'react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../features/auth/AuthContext';
import { tokenStore } from '../services/api';
import { Sidebar, SIDEBAR_COLLAPSED, SIDEBAR_EXPANDED } from './Sidebar';
import { Topbar } from './Topbar';
import { findNav } from './navigation';

const STORAGE_KEY = 'qairos.sidebarCollapsed';
/** Écrans « cockpit » : ils tiennent dans la fenêtre, seul leur contenu défile. */
const FIXED = ['/map', '/assistant', '/compliance', '/parcours', '/ledger'];

/** Squelette : sidebar fixe, topbar fixe, seule la zone principale défile. Aucun défilement horizontal global. */
export function AppLayout() {
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem(STORAGE_KEY) === 'true');
  const { pathname } = useLocation();
  const { user } = useAuth();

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

  // Un compte qui tient des dossiers choisit d'abord son dossier.
  if (user?.is_consultant && !tokenStore.hasHome()) return <Navigate to="/studies" replace />;

  const width = collapsed ? SIDEBAR_COLLAPSED : SIDEBAR_EXPANDED;
  return (
    <div className="fx-canvas h-full overflow-hidden">
      <Sidebar collapsed={collapsed} onToggle={() => setCollapsed((c) => !c)} />
      <Topbar left={width} />
      <main
        id="main"
        style={{ marginLeft: width }}
        className="h-full overflow-x-hidden overflow-y-auto pt-16 transition-[margin] duration-200 [scrollbar-gutter:stable]"
      >
        <div
          key={pathname}
          className={`fx-page mx-auto w-full max-w-[1500px] px-6 ${
            FIXED.includes(pathname) ? 'pt-4 pb-4 lg:flex lg:h-full lg:flex-col' : 'pt-6 pb-16'
          }`}
        >
          <Outlet />
        </div>
      </main>
    </div>
  );
}
