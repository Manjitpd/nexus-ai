import type { BadgeTone } from "@/lib/status";

export function Badge({ tone = "neutral", children }: { tone?: BadgeTone; children: string }) {
  return <span className={`badge ${tone}`}>{children}</span>;
}
