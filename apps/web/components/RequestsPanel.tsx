"use client";

import { useEffect, useState } from "react";

import { useAuth } from "@/components/AuthProvider";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { DataTable } from "@/components/ui/DataTable";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorState } from "@/components/ui/ErrorState";
import { LoadingSkeleton } from "@/components/ui/LoadingSkeleton";
import { ApiError, apiRequest } from "@/lib/api";
import { formatWhen, statusTone } from "@/lib/status";

type LeaveRequest = {
  id: string;
  leave_type: string;
  start_date: string;
  end_date: string;
  days: string | number;
  reason: string;
  status: string;
  created_at: string;
};

type Ticket = {
  id: string;
  category: string;
  priority: string;
  subject: string;
  description: string;
  status: string;
  created_at: string;
};

export function RequestsPanel() {
  const { employee } = useAuth();
  const [leaves, setLeaves] = useState<LeaveRequest[]>([]);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("all");
  const [tab, setTab] = useState<"leave" | "tickets">("leave");

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const [leaveRows, ticketRows] = await Promise.all([
        apiRequest<LeaveRequest[]>("/api/me/leave-requests"),
        apiRequest<Ticket[]>("/api/me/tickets"),
      ]);
      setLeaves(leaveRows);
      setTickets(ticketRows);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Your requests could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    const refresh = () => {
      void load();
    };
    window.addEventListener("nexus-requests-changed", refresh);
    return () => window.removeEventListener("nexus-requests-changed", refresh);
  }, [employee?.id]);

  const needle = query.trim().toLowerCase();
  const visibleLeaves = leaves.filter((item) => {
    const matchesStatus = status === "all" || item.status === status;
    const haystack = `${item.id} ${item.leave_type} ${item.reason}`.toLowerCase();
    return matchesStatus && haystack.includes(needle);
  });
  const visibleTickets = tickets.filter((item) => {
    const matchesStatus = status === "all" || item.status === status;
    const haystack = `${item.id} ${item.subject} ${item.description} ${item.category}`.toLowerCase();
    return matchesStatus && haystack.includes(needle);
  });

  return (
    <Card>
      <div className="tabs" role="tablist">
        <button type="button" className={tab === "leave" ? "active" : ""} onClick={() => setTab("leave")}>
          Leave requests
        </button>
        <button type="button" className={tab === "tickets" ? "active" : ""} onClick={() => setTab("tickets")}>
          Support tickets
        </button>
      </div>
      <div className="filters">
        <input className="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search requests" />
        <select className="field" value={status} onChange={(event) => setStatus(event.target.value)} aria-label="Filter by status">
          <option value="all">All statuses</option>
          <option value="pending">Pending</option>
          <option value="approved">Approved</option>
          <option value="rejected">Rejected</option>
          <option value="open">Open</option>
          <option value="in_progress">In progress</option>
        </select>
        <Button variant="secondary" onClick={() => void load()} disabled={loading}>
          {loading ? "Loading…" : "Refresh"}
        </Button>
      </div>
      {error ? <ErrorState message={error} onRetry={() => void load()} /> : null}
      {loading ? <LoadingSkeleton /> : null}
      {!loading && !error && tab === "leave" ? (
        visibleLeaves.length === 0 ? (
          <EmptyState title="No leave requests" detail="Requests you confirm in the assistant appear in this list." />
        ) : (
          <DataTable>
            <thead>
              <tr>
                <th>Request</th>
                <th>Type</th>
                <th>Dates</th>
                <th>Days</th>
                <th>Description</th>
                <th>Status</th>
                <th>Created</th>
              </tr>
            </thead>
            <tbody>
              {visibleLeaves.map((leave) => (
                <tr key={leave.id}>
                  <td data-label="Request">{leave.id.slice(0, 8)}</td>
                  <td data-label="Type">{leave.leave_type}</td>
                  <td data-label="Dates">
                    {leave.start_date} to {leave.end_date}
                  </td>
                  <td data-label="Days">{String(leave.days)}</td>
                  <td data-label="Description">{leave.reason}</td>
                  <td data-label="Status">
                    <Badge tone={statusTone(leave.status)}>{leave.status}</Badge>
                  </td>
                  <td data-label="Created">{formatWhen(leave.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        )
      ) : null}
      {!loading && !error && tab === "tickets" ? (
        visibleTickets.length === 0 ? (
          <EmptyState title="No support tickets" detail="Tickets you confirm in the assistant appear in this list." />
        ) : (
          <DataTable>
            <thead>
              <tr>
                <th>Ticket</th>
                <th>Type</th>
                <th>Priority</th>
                <th>Description</th>
                <th>Status</th>
                <th>Created</th>
              </tr>
            </thead>
            <tbody>
              {visibleTickets.map((ticket) => (
                <tr key={ticket.id}>
                  <td data-label="Ticket">
                    {ticket.subject}
                    <p className="muted">{ticket.id.slice(0, 8)}</p>
                  </td>
                  <td data-label="Type">{ticket.category}</td>
                  <td data-label="Priority">{ticket.priority}</td>
                  <td data-label="Description">{ticket.description}</td>
                  <td data-label="Status">
                    <Badge tone={statusTone(ticket.status)}>{ticket.status}</Badge>
                  </td>
                  <td data-label="Created">{formatWhen(ticket.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        )
      ) : null}
    </Card>
  );
}
