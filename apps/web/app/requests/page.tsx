"use client";

import { AppShell } from "@/components/AppShell";
import { RequestsPanel } from "@/components/RequestsPanel";
import { RequireAuth } from "@/components/RequireAuth";

export default function RequestsPage() {
  return (
    <RequireAuth>
      <AppShell title="My Requests" crumb="Workspace / My Requests">
        <RequestsPanel />
      </AppShell>
    </RequireAuth>
  );
}
