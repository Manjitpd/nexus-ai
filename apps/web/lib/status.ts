export type BadgeTone = "ok" | "warn" | "bad" | "info" | "neutral";

export function statusTone(status: string): BadgeTone {
  const value = status.toLowerCase();
  if (value === "approved" || value === "indexed" || value === "success" || value === "ok") {
    return "ok";
  }
  if (value === "rejected" || value === "failed" || value === "error" || value === "cancelled") {
    return "bad";
  }
  if (value === "open" || value === "in_progress") {
    return "info";
  }
  if (value === "pending" || value === "processing" || value === "uploading" || value === "degraded" || value === "missing") {
    return "warn";
  }
  return "neutral";
}

export function formatWhen(value: string): string {
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
}
