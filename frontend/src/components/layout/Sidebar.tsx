import { NavLink } from "react-router-dom";
import {
  LayoutDashboard, Monitor, ShieldCheck, Usb, RefreshCw, Bug, ShieldAlert, Flame, Lock, Package, Users2,
  Bell, FileBarChart, ScrollText, UserCog, Plug, Settings, Shield, FolderTree, type LucideIcon,
} from "lucide-react";
import { useAuth } from "@/hooks/useAuth";
import { cn } from "@/lib/utils";

interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  resource: string;
}

export const NAV_SECTIONS: { title: string; items: NavItem[] }[] = [
  {
    title: "Overview",
    items: [
      { to: "/", label: "Dashboard", icon: LayoutDashboard, resource: "compliance" },
      { to: "/endpoints", label: "Endpoints", icon: Monitor, resource: "endpoints" },
      { to: "/directory", label: "AD Computers", icon: FolderTree, resource: "endpoints" },
      { to: "/alerts", label: "Alerts", icon: Bell, resource: "alerts" },
    ],
  },
  {
    title: "Compliance",
    items: [
      { to: "/policies", label: "Policies", icon: ShieldCheck, resource: "policies" },
      { to: "/updates", label: "Windows Update", icon: RefreshCw, resource: "updates" },
      { to: "/patches", label: "Patches", icon: Bug, resource: "patches" },
      { to: "/usb", label: "USB Control", icon: Usb, resource: "usb" },
      { to: "/software", label: "Software", icon: Package, resource: "software" },
    ],
  },
  {
    title: "Security",
    items: [
      { to: "/antivirus", label: "Antivirus", icon: ShieldAlert, resource: "antivirus" },
      { to: "/firewall", label: "Firewall", icon: Flame, resource: "firewall" },
      { to: "/security", label: "Device Security", icon: Lock, resource: "security" },
    ],
  },
  {
    title: "Administration",
    items: [
      { to: "/groups", label: "Groups", icon: Users2, resource: "groups" },
      { to: "/reports", label: "Reports", icon: FileBarChart, resource: "reports" },
      { to: "/audit", label: "Audit Logs", icon: ScrollText, resource: "audit" },
      { to: "/users", label: "Users & Roles", icon: UserCog, resource: "users" },
      { to: "/integrations", label: "Integrations", icon: Plug, resource: "integrations" },
      { to: "/settings", label: "Settings", icon: Settings, resource: "settings" },
    ],
  },
];

export function Sidebar({ open, onNavigate }: { open: boolean; onNavigate: () => void }) {
  const { can } = useAuth();
  return (
    <aside
      className={cn(
        "fixed inset-y-0 left-0 z-40 flex w-60 flex-col bg-sidebar text-sidebar-foreground transition-transform lg:translate-x-0",
        open ? "translate-x-0" : "-translate-x-full",
      )}
    >
      <div className="flex h-14 items-center gap-2 border-b border-white/10 px-4">
        <Shield className="h-6 w-6 text-blue-400" />
        <div className="leading-tight">
          <p className="text-sm font-semibold text-white">IT Compliance</p>
          <p className="text-[11px]">Endpoint Management</p>
        </div>
      </div>
      <nav className="flex-1 overflow-y-auto px-2 py-3">
        {NAV_SECTIONS.map((section) => {
          const items = section.items.filter((i) => can(i.resource));
          if (!items.length) return null;
          return (
            <div key={section.title} className="mb-4">
              <p className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-sidebar-foreground/60">{section.title}</p>
              {items.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.to === "/"}
                  onClick={onNavigate}
                  className={({ isActive }) =>
                    cn(
                      "flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors",
                      isActive ? "bg-white/10 font-medium text-white" : "hover:bg-white/5 hover:text-white",
                    )
                  }
                >
                  <item.icon className="h-4 w-4" />
                  {item.label}
                </NavLink>
              ))}
            </div>
          );
        })}
      </nav>
    </aside>
  );
}
