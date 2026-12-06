"use client";

import { FormEvent, useEffect, useState } from "react";

import { useAuth } from "@/components/AuthProvider";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { DataTable } from "@/components/ui/DataTable";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorState } from "@/components/ui/ErrorState";
import { LoadingSkeleton } from "@/components/ui/LoadingSkeleton";
import { Modal } from "@/components/ui/Modal";
import { ApiError, apiRequest } from "@/lib/api";
import { formatWhen, statusTone } from "@/lib/status";

type DocumentRow = {
  id: string;
  filename: string;
  mime_type: string;
  status: string;
  error_message: string | null;
  created_at: string;
  chunk_count: number;
};

type TicketRow = {
  id: string;
  employee_name: string;
  category: string;
  priority: string;
  subject: string;
  description: string;
  status: string;
  created_at: string;
};

type LeaveRow = {
  id: string;
  employee_name: string;
  leave_type: string;
  start_date: string;
  end_date: string;
  days: string | number;
  status: string;
  reason: string;
  created_at: string;
};

type ActivityRow = {
  id: string;
  employee_name: string;
  conversation_id: string | null;
  tool_name: string;
  tool_input: Record<string, unknown>;
  tool_output: Record<string, unknown> | null;
  status: string;
  created_at: string;
};

type Tab = "documents" | "tickets" | "leave" | "activity";

const MAX_BYTES = 10 * 1024 * 1024;
const ALLOWED = new Set(["pdf", "docx", "txt", "md", "markdown"]);

function extension(name: string): string {
  const parts = name.toLowerCase().split(".");
  return parts.length > 1 ? parts[parts.length - 1] : "";
}

export function AdminPanel() {
  const { employee } = useAuth();
  const [documents, setDocuments] = useState<DocumentRow[]>([]);
  const [tickets, setTickets] = useState<TicketRow[]>([]);
  const [leaves, setLeaves] = useState<LeaveRow[]>([]);
  const [activity, setActivity] = useState<ActivityRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("documents");
  const [query, setQuery] = useState("");
  const [pendingDelete, setPendingDelete] = useState<DocumentRow | null>(null);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const [documentRows, ticketRows, leaveRows, activityRows] = await Promise.all([
        apiRequest<DocumentRow[]>("/api/documents"),
        apiRequest<TicketRow[]>("/api/admin/tickets"),
        apiRequest<LeaveRow[]>("/api/admin/leave-requests"),
        apiRequest<ActivityRow[]>("/api/admin/activity"),
      ]);
      setDocuments(documentRows);
      setTickets(ticketRows);
      setLeaves(leaveRows);
      setActivity(activityRows);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Admin data could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, [employee?.id]);

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const input = event.currentTarget.elements.namedItem("document");
    const file = input instanceof HTMLInputElement ? input.files?.[0] : undefined;
    if (!file) {
      setError("Choose a file to upload.");
      return;
    }
    if (!ALLOWED.has(extension(file.name))) {
      setError("Upload a PDF, DOCX, TXT, or Markdown file.");
      return;
    }
    if (file.size > MAX_BYTES) {
      setError("The file is larger than 10 MB.");
      return;
    }
    const form = event.currentTarget;
    setUploading(true);
    setError(null);
    setNotice(null);
    try {
      const body = new FormData();
      body.append("file", file);
      const created = await apiRequest<DocumentRow>("/api/documents", { method: "POST", body });
      setNotice(
        created.status === "indexed"
          ? `${created.filename} is indexed and can be searched.`
          : `${created.filename} was saved with status ${created.status}${created.error_message ? `: ${created.error_message}` : ""}.`,
      );
      form.reset();
      await load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The document could not be uploaded.");
    } finally {
      setUploading(false);
    }
  }

  async function remove(document: DocumentRow) {
    setError(null);
    setNotice(null);
    try {
      await apiRequest(`/api/documents/${document.id}`, { method: "DELETE" });
      setNotice(`${document.filename} was deleted.`);
      setPendingDelete(null);
      await load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The document could not be deleted.");
    }
  }

  const needle = query.trim().toLowerCase();
  const visibleDocuments = documents.filter((item) => `${item.filename} ${item.mime_type}`.toLowerCase().includes(needle));
  const visibleTickets = tickets.filter((item) =>
    `${item.id} ${item.employee_name} ${item.subject} ${item.description} ${item.category}`.toLowerCase().includes(needle),
  );
  const visibleLeaves = leaves.filter((item) =>
    `${item.employee_name} ${item.leave_type} ${item.reason}`.toLowerCase().includes(needle),
  );
  const visibleActivity = activity.filter((item) =>
    `${item.tool_name} ${item.employee_name}`.toLowerCase().includes(needle),
  );

  return (
    <Card>
      <div className="tabs" role="tablist">
        {(
          [
            ["documents", "Documents"],
            ["tickets", "Tickets"],
            ["leave", "Leave requests"],
            ["activity", "Agent activity"],
          ] as const
        ).map(([value, label]) => (
          <button key={value} type="button" className={tab === value ? "active" : ""} onClick={() => setTab(value)}>
            {label}
          </button>
        ))}
      </div>
      <div className="filters">
        <input className="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search this section" />
      </div>
      {notice ? <p className="result">{notice}</p> : null}
      {error ? <ErrorState message={error} onRetry={() => void load()} /> : null}
      {loading ? <LoadingSkeleton /> : null}

      {!loading && !error && tab === "documents" ? (
        <>
          <form className="upload" onSubmit={upload}>
            <label className="stack-label">
              PDF, DOCX, TXT, or Markdown, up to 10 MB
              <input className="field" name="document" type="file" accept=".pdf,.docx,.txt,.md,.markdown,application/pdf,text/plain,text/markdown" />
            </label>
            <Button type="submit" disabled={uploading}>
              {uploading ? "Uploading and indexing…" : "Upload"}
            </Button>
          </form>
          {visibleDocuments.length === 0 ? (
            <EmptyState title="No documents" detail="Uploaded policy files and their indexing status appear here." />
          ) : (
            <DataTable>
              <thead>
                <tr>
                  <th>File</th>
                  <th>Type</th>
                  <th>Uploaded</th>
                  <th>Indexing</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {visibleDocuments.map((document) => (
                  <tr key={document.id}>
                    <td data-label="File">
                      {document.filename}
                      {document.error_message ? <p className="muted">{document.error_message}</p> : null}
                    </td>
                    <td data-label="Type">{document.mime_type}</td>
                    <td data-label="Uploaded">{formatWhen(document.created_at)}</td>
                    <td data-label="Indexing">
                      <Badge tone={statusTone(document.status)}>
                        {document.status === "indexed" ? `${document.status} · ${document.chunk_count}` : document.status}
                      </Badge>
                    </td>
                    <td data-label="Action">
                      <Button variant="secondary" onClick={() => setPendingDelete(document)}>
                        Delete
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
          )}
        </>
      ) : null}

      {!loading && !error && tab === "tickets" ? (
        visibleTickets.length === 0 ? (
          <EmptyState title="No tickets" detail="Support tickets created by employees appear here." />
        ) : (
          <DataTable>
            <thead>
              <tr>
                <th>Ticket</th>
                <th>Employee</th>
                <th>Category</th>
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
                    <p className="muted">{ticket.id}</p>
                  </td>
                  <td data-label="Employee">{ticket.employee_name}</td>
                  <td data-label="Category">{ticket.category}</td>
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

      {!loading && !error && tab === "leave" ? (
        visibleLeaves.length === 0 ? (
          <EmptyState title="No leave requests" detail="Employee leave requests appear here after confirmation." />
        ) : (
          <DataTable>
            <thead>
              <tr>
                <th>Employee</th>
                <th>Type</th>
                <th>Start</th>
                <th>End</th>
                <th>Days</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {visibleLeaves.map((leave) => (
                <tr key={leave.id}>
                  <td data-label="Employee">{leave.employee_name}</td>
                  <td data-label="Type">{leave.leave_type}</td>
                  <td data-label="Start">{leave.start_date}</td>
                  <td data-label="End">{leave.end_date}</td>
                  <td data-label="Days">{String(leave.days)}</td>
                  <td data-label="Status">
                    <Badge tone={statusTone(leave.status)}>{leave.status}</Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        )
      ) : null}

      {!loading && !error && tab === "activity" ? (
        visibleActivity.length === 0 ? (
          <EmptyState title="No activity" detail="Agent tool calls are recorded here after employees use the assistant." />
        ) : (
          <DataTable>
            <thead>
              <tr>
                <th>Tool</th>
                <th>Employee</th>
                <th>Status</th>
                <th>Timestamp</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {visibleActivity.map((entry) => (
                <tr key={entry.id}>
                  <td data-label="Tool">{entry.tool_name}</td>
                  <td data-label="Employee">
                    {entry.employee_name}
                    {entry.conversation_id ? <p className="muted">{entry.conversation_id}</p> : null}
                  </td>
                  <td data-label="Status">
                    <Badge tone={statusTone(entry.status)}>{entry.status}</Badge>
                  </td>
                  <td data-label="Timestamp">{formatWhen(entry.created_at)}</td>
                  <td data-label="Details">
                    <details>
                      <summary>Input and output</summary>
                      <p className="muted">Input</p>
                      <pre>{JSON.stringify(entry.tool_input, null, 2)}</pre>
                      <p className="muted">Output</p>
                      <pre>{JSON.stringify(entry.tool_output, null, 2)}</pre>
                    </details>
                  </td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        )
      ) : null}

      <Modal
        open={pendingDelete !== null}
        title="Delete document"
        confirmLabel="Delete"
        busy={false}
        onClose={() => setPendingDelete(null)}
        onConfirm={() => {
          if (pendingDelete) {
            void remove(pendingDelete);
          }
        }}
      >
        {pendingDelete ? `${pendingDelete.filename} will be removed from the knowledge base.` : null}
      </Modal>
    </Card>
  );
}
