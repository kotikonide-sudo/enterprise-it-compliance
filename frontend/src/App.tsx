import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { AppLayout, RequirePermission } from "./components/layout/AppLayout";
import { LoadingSpinner } from "./components/common/LoadingSpinner";
import { useAuth } from "./hooks/useAuth";
import LoginPage from "./pages/LoginPage";
import NotFoundPage from "./pages/NotFoundPage";

const DashboardPage = lazy(() => import("./pages/DashboardPage"));
const EndpointsPage = lazy(() => import("./pages/EndpointsPage"));
const EndpointDetailPage = lazy(() => import("./pages/EndpointDetailPage"));
const DirectoryPage = lazy(() => import("./pages/DirectoryPage"));
const PoliciesPage = lazy(() => import("./pages/PoliciesPage"));
const PolicyDetailPage = lazy(() => import("./pages/PolicyDetailPage"));
const USBManagementPage = lazy(() => import("./pages/USBManagementPage"));
const UpdatesPage = lazy(() => import("./pages/UpdatesPage"));
const PatchesPage = lazy(() => import("./pages/PatchesPage"));
const AntivirusPage = lazy(() => import("./pages/AntivirusPage"));
const FirewallPage = lazy(() => import("./pages/FirewallPage"));
const SecurityPage = lazy(() => import("./pages/SecurityPage"));
const SoftwarePage = lazy(() => import("./pages/SoftwarePage"));
const GroupsPage = lazy(() => import("./pages/GroupsPage"));
const AlertsPage = lazy(() => import("./pages/AlertsPage"));
const ReportsPage = lazy(() => import("./pages/ReportsPage"));
const AuditLogsPage = lazy(() => import("./pages/AuditLogsPage"));
const UsersPage = lazy(() => import("./pages/UsersPage"));
const IntegrationsPage = lazy(() => import("./pages/IntegrationsPage"));
const SettingsPage = lazy(() => import("./pages/SettingsPage"));

const guarded = (resource: string, el: JSX.Element) => <RequirePermission resource={resource}>{el}</RequirePermission>;

function Home() {
  // Roles without dashboard access land on the first page they can see
  const { can } = useAuth();
  if (can("compliance")) return <DashboardPage />;
  if (can("endpoints")) return <Navigate to="/endpoints" replace />;
  if (can("audit")) return <Navigate to="/audit" replace />;
  return <Navigate to="/alerts" replace />;
}

export default function App() {
  return (
    <Suspense fallback={<LoadingSpinner />}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route element={<AppLayout />}>
          <Route index element={<Home />} />
          <Route path="endpoints" element={guarded("endpoints", <EndpointsPage />)} />
          <Route path="endpoints/:id" element={guarded("endpoints", <EndpointDetailPage />)} />
          <Route path="directory" element={guarded("endpoints", <DirectoryPage />)} />
          <Route path="policies" element={guarded("policies", <PoliciesPage />)} />
          <Route path="policies/:id" element={guarded("policies", <PolicyDetailPage />)} />
          <Route path="usb" element={guarded("usb", <USBManagementPage />)} />
          <Route path="updates" element={guarded("updates", <UpdatesPage />)} />
          <Route path="patches" element={guarded("patches", <PatchesPage />)} />
          <Route path="antivirus" element={guarded("antivirus", <AntivirusPage />)} />
          <Route path="firewall" element={guarded("firewall", <FirewallPage />)} />
          <Route path="security" element={guarded("security", <SecurityPage />)} />
          <Route path="software" element={guarded("software", <SoftwarePage />)} />
          <Route path="groups" element={guarded("groups", <GroupsPage />)} />
          <Route path="alerts" element={guarded("alerts", <AlertsPage />)} />
          <Route path="reports" element={guarded("reports", <ReportsPage />)} />
          <Route path="audit" element={guarded("audit", <AuditLogsPage />)} />
          <Route path="users" element={guarded("users", <UsersPage />)} />
          <Route path="integrations" element={guarded("integrations", <IntegrationsPage />)} />
          <Route path="settings" element={guarded("settings", <SettingsPage />)} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </Suspense>
  );
}
