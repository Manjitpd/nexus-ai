"use client";

import { Bot, CalendarDays, LifeBuoy, Ticket } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/AuthProvider";
import { Badge } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorState } from "@/components/ui/ErrorState";
import { LoadingSkeleton } from "@/components/ui/LoadingSkeleton";
import { ApiError, apiRequest } from "@/lib/api";
import { formatWhen, statusTone } from "@/lib/status";

type Balance = {
  leave_type: string;
  year: number;
  remaining_days: string | number;
};

type LeaveRequest = {
  id: string;
  leave_type: string;
  start_date: string;
  end_date: string;
  status: string;
  reason: string;
  created_at: string;
};

type TicketRow = {
  id: string;
  subject: string;
  status: string;
  category: string;
  created_at: string;
};

export function Dashboard() {
  const { employee } = useAuth();
  const [balances, setBalances] = useState<Balance[]>([]);
  const [leaves, setLeaves] = useState<LeaveRequest[]>([]);
  const [tickets, setTickets] = useState<TicketRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    if (!employee) {
      return;
    }
    setLoading(true);
    setError(null);
    Promise.all([
      apiRequest<Balance[]>("/api/me/leave-balances"),
      apiRequest<LeaveRequest[]>("/api/me/leave-requests"),
      apiRequest<TicketRow[]>("/api/me/tickets"),
    ])
      .then(([balanceRows, leaveRows, ticketRows]) => {
        if (!cancelled) {
          setBalances(balanceRows);
          setLeaves(leaveRows);
          setTickets(ticketRows);
        }
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setError(caught instanceof ApiError ? caught.message : "Your workspace data could not be loaded.");
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [employee?.id]);

  const pending = leaves.filter((item) => item.status === "pending");
  const openTickets = tickets.filter((item) => item.status === "open" || item.status === "in_progress");
  const recent = [
    ...leaves.map((item) => ({
      id: item.id,
      title: `${item.leave_type} leave`,
      detail: item.reason,
      when: item.created_at,
      status: item.status,
    })),
    ...tickets.map((item) => ({
      id: item.id,
      title: item.subject,
      detail: item.category,
      when: item.created_at,
      status: item.status,
    })),
  ]
    .sort((left, right) => right.when.localeCompare(left.when))
    .slice(0, 5);

  return (
    <div className="stack">
      <Card className="welcome">
        <div>
          <h2>Welcome back, {employee?.full_name}</h2>
          <p className="muted">
            {employee?.designation} · {employee?.department}
          </p>
        </div>
        <Link href="/assistant" className="btn primary">
          <Bot size={16} /> Open AI Assistant
        </Link>
      </Card>

      {error ? <ErrorState message={error} /> : null}
      {loading ? <LoadingSkeleton rows={2} /> : null}

      {!loading && !error ? (
        <>
          <div className="stats">
            {balances.map((balance) => (
              <article key={`${balance.leave_type}-${balance.year}`} className="stat">
                <div className="stat-icon">
                  <CalendarDays size={16} />
                </div>
                <span>
                  {balance.leave_type} leave · {balance.year}
                </span>
                <strong>{String(balance.remaining_days)}</strong>
                <p>days remaining</p>
              </article>
            ))}
            <article className="stat">
              <div className="stat-icon">
                <CalendarDays size={16} />
              </div>
              <span>Pending leave</span>
              <strong>{pending.length}</strong>
              <p>awaiting a decision</p>
            </article>
            <article className="stat">
              <div className="stat-icon">
                <Ticket size={16} />
              </div>
              <span>Open tickets</span>
              <strong>{openTickets.length}</strong>
              <p>assigned to you</p>
            </article>
          </div>

          <div className="grid-2">
            <Card>
              <div className="section-head">
                <h2>Pending leave requests</h2>
                <Link href="/requests">View all</Link>
              </div>
              {pending.length === 0 ? (
                <EmptyState title="No pending leave" detail="Confirmed requests that are still awaiting a decision appear here." />
              ) : (
                <div className="activity-list">
                  {pending.slice(0, 4).map((item) => (
                    <article key={item.id}>
                      <div>
                        <strong>
                          {item.leave_type} · {item.start_date} to {item.end_date}
                        </strong>
                        <p className="muted">{item.reason}</p>
                      </div>
                      <Badge tone={statusTone(item.status)}>{item.status}</Badge>
                    </article>
                  ))}
                </div>
              )}
            </Card>
            <Card>
              <div className="section-head">
                <h2>Open support tickets</h2>
                <LifeBuoy size={16} color="#4F46E5" />
              </div>
              {openTickets.length === 0 ? (
                <EmptyState title="No open tickets" detail="Tickets you confirm in the assistant show up here." />
              ) : (
                <div className="activity-list">
                  {openTickets.slice(0, 4).map((item) => (
                    <article key={item.id}>
                      <div>
                        <strong>{item.subject}</strong>
                        <p className="muted">{item.category}</p>
                      </div>
                      <Badge tone="info">{item.status}</Badge>
                    </article>
                  ))}
                </div>
              )}
            </Card>
          </div>

          <Card>
            <div className="section-head">
              <h2>Recent activity</h2>
            </div>
            {recent.length === 0 ? (
              <EmptyState title="No recent requests" detail="Your leave requests and tickets will be listed after you create them." />
            ) : (
              <div className="activity-list">
                {recent.map((item) => (
                  <article key={item.id}>
                    <div>
                      <strong>{item.title}</strong>
                      <p className="muted">
                        {item.detail} · {formatWhen(item.when)}
                      </p>
                    </div>
                    <Badge tone={statusTone(item.status)}>{item.status}</Badge>
                  </article>
                ))}
              </div>
            )}
          </Card>
        </>
      ) : null}
    </div>
  );
}
