import { useState } from "react";
import { Navigate, Outlet, useLocation } from "react-router-dom";
import { Sidebar } from "./Sidebar";
import { TopNav } from "./TopNav";
import { useAuth } from "@/hooks/useAuth";
import { LoadingSpinner } from "@/components/common/LoadingSpinner";

export function AppLayout() {
  const { user, loading } = useAuth();
  const location = useLocation();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  if (loading) return <LoadingSpinner label="Signing in…" />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;

  return (
    <div className="min-h-screen">
      <Sidebar open={sidebarOpen} onNavigate={() => setSidebarOpen(false)} />
      {sidebarOpen && <div className="fixed inset-0 z-30 bg-black/40 lg:hidden" onClick={() => setSidebarOpen(false)} />}
      <div className="lg:pl-60">
        <TopNav onMenu={() => setSidebarOpen(true)} />
        <main className="mx-auto max-w-[1600px] p-4 md:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}

export function RequirePermission({ resource, children }: { resource: string; children: JSX.Element }) {
  const { can } = useAuth();
  if (!can(resource)) {
    return (
      <div className="py-20 text-center">
        <p className="text-lg font-semibold">Access denied</p>
        <p className="mt-1 text-sm text-muted-foreground">Your role doesn't include access to {resource}.</p>
      </div>
    );
  }
  return children;
}
