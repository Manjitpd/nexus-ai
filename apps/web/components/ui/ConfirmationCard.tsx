import type { ReactNode } from "react";

import { Button } from "@/components/ui/Button";

export function ConfirmationCard({
  title,
  summary,
  children,
  confirmLabel,
  onConfirm,
  onCancel,
  busy,
}: {
  title: string;
  summary: string;
  children?: ReactNode;
  confirmLabel: string;
  onConfirm: () => void;
  onCancel: () => void;
  busy: boolean;
}) {
  return (
    <article className="confirm-card">
      <h3>{title}</h3>
      <p>{summary}</p>
      {children}
      <div className="btn-row">
        <Button onClick={onConfirm} disabled={busy}>
          {busy ? "Working…" : confirmLabel}
        </Button>
        <Button variant="secondary" onClick={onCancel} disabled={busy}>
          Cancel
        </Button>
      </div>
    </article>
  );
}
