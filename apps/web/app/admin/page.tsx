"use client";

import { AdminPanel } from "@/components/AdminPanel";
import { AppShell } from "@/components/AppShell";
import { RequireAuth } from "@/components/RequireAuth";

export default function AdminPage() {
  return (
    <RequireAuth>
      <AppShell title="Admin" crumb="Workspace / Admin">
        <AdminPanel />
      </AppShell>
    </RequireAuth>
  );
}
