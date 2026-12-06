"use client";

import { AppShell } from "@/components/AppShell";
import { ChatPanel } from "@/components/ChatPanel";
import { RequireAuth } from "@/components/RequireAuth";

export default function AssistantPage() {
  return (
    <RequireAuth>
      <AppShell title="AI Assistant" crumb="Workspace / AI Assistant">
        <ChatPanel />
      </AppShell>
    </RequireAuth>
  );
}
