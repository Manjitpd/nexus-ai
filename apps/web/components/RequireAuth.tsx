"use client";

import { useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";

import { useAuth } from "@/components/AuthProvider";

export function RequireAuth({ children }: { children: ReactNode }) {
  const { employee, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!loading && !employee) {
      router.replace("/login");
    }
  }, [employee, loading, router]);

  if (loading || !employee) {
    return (
      <main className="gate">
        <p>{loading ? "Checking your session…" : "Redirecting to sign in…"}</p>
      </main>
    );
  }

  return <>{children}</>;
}
