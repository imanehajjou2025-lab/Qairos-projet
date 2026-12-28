import type { ReactElement } from 'react';
import { createBrowserRouter, Navigate, RouterProvider } from 'react-router-dom';
import { AuthProvider } from './features/auth/AuthContext';
import { RequireAuth, RequirePermission } from './features/auth/guards';
import { LoginPage } from './features/auth/LoginPage';
import { AssistantPage } from './features/pages/AssistantPage';
import { AssetsPage, ServicesPage } from './features/pages/InventoryPages';
import { AuditsPage, CompliancePage, RisksPage } from './features/pages/GrcPages';
import { CertificatesPage, LedgerPage } from './features/pages/LedgerPages';
import { EvidencePage } from './features/pages/EvidencePage';
import { KnowledgePage } from './features/pages/KnowledgePage';
import { DashboardPage } from './features/pages/DashboardPage';
import { MapPage } from './features/pages/MapPage';
import {
  AgentsPage,
  AuditLogPage,
  ImportsPage,
  NotificationsPage,
  RolesPage,
  UsersPage,
} from './features/pages/PlatformPages';
import { ModulePage } from './features/pages/ModulePage';
import { CryptoPage, QuantumPage } from './features/pages/QuantumPages';
import { ThreatPage } from './features/pages/ThreatPage';
import { ControlPage } from './features/pages/ControlPage';
import { ReportingPage } from './features/pages/ReportingPage';
import { StudiesHub } from './features/pages/StudiesHub';
import { JourneyPage } from './features/pages/StudiesPage';
import { AppLayout } from './layout/AppLayout';
import { allItems } from './layout/navigation';
import { ThemeProvider } from './features/theme/ThemeContext';
import { ToastProvider } from './components/ui/Toast';

const PAGES: Record<string, ReactElement> = {
  dashboard: <DashboardPage />,
  map: <MapPage />,
  auditlog: <AuditLogPage />,
  agents: <AgentsPage />,
  imports: <ImportsPage />,
  users: <UsersPage />,
  roles: <RolesPage />,
  notifications: <NotificationsPage />,
  assets: <AssetsPage />,
  services: <ServicesPage />,
  clock: <QuantumPage />,
  crypto: <CryptoPage />,
  risks: <RisksPage />,
  compliance: <CompliancePage />,
  audits: <AuditsPage />,
  evidence: <EvidencePage />,
  knowledge: <KnowledgePage />,
  ledger: <LedgerPage />,
  certificates: <CertificatesPage />,
  assistant: <AssistantPage />,
  threat: <ThreatPage />,
  control: <ControlPage />,
  reporting: <ReportingPage />,
  journey: <JourneyPage />,
};

const routes = allItems.map((item) => {
  const page = PAGES[item.key] ?? <ModulePage item={item} />;
  return {
    path: item.path.slice(1),
    element: item.permission ? (
      <RequirePermission permission={item.permission}>{page}</RequirePermission>
    ) : (
      page
    ),
  };
});

const router = createBrowserRouter([
  { path: '/login', element: <LoginPage /> },
  {
    element: <RequireAuth />,
    children: [
      { path: '/studies', element: <StudiesHub /> },
      {
        element: <AppLayout />,
        children: [
          { index: true, element: <Navigate to="/dashboard" replace /> },
          ...routes,
          { path: '*', element: <Navigate to="/dashboard" replace /> },
        ],
      },
    ],
  },
]);

export default function App() {
  return (
    <ThemeProvider>
      <ToastProvider>
        <AuthProvider>
          <RouterProvider router={router} />
        </AuthProvider>
      </ToastProvider>
    </ThemeProvider>
  );
}
