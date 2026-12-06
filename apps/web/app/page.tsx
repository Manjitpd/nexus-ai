import { AppShell } from "@/components/AppShell";
import { Dashboard } from "@/components/Dashboard";
import { RequireAuth } from "@/components/RequireAuth";

export default function HomePage() {
  return (
    <RequireAuth>
      <AppShell title="Dashboard" crumb="Workspace">
        <Dashboard />
      </AppShell>
    </RequireAuth>
  );
}
