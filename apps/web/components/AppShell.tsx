"use client";

import {
  Bot,
  ClipboardList,
  LayoutDashboard,
  LogOut,
  Menu,
  Shield,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { useAuth } from "@/components/AuthProvider";
import { Dropdown } from "@/components/ui/Dropdown";

const LINKS = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/assistant", label: "AI Assistant", icon: Bot },
  { href: "/requests", label: "My Requests", icon: ClipboardList },
];

export function AppShell({
  title,
  crumb,
  children,
}: {
  title: string;
  crumb: string;
  children: ReactNode;
}) {
  const pathname = usePathname();
  const { employee, demoEmployees, demoLogin, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const [switchError, setSwitchError] = useState<string | null>(null);

  useEffect(() => {
    setOpen(false);
  }, [pathname]);

  if (!employee) {
    return null;
  }

  const links = employee.role === "admin" ? [...LINKS, { href: "/admin", label: "Admin", icon: Shield }] : LINKS;
  const initials = employee.full_name
    .split(" ")
    .slice(0, 2)
    .map((part) => part[0])
    .join("")
    .toUpperCase();

  return (
    <div className="app-shell">
      {open ? <button type="button" className="scrim" aria-label="Close navigation" onClick={() => setOpen(false)} /> : null}
      <aside className={open ? "sidebar open" : "sidebar"}>
        <Link href="/" className="brand">
          <span className="brand-mark" aria-hidden>
            <Bot size={18} />
          </span>
          <span>
            <strong>Nexus AI</strong>
            <small>Workplace assistant</small>
          </span>
        </Link>
        <nav className="side-nav" aria-label="Workspace">
          {links.map((link) => {
            const Icon = link.icon;
            const active = pathname === link.href;
            return (
              <Link key={link.href} href={link.href} className={active ? "active" : ""}>
                <Icon size={18} />
                {link.label}
              </Link>
            );
          })}
        </nav>
        <div className="sidebar-user">
          <span className="avatar" aria-hidden>
            {initials}
          </span>
          <div>
            <strong>{employee.full_name}</strong>
            <small>
              {employee.department} · {employee.role}
            </small>
          </div>
          <button type="button" className="icon-btn" aria-label="Log out" onClick={logout}>
            <LogOut size={16} />
          </button>
        </div>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <button type="button" className="icon-btn menu-btn" aria-label="Open navigation" onClick={() => setOpen(true)}>
            {open ? <X size={18} /> : <Menu size={18} />}
          </button>
          <div className="topbar-title">
            <p>{crumb}</p>
            <h1>{title}</h1>
          </div>
          <div className="topbar-actions">
            {demoEmployees.length > 0 ? (
              <Dropdown label="Sample employees">
                {demoEmployees.map((person) => (
                  <button
                    key={person.employee_code}
                    type="button"
                    className={person.employee_code === employee.employee_code ? "menu-item selected" : "menu-item"}
                    onClick={async () => {
                      setSwitchError(null);
                      try {
                        await demoLogin(person.employee_code);
                      } catch (caught) {
                        setSwitchError(caught instanceof Error ? caught.message : "Unable to switch employee.");
                      }
                    }}
                  >
                    <strong>{person.full_name}</strong>
                    <small>
                      {person.department} · {person.role}
                    </small>
                  </button>
                ))}
              </Dropdown>
            ) : null}
            <div className="who">
              <strong>{employee.full_name}</strong>
              <small>{employee.designation}</small>
            </div>
          </div>
        </header>
        {switchError ? (
          <p className="banner error" role="alert">
            {switchError}
          </p>
        ) : null}
        <div className="content">{children}</div>
      </div>
    </div>
  );
}
