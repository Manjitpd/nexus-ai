"use client";

import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { apiRequest, ApiError } from "@/lib/api";
import { clearToken, readToken, writeToken } from "@/lib/session";
import type { DemoEmployee, EmployeeProfile, TokenResponse } from "@/lib/types";

type AuthContextValue = {
  employee: EmployeeProfile | null;
  demoEmployees: DemoEmployee[];
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  demoLogin: (employeeCode: string) => Promise<void>;
  logout: () => void;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [employee, setEmployee] = useState<EmployeeProfile | null>(null);
  const [demoEmployees, setDemoEmployees] = useState<DemoEmployee[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const token = readToken();

    async function restore() {
      try {
        const options = await apiRequest<DemoEmployee[]>("/api/auth/demo-employees", {}, null);
        if (active) {
          setDemoEmployees(options);
        }
      } catch (error) {
        if (active && !(error instanceof ApiError && error.status === 404)) {
          setDemoEmployees([]);
        }
      }

      if (!token) {
        if (active) {
          setLoading(false);
        }
        return;
      }

      try {
        const profile = await apiRequest<EmployeeProfile>("/api/auth/me", {}, token);
        if (active) {
          setEmployee(profile);
        }
      } catch (error) {
        clearToken();
        if (active) {
          setEmployee(null);
        }
        if (
          error instanceof ApiError &&
          error.code === "token_expired" &&
          window.location.pathname !== "/login"
        ) {
          window.location.assign("/login?expired=1");
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }

    void restore();
    return () => {
      active = false;
    };
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      employee,
      demoEmployees,
      loading,
      async login(email: string, password: string) {
        const session = await apiRequest<TokenResponse>(
          "/api/auth/login",
          { method: "POST", body: JSON.stringify({ email, password }) },
          null,
        );
        writeToken(session.access_token);
        setEmployee(session.employee);
      },
      async demoLogin(employeeCode: string) {
        const session = await apiRequest<TokenResponse>(
          "/api/auth/demo-login",
          { method: "POST", body: JSON.stringify({ employee_code: employeeCode }) },
          null,
        );
        writeToken(session.access_token);
        setEmployee(session.employee);
      },
      logout() {
        clearToken();
        setEmployee(null);
        window.location.assign("/login");
      },
    }),
    [demoEmployees, employee, loading],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return value;
}
