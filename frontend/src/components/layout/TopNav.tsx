import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Bell, LogOut, Menu, Moon, Sun, Monitor as MonitorIcon, KeyRound } from "lucide-react";
import { useAuth } from "@/hooks/useAuth";
import { useTheme } from "@/contexts/ThemeContext";
import { useAlertOverview } from "@/hooks/useAlerts";
import { titleCase } from "@/lib/utils";
import { ChangePasswordDialog } from "./ChangePasswordDialog";

export function TopNav({ onMenu }: { onMenu: () => void }) {
  const { user, logout, can } = useAuth();
  const { theme, setTheme } = useTheme();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);
  const [pwOpen, setPwOpen] = useState(false);
  const { data: alerts } = useAlertOverview();
  const openAlerts = can("alerts") ? (alerts?.open ?? 0) : 0;

  const nextTheme = theme === "light" ? "dark" : theme === "dark" ? "system" : "light";
  const ThemeIcon = theme === "light" ? Sun : theme === "dark" ? Moon : MonitorIcon;

  return (
    <header className="sticky top-0 z-30 flex h-14 items-center gap-2 border-b bg-card/95 px-4 backdrop-blur">
      <button className="rounded p-2 hover:bg-muted lg:hidden" onClick={onMenu} aria-label="Open menu">
        <Menu className="h-5 w-5" />
      </button>
      <div className="ml-auto flex items-center gap-1">
        <button className="rounded p-2 hover:bg-muted" onClick={() => setTheme(nextTheme)} title={`Theme: ${theme}`} aria-label="Toggle theme">
          <ThemeIcon className="h-5 w-5" />
        </button>
        {can("alerts") && (
          <Link to="/alerts?status=open" className="relative rounded p-2 hover:bg-muted" aria-label={`${openAlerts} open alerts`}>
            <Bell className="h-5 w-5" />
            {openAlerts > 0 && (
              <span className="absolute right-0.5 top-0.5 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-semibold text-white">
                {openAlerts > 99 ? "99+" : openAlerts}
              </span>
            )}
          </Link>
        )}
        <div className="relative">
          <button className="flex items-center gap-2 rounded-md px-2 py-1 hover:bg-muted" onClick={() => setMenuOpen((o) => !o)}>
            <span className="flex h-8 w-8 items-center justify-center rounded-full bg-primary text-xs font-semibold text-primary-foreground">
              {user?.full_name?.split(" ").map((p) => p[0]).slice(0, 2).join("").toUpperCase()}
            </span>
            <span className="hidden text-left leading-tight sm:block">
              <span className="block text-sm font-medium">{user?.full_name}</span>
              <span className="block text-xs text-muted-foreground">{titleCase(user?.role?.name)}</span>
            </span>
          </button>
          {menuOpen && (
            <>
              <div className="fixed inset-0 z-10" onClick={() => setMenuOpen(false)} />
              <div className="absolute right-0 z-20 mt-1 w-48 rounded-md border bg-card py-1 shadow-lg">
                <button className="flex w-full items-center gap-2 px-3 py-2 text-sm hover:bg-muted" onClick={() => { setMenuOpen(false); setPwOpen(true); }}>
                  <KeyRound className="h-4 w-4" /> Change password
                </button>
                <button
                  className="flex w-full items-center gap-2 px-3 py-2 text-sm text-red-600 hover:bg-muted"
                  onClick={async () => { await logout(); navigate("/login"); }}
                >
                  <LogOut className="h-4 w-4" /> Sign out
                </button>
              </div>
            </>
          )}
        </div>
      </div>
      <ChangePasswordDialog open={pwOpen} onClose={() => setPwOpen(false)} />
    </header>
  );
}
