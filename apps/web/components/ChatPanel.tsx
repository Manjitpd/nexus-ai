"use client";

import { Send } from "lucide-react";
import { FormEvent, useEffect, useState } from "react";

import { useAuth } from "@/components/AuthProvider";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { ConfirmationCard } from "@/components/ui/ConfirmationCard";
import { TextArea } from "@/components/ui/Input";
import { ApiError, apiRequest } from "@/lib/api";
import { formatWhen, statusTone } from "@/lib/status";

type PendingAction = {
  id: string;
  action_type: string;
  status: string;
  summary: string;
  payload: Record<string, unknown>;
  expires_at: string | null;
  confirmed_at: string | null;
};

type SourceCitation = {
  document_name: string;
  section: string | null;
  page_number: number | null;
  content?: string | null;
};

type ToolCall = {
  name: string;
  arguments: Record<string, unknown>;
  output?: Record<string, unknown> | null;
  status?: string | null;
  created_at?: string | null;
};

type ChatResponse = {
  answer: string;
  conversation_id: string;
  sources: SourceCitation[];
  tool_calls?: ToolCall[];
  pending_action: PendingAction | null;
};

type ConfirmResponse = {
  action: PendingAction;
  result: { kind: string; id: string; message: string };
};

type LeaveBalance = {
  leave_type: string;
  year: number;
  remaining_days: string | number;
};

type ChatMessage = {
  role: "user" | "assistant";
  content: string;
  sources?: SourceCitation[];
  toolCalls?: ToolCall[];
};

const ACTION_LABELS: Record<string, string> = {
  create_leave_request: "Leave request and manager email",
  create_ticket: "Ticket",
  draft_email: "Email draft",
};

function formatJson(value: unknown): string {
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

function asRecord(value: unknown): Record<string, unknown> | null {
  if (value && typeof value === "object" && !Array.isArray(value)) {
    return value as Record<string, unknown>;
  }
  return null;
}

function LeavePreview({ payload }: { payload: Record<string, unknown> }) {
  const balance = asRecord(payload.balance);
  const passages = Array.isArray(payload.policy_passages) ? payload.policy_passages : [];
  const notes = Array.isArray(payload.validation) ? payload.validation.filter((item) => typeof item === "string") : [];
  return (
    <div className="leave-preview">
      <dl>
        <div>
          <dt>Leave</dt>
          <dd>
            {String(payload.leave_type ?? "")} · {String(payload.start_date ?? "")} to {String(payload.end_date ?? "")} ·{" "}
            {String(payload.days ?? "")} day(s)
          </dd>
        </div>
        <div>
          <dt>Reason</dt>
          <dd>{String(payload.reason ?? "")}</dd>
        </div>
        {payload.medical_certificate ? (
          <div>
            <dt>Certificate</dt>
            <dd>{String(payload.medical_certificate)}</dd>
          </div>
        ) : null}
        {balance ? (
          <div>
            <dt>Balance</dt>
            <dd>
              {String(balance.remaining_before ?? "")} remaining before, {String(balance.remaining_after ?? "")} after
              reservation
            </dd>
          </div>
        ) : null}
      </dl>
      {notes.length > 0 ? (
        <div>
          <strong>Validation</strong>
          <ul>
            {notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        </div>
      ) : null}
      <div>
        <strong>Policy passages</strong>
        {passages.length === 0 ? <p className="muted">No policy passage was retrieved for this request.</p> : null}
        {passages.map((passage) => {
          const item = asRecord(passage);
          if (!item) {
            return null;
          }
          return (
            <article key={`${String(item.document_name)}-${String(item.section)}`}>
              <p>
                {String(item.document_name ?? "")}
                {item.section ? ` · ${String(item.section)}` : ""}
                {typeof item.page_number === "number" && item.page_number >= 0 ? ` · page ${item.page_number}` : ""}
              </p>
              {item.content ? <p className="passage">{String(item.content)}</p> : null}
            </article>
          );
        })}
      </div>
      <div>
        <strong>Manager email draft</strong>
        <p className="muted">Saved as a draft after confirmation. It is not sent.</p>
        <p>
          To {String(payload.manager_name ?? "")} &lt;{String(payload.manager_email ?? "")}&gt;
        </p>
        <p>{String(payload.email_subject ?? "")}</p>
        <pre>{String(payload.email_body ?? "")}</pre>
      </div>
    </div>
  );
}

export function ChatPanel() {
  const { employee } = useAuth();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [actions, setActions] = useState<PendingAction[]>([]);
  const [balances, setBalances] = useState<LeaveBalance[]>([]);
  const [busy, setBusy] = useState<"send" | "decide" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function loadEmployeeData() {
    const [pending, leave] = await Promise.all([
      apiRequest<PendingAction[]>("/api/actions/pending"),
      apiRequest<LeaveBalance[]>("/api/me/leave-balances"),
    ]);
    setActions(pending);
    setBalances(leave);
  }

  useEffect(() => {
    let cancelled = false;
    setMessages([]);
    setDraft("");
    setConversationId(null);
    setNotice(null);
    setError(null);
    setActions([]);
    setBalances([]);
    if (!employee) {
      return;
    }
    Promise.all([
      apiRequest<PendingAction[]>("/api/actions/pending"),
      apiRequest<LeaveBalance[]>("/api/me/leave-balances"),
    ])
      .then(([pending, leave]) => {
        if (!cancelled) {
          setActions(pending);
          setBalances(leave);
        }
      })
      .catch((loadError: unknown) => {
        if (!cancelled) {
          setError(loadError instanceof ApiError ? loadError.message : "Employee data could not be loaded.");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [employee?.id]);

  async function send(event: FormEvent) {
    event.preventDefault();
    const message = draft.trim();
    if (!message || busy) {
      return;
    }
    setBusy("send");
    setError(null);
    setNotice(null);
    setDraft("");
    setMessages((current) => [...current, { role: "user", content: message }]);
    try {
      const response = await apiRequest<ChatResponse>("/api/chat", {
        method: "POST",
        body: JSON.stringify({ message, conversation_id: conversationId }),
      });
      setConversationId(response.conversation_id);
      setMessages((current) => [
        ...current,
        {
          role: "assistant",
          content: response.answer,
          sources: response.sources ?? [],
          toolCalls: response.tool_calls ?? [],
        },
      ]);
      if (response.pending_action) {
        setActions((current) => [response.pending_action as PendingAction, ...current.filter((item) => item.id !== response.pending_action?.id)]);
      }
    } catch (sendError) {
      setError(sendError instanceof ApiError ? sendError.message : "The message could not be sent.");
    } finally {
      setBusy(null);
    }
  }

  async function decide(action: PendingAction, decision: "confirm" | "cancel") {
    setBusy("decide");
    setError(null);
    setNotice(null);
    try {
      if (decision === "confirm") {
        const response = await apiRequest<ConfirmResponse>(`/api/actions/${action.id}/confirm`, { method: "POST" });
        setNotice(response.result.message);
        await loadEmployeeData();
        window.dispatchEvent(new Event("nexus-requests-changed"));
      } else {
        await apiRequest<PendingAction>(`/api/actions/${action.id}/cancel`, { method: "POST" });
        setNotice("The action was cancelled.");
        setActions((current) => current.filter((item) => item.id !== action.id));
      }
    } catch (decisionError) {
      setError(decisionError instanceof ApiError ? decisionError.message : "The action could not be updated.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="chat" aria-label="Assistant">
      <p className="muted">Write actions stay here until you confirm or cancel them. Nothing is saved before that.</p>

      {balances.length > 0 ? (
        <div className="balances" aria-label="Leave balances">
          {balances.map((balance) => (
            <span key={`${balance.leave_type}-${balance.year}`}>
              {balance.leave_type} {balance.year}: {String(balance.remaining_days)} left
            </span>
          ))}
        </div>
      ) : null}

      {error ? (
        <p className="banner error" role="alert">
          {error}
        </p>
      ) : null}
      {notice ? <p className="result">{notice}</p> : null}

      <div className="chat-log">
        {messages.length === 0 && busy !== "send" ? (
          <p className="muted">Ask about a company policy, your leave balance, or a request you want to prepare.</p>
        ) : null}
        {messages.map((message, index) => (
          <div key={`${message.role}-${index}`} className={`bubble ${message.role}`}>
            <p>{message.content}</p>
            {message.sources && message.sources.length > 0 ? (
              <details className="trace">
                <summary>Retrieved passages ({message.sources.length})</summary>
                {message.sources.map((source) => (
                  <article key={`${source.document_name}-${source.section}-${source.page_number}`}>
                    <strong>
                      {source.document_name}
                      {source.section ? ` · ${source.section}` : ""}
                      {source.page_number != null && source.page_number >= 0 ? ` · page ${source.page_number}` : ""}
                    </strong>
                    {source.content ? <p className="passage">{source.content}</p> : null}
                  </article>
                ))}
              </details>
            ) : null}
            {message.toolCalls && message.toolCalls.length > 0 ? (
              <details className="trace">
                <summary>Tools called ({message.toolCalls.length})</summary>
                {message.toolCalls.map((call, toolIndex) => (
                  <article key={`${call.name}-${toolIndex}`}>
                    <strong>
                      {call.name === "search_knowledge_base" ? "Knowledge base" : "Database"} · {call.name}
                    </strong>{" "}
                    {call.status ? <Badge tone={statusTone(call.status)}>{call.status}</Badge> : null}
                    {call.created_at ? <p className="muted">{formatWhen(call.created_at)}</p> : null}
                    <p className="muted">Input</p>
                    <pre>{formatJson(call.arguments)}</pre>
                    <p className="muted">Output</p>
                    <pre>{formatJson(call.output ?? {})}</pre>
                  </article>
                ))}
              </details>
            ) : null}
          </div>
        ))}
        {busy === "send" ? <p className="bubble pending">The assistant is working…</p> : null}
      </div>

      {actions.map((action) => (
        <ConfirmationCard
          key={action.id}
          title={ACTION_LABELS[action.action_type] ?? action.action_type}
          summary={action.summary}
          confirmLabel="Confirm"
          busy={busy !== null}
          onConfirm={() => decide(action, "confirm")}
          onCancel={() => decide(action, "cancel")}
        >
          {action.action_type === "create_leave_request" ? (
            <LeavePreview payload={action.payload} />
          ) : (
            <dl>
              {Object.entries(action.payload)
                .filter(([key]) => key !== "employee_id")
                .map(([key, value]) => (
                  <div key={key}>
                    <dt>{key.replaceAll("_", " ")}</dt>
                    <dd>{typeof value === "string" || typeof value === "number" ? String(value) : formatJson(value)}</dd>
                  </div>
                ))}
            </dl>
          )}
          {action.expires_at ? <p className="muted">Expires {formatWhen(action.expires_at)}</p> : null}
        </ConfirmationCard>
      ))}

      <form className="chat-form" onSubmit={send}>
        <label className="stack-label">
          Message
          <TextArea value={draft} onChange={(event) => setDraft(event.target.value)} disabled={busy !== null} />
        </label>
        <Button type="submit" disabled={busy !== null || draft.trim().length === 0}>
          <Send size={16} /> Send
        </Button>
      </form>
    </section>
  );
}
