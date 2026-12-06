import inspect
import threading
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.orm.attributes import flag_modified

from app.api.routes.chat import get_llm, get_retriever
from app.core.accounts import SEED_PASSWORD
from app.core.errors import AppError
from app.db.models import AgentActivityLog, Conversation, EmailDraft, LeaveRequest, PendingAction, Ticket
from app.db.models.enums import ActivityStatus, LeaveStatus
from app.db.repositories import EmployeeRepository, LeaveRepository
from app.db.seed import ensure_seed_passwords
from app.db.session import SessionLocal
from app.main import app
from app.services.actions import confirm_action
from app.services.agent.tools import execute_tool
from app.services.llm.types import LLMResult, ToolCallRequest
from tests.test_chat import ScriptedLLM


@pytest.fixture
def passwords():
    with SessionLocal() as session:
        ensure_seed_passwords(session)
        session.commit()


@pytest.fixture
def scripted(passwords):
    def install(llm: ScriptedLLM):
        app.dependency_overrides[get_llm] = lambda: llm
        app.dependency_overrides[get_retriever] = lambda: (lambda _query: [])
        return llm

    yield install
    app.dependency_overrides.pop(get_llm, None)
    app.dependency_overrides.pop(get_retriever, None)


@pytest.fixture(autouse=True)
def purge_phase6_rows():
    _purge()
    yield
    _purge()


def _login(client, email: str) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"email": email, "password": SEED_PASSWORD})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _release_leave(session, request: LeaveRequest) -> None:
    from app.services.actions import restore_leave_balance

    if request.balance_adjusted:
        restore_leave_balance(session, request)
    session.execute(delete(EmailDraft).where(EmailDraft.related_leave_request_id == request.id))
    session.delete(request)


def _purge() -> None:
    with SessionLocal() as session:
        for pattern in ("phase6%", "phase8%"):
            for request in session.scalars(select(LeaveRequest).where(LeaveRequest.reason.like(pattern))):
                _release_leave(session, request)
        session.execute(delete(Ticket).where(Ticket.subject.like("phase6%")))
        session.execute(delete(Ticket).where(Ticket.subject.like("phase8%")))
        session.execute(delete(EmailDraft).where(EmailDraft.subject.like("phase6%")))
        session.execute(delete(EmailDraft).where(EmailDraft.subject.like("phase8%")))
        session.execute(delete(PendingAction).where(PendingAction.summary.like("%phase6%")))
        session.execute(delete(PendingAction).where(PendingAction.summary.like("%phase8%")))
        conversations = list(
            session.scalars(select(Conversation).where(Conversation.title.in_(["phase6", "phase8"])))
        )
        for conversation in conversations:
            session.execute(delete(AgentActivityLog).where(AgentActivityLog.conversation_id == conversation.id))
            session.execute(delete(PendingAction).where(PendingAction.conversation_id == conversation.id))
            session.delete(conversation)
        session.commit()


def _cleanup(conversation_id: str, *, leave_id: str | None = None, ticket_id: str | None = None, draft_id: str | None = None) -> None:
    with SessionLocal() as session:
        if leave_id:
            request = session.get(LeaveRequest, uuid.UUID(leave_id))
            if request is not None:
                _release_leave(session, request)
        if ticket_id:
            session.execute(delete(Ticket).where(Ticket.id == uuid.UUID(ticket_id)))
        if draft_id:
            session.execute(delete(EmailDraft).where(EmailDraft.id == uuid.UUID(draft_id)))
        cid = uuid.UUID(conversation_id)
        session.execute(delete(AgentActivityLog).where(AgentActivityLog.conversation_id == cid))
        session.execute(delete(PendingAction).where(PendingAction.conversation_id == cid))
        conversation = session.get(Conversation, cid)
        if conversation is not None:
            session.delete(conversation)
        session.commit()


def _count(model, email: str) -> int:
    with SessionLocal() as session:
        employee = EmployeeRepository(session).get_by_email(email)
        assert employee is not None
        return session.scalar(select(func.count()).select_from(model).where(model.employee_id == employee.id))


def _remaining(email: str, leave_type: str = "casual"):
    with SessionLocal() as session:
        employee = EmployeeRepository(session).get_by_email(email)
        assert employee is not None
        row = next(
            item
            for item in LeaveRepository(session).list_balances(employee.id, 2026)
            if item.leave_type.value == leave_type
        )
        return row.remaining_days


def _day(offset: int):
    return (datetime.now(UTC).date() + timedelta(days=offset)).isoformat()


def _prepare(email: str, tool: str, arguments: dict) -> tuple[dict, str]:
    with SessionLocal() as session:
        employee = EmployeeRepository(session).get_by_email(email)
        assert employee is not None
        conversation = Conversation(id=uuid.uuid4(), employee_id=employee.id, title="phase6")
        session.add(conversation)
        session.flush()
        outcome = execute_tool(
            tool,
            arguments,
            session=session,
            employee=employee,
            retriever=lambda _query: [],
            conversation_id=conversation.id,
        )
        session.commit()
        assert outcome.status == ActivityStatus.SUCCESS
        return outcome.output["pending_action"], str(conversation.id)


def _status(action_id: str) -> str:
    with SessionLocal() as session:
        action = session.get(PendingAction, uuid.UUID(action_id))
        assert action is not None
        return action.status.value


def test_write_tools_prepare_pending_actions_without_saving(client, scripted):
    before = {
        "leave": _count(LeaveRequest, "rohan.mehta@example.com"),
        "ticket": _count(Ticket, "rohan.mehta@example.com"),
        "draft": _count(EmailDraft, "rohan.mehta@example.com"),
    }
    headers = _login(client, "rohan.mehta@example.com")
    requests = [
        (
            "create_leave_request",
            f'{{"leave_type":"casual","start_date":"{_day(8)}","end_date":"{_day(8)}","reason":"phase6 chat leave"}}',
            "create_leave_request",
        ),
        (
            "create_ticket",
            '{"category":"IT","priority":"low","subject":"phase6 chat ticket","description":"Laptop dock"}',
            "create_ticket",
        ),
        (
            "draft_email",
            '{"to_email":"hr@example.com","subject":"phase6 chat draft","body":"Please review this draft."}',
            "draft_email",
        ),
    ]
    for tool_name, arguments, action_type in requests:
        scripted(
            ScriptedLLM(
                [
                    LLMResult(content=None, tool_calls=[ToolCallRequest("call-1", tool_name, arguments)]),
                    LLMResult(content="Please confirm this in the app.", tool_calls=[]),
                ]
            )
        )
        response = client.post("/api/chat", json={"message": f"Prepare {tool_name}."}, headers=headers)
        assert response.status_code == 200
        body = response.json()
        pending = body["pending_action"]
        assert pending["action_type"] == action_type
        assert pending["status"] == "awaiting_confirmation"
        assert pending["id"]
        assert "If you confirm" in pending["summary"]
        assert pending["expires_at"]
        assert "employee_id" not in pending["payload"]
        _cleanup(body["conversation_id"])

    assert _count(LeaveRequest, "rohan.mehta@example.com") == before["leave"]
    assert _count(Ticket, "rohan.mehta@example.com") == before["ticket"]
    assert _count(EmailDraft, "rohan.mehta@example.com") == before["draft"]


def test_chat_message_does_not_confirm(client, scripted):
    before = _count(LeaveRequest, "rohan.mehta@example.com")
    headers = _login(client, "rohan.mehta@example.com")
    scripted(
        ScriptedLLM(
            [
                LLMResult(
                    content=None,
                    tool_calls=[
                        ToolCallRequest(
                            "call-1",
                            "create_leave_request",
                            f'{{"leave_type":"casual","start_date":"{_day(9)}","end_date":"{_day(9)}","reason":"phase6 followup"}}',
                        )
                    ],
                ),
                LLMResult(content="Waiting for you to confirm.", tool_calls=[]),
            ]
        )
    )
    created = client.post("/api/chat", json={"message": "Request casual leave."}, headers=headers)
    body = created.json()
    scripted(ScriptedLLM([LLMResult(content="Confirmed and saved.", tool_calls=[])]))
    follow = client.post(
        "/api/chat",
        json={"message": "Yes, confirm that leave request.", "conversation_id": body["conversation_id"]},
        headers=headers,
    )
    assert follow.status_code == 200
    assert follow.json()["pending_action"] is None
    assert _status(body["pending_action"]["id"]) == "awaiting_confirmation"
    assert _count(LeaveRequest, "rohan.mehta@example.com") == before
    _cleanup(body["conversation_id"])


def test_confirm_leave_request_saves_once(client, passwords):
    email = "rohan.mehta@example.com"
    before_remaining = _remaining(email)
    before = _count(LeaveRequest, email)
    pending, conversation_id = _prepare(
        email,
        "create_leave_request",
        {
            "leave_type": "casual",
            "start_date": _day(10),
            "end_date": _day(10),
            "reason": "phase6 leave",
        },
    )
    with SessionLocal() as session:
        action = session.get(PendingAction, uuid.UUID(pending["id"]))
        action.payload = {
            **action.payload,
            "employee_id": "00000000-0000-0000-0000-000000000099",
            "manager_email": "fake@example.com",
        }
        flag_modified(action, "payload")
        session.commit()
    headers = _login(client, email)
    listed = client.get("/api/actions/pending", headers=headers)
    assert listed.status_code == 200
    assert pending["id"] in {item["id"] for item in listed.json()}

    confirmed = client.post(f"/api/actions/{pending['id']}/confirm", headers=headers)
    assert confirmed.status_code == 200
    body = confirmed.json()
    assert body["action"]["status"] == "confirmed"
    assert "pending manager approval" in body["result"]["message"]
    assert "was not sent" in body["result"]["message"]
    assert _remaining(email) == before_remaining - Decimal("1")

    with SessionLocal() as session:
        employee = EmployeeRepository(session).get_by_email(email)
        request = session.get(LeaveRequest, uuid.UUID(body["result"]["id"]))
        draft = session.get(EmailDraft, uuid.UUID(body["result"]["email_draft_id"]))
        assert request is not None
        assert request.employee_id == employee.id
        assert request.status == LeaveStatus.PENDING
        assert request.balance_adjusted is True
        assert str(request.employee_id) != "00000000-0000-0000-0000-000000000099"
        assert draft is not None
        assert draft.to_email == "vikram.das@example.com"
        assert draft.status.value == "draft"
        assert "Rohan Mehta" in draft.body
        assert draft.related_leave_request_id == request.id

    again = client.post(f"/api/actions/{pending['id']}/confirm", headers=headers)
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "action_already_confirmed"
    assert _count(LeaveRequest, email) == before + 1
    _cleanup(conversation_id, leave_id=body["result"]["id"])


def test_confirm_ticket(client, passwords):
    pending, conversation_id = _prepare(
        "priya.nair@example.com",
        "create_ticket",
        {
            "category": "IT",
            "priority": "high",
            "subject": "phase6 ticket",
            "description": "The VPN client will not start.",
        },
    )
    headers = _login(client, "priya.nair@example.com")
    response = client.post(f"/api/actions/{pending['id']}/confirm", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["result"]["kind"] == "ticket"
    with SessionLocal() as session:
        ticket = session.get(Ticket, uuid.UUID(body["result"]["id"]))
        employee = EmployeeRepository(session).get_by_email("priya.nair@example.com")
        assert ticket is not None
        assert ticket.employee_id == employee.id
        assert ticket.status.value == "open"
        assert ticket.subject == "phase6 ticket"
    _cleanup(conversation_id, ticket_id=body["result"]["id"])


def test_confirm_email_draft_does_not_send(client, passwords):
    source = inspect.getsource(__import__("app.services.actions", fromlist=["actions"]))
    assert "smtp" not in source.lower()
    assert "sendmail" not in source.lower()
    pending, conversation_id = _prepare(
        "sana.iqbal@example.com",
        "draft_email",
        {
            "to_email": "manager@example.com",
            "subject": "phase6 draft",
            "body": "This is only a draft.",
        },
    )
    headers = _login(client, "sana.iqbal@example.com")
    response = client.post(f"/api/actions/{pending['id']}/confirm", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["result"]["kind"] == "email_draft"
    assert "not sent" in body["result"]["message"]
    with SessionLocal() as session:
        draft = session.get(EmailDraft, uuid.UUID(body["result"]["id"]))
        assert draft is not None
        assert draft.status.value == "draft"
        assert draft.to_email == "manager@example.com"
    _cleanup(conversation_id, draft_id=body["result"]["id"])


def test_employee_can_cancel(client, passwords):
    email = "rohan.mehta@example.com"
    before = _count(LeaveRequest, email)
    before_drafts = _count(EmailDraft, email)
    before_remaining = _remaining(email)
    pending, conversation_id = _prepare(
        "rohan.mehta@example.com",
        "create_leave_request",
        {
            "leave_type": "sick",
            "start_date": _day(11),
            "end_date": _day(11),
            "reason": "phase6 cancel",
        },
    )
    headers = _login(client, "rohan.mehta@example.com")
    response = client.post(f"/api/actions/{pending['id']}/cancel", headers=headers)
    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    confirm = client.post(f"/api/actions/{pending['id']}/confirm", headers=headers)
    assert confirm.status_code == 409
    assert confirm.json()["error"]["code"] == "action_cancelled"
    assert _count(LeaveRequest, email) == before
    assert _count(EmailDraft, email) == before_drafts
    assert _remaining(email) == before_remaining
    _cleanup(conversation_id)


def test_expired_action_is_rejected(client, passwords):
    before = _count(Ticket, "rohan.mehta@example.com")
    pending, conversation_id = _prepare(
        "rohan.mehta@example.com",
        "create_ticket",
        {
            "category": "HR",
            "priority": "low",
            "subject": "phase6 expired",
            "description": "Too late.",
        },
    )
    with SessionLocal() as session:
        action = session.get(PendingAction, uuid.UUID(pending["id"]))
        action.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        session.commit()
    headers = _login(client, "rohan.mehta@example.com")
    response = client.post(f"/api/actions/{pending['id']}/confirm", headers=headers)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "action_expired"
    assert _status(pending["id"]) == "expired"
    assert _count(Ticket, "rohan.mehta@example.com") == before
    _cleanup(conversation_id)


def test_concurrent_confirmation_saves_one_ticket(passwords):
    pending, conversation_id = _prepare(
        "priya.nair@example.com",
        "create_ticket",
        {
            "category": "Operations",
            "priority": "medium",
            "subject": "phase6 race",
            "description": "Confirm this once.",
        },
    )
    with SessionLocal() as session:
        employee = EmployeeRepository(session).get_by_email("priya.nair@example.com")
        employee_id = employee.id
    barrier = threading.Barrier(2)
    results: list[str] = []

    def worker() -> None:
        barrier.wait(timeout=5)
        with SessionLocal() as session:
            employee = EmployeeRepository(session).get(employee_id)
            try:
                confirm_action(session, employee, uuid.UUID(pending["id"]))
                results.append("confirmed")
            except AppError as exc:
                results.append(exc.code)

    threads = [threading.Thread(target=worker), threading.Thread(target=worker)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(15)

    assert sorted(results) == ["action_already_confirmed", "confirmed"]
    assert _status(pending["id"]) == "confirmed"
    with SessionLocal() as session:
        tickets = list(session.scalars(select(Ticket).where(Ticket.subject == "phase6 race")))
        assert len(tickets) == 1
        ticket_id = str(tickets[0].id)
    _cleanup(conversation_id, ticket_id=ticket_id)


def test_other_employees_cannot_use_the_action(client, passwords):
    pending, conversation_id = _prepare(
        "rohan.mehta@example.com",
        "create_ticket",
        {
            "category": "IT",
            "priority": "low",
            "subject": "phase6 private",
            "description": "Only Rohan can confirm this.",
        },
    )
    for email in ("priya.nair@example.com", "ananya.sen@example.com"):
        headers = _login(client, email)
        listed = client.get("/api/actions/pending", headers=headers)
        assert pending["id"] not in {item["id"] for item in listed.json()}
        confirm = client.post(f"/api/actions/{pending['id']}/confirm", headers=headers)
        cancel = client.post(f"/api/actions/{pending['id']}/cancel", headers=headers)
        assert confirm.status_code == 404
        assert cancel.status_code == 404
        assert confirm.json()["error"]["code"] == "action_not_found"
    assert _status(pending["id"]) == "awaiting_confirmation"
    _cleanup(conversation_id)


def test_missing_jwt_is_rejected(client):
    action_id = uuid.uuid4()
    for path in (f"/api/actions/{action_id}/confirm", f"/api/actions/{action_id}/cancel", "/api/actions/pending"):
        response = client.post(path) if path != "/api/actions/pending" else client.get(path)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "not_authenticated"


def test_invalid_payload_is_rejected(client, passwords):
    pending, conversation_id = _prepare(
        "rohan.mehta@example.com",
        "create_leave_request",
        {
            "leave_type": "casual",
            "start_date": _day(12),
            "end_date": _day(12),
            "reason": "phase6 invalid",
        },
    )
    with SessionLocal() as session:
        action = session.get(PendingAction, uuid.UUID(pending["id"]))
        action.payload = {"leave_type": "casual", "start_date": _day(14), "end_date": _day(12), "reason": "phase6 invalid"}
        flag_modified(action, "payload")
        session.commit()
    before = _count(LeaveRequest, "rohan.mehta@example.com")
    headers = _login(client, "rohan.mehta@example.com")
    response = client.post(f"/api/actions/{pending['id']}/confirm", headers=headers)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_action_payload"
    assert _status(pending["id"]) == "failed"
    assert _count(LeaveRequest, "rohan.mehta@example.com") == before
    _cleanup(conversation_id)


def test_leave_balance_notice_and_overlap(client, passwords):
    email = "rohan.mehta@example.com"
    headers = _login(client, email)
    before_remaining = _remaining(email)
    start = datetime.now(UTC).date() + timedelta(days=16)
    end = start + timedelta(days=int(before_remaining) + 1)
    with SessionLocal() as session:
        employee = EmployeeRepository(session).get_by_email(email)
        conversation = Conversation(id=uuid.uuid4(), employee_id=employee.id, title="phase6")
        session.add(conversation)
        session.flush()
        outcome = execute_tool(
            "create_leave_request",
            {
                "leave_type": "casual",
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
                "reason": "phase6 balance",
            },
            session=session,
            employee=employee,
            retriever=lambda _query: [],
            conversation_id=conversation.id,
        )
        session.commit()
        conversation_id = str(conversation.id)
    assert outcome.status == ActivityStatus.ERROR
    assert outcome.output["code"] == "insufficient_balance"
    assert _remaining(email) == before_remaining
    _cleanup(conversation_id)

    pending, conversation_id = _prepare(
        email,
        "create_leave_request",
        {
            "leave_type": "casual",
            "start_date": start.isoformat(),
            "end_date": start.isoformat(),
            "reason": "phase6 balance confirm",
        },
    )
    with SessionLocal() as session:
        action = session.get(PendingAction, uuid.UUID(pending["id"]))
        action.payload = {**action.payload, "end_date": end.isoformat()}
        flag_modified(action, "payload")
        session.commit()
    balance = client.post(f"/api/actions/{pending['id']}/confirm", headers=headers)
    assert balance.status_code == 422
    assert balance.json()["error"]["code"] == "insufficient_balance"
    assert _status(pending["id"]) == "failed"
    assert _remaining(email) == before_remaining
    _cleanup(conversation_id)

    with SessionLocal() as session:
        employee = EmployeeRepository(session).get_by_email(email)
        conversation = Conversation(id=uuid.uuid4(), employee_id=employee.id, title="phase6")
        session.add(conversation)
        session.flush()
        outcome = execute_tool(
            "create_leave_request",
            {
                "leave_type": "casual",
                "start_date": _day(1),
                "end_date": _day(1),
                "reason": "phase6 notice",
            },
            session=session,
            employee=employee,
            retriever=lambda _query: [],
            conversation_id=conversation.id,
        )
        session.commit()
        soon_conversation = str(conversation.id)
    assert outcome.status == ActivityStatus.ERROR
    assert outcome.output["code"] == "insufficient_notice"
    _cleanup(soon_conversation)

    day = _day(18)
    casual_before = _remaining(email, "casual")
    sick_before = _remaining(email, "sick")
    first, first_conversation = _prepare(
        email,
        "create_leave_request",
        {"leave_type": "casual", "start_date": day, "end_date": day, "reason": "phase6 overlap first"},
    )
    second, second_conversation = _prepare(
        email,
        "create_leave_request",
        {"leave_type": "sick", "start_date": day, "end_date": day, "reason": "phase6 overlap second"},
    )
    saved = client.post(f"/api/actions/{first['id']}/confirm", headers=headers)
    assert saved.status_code == 200
    overlap = client.post(f"/api/actions/{second['id']}/confirm", headers=headers)
    assert overlap.status_code == 409
    assert overlap.json()["error"]["code"] == "leave_overlap"
    assert _status(second["id"]) == "failed"
    assert _remaining(email, "casual") == casual_before - Decimal("1")
    assert _remaining(email, "sick") == sick_before
    _cleanup(first_conversation, leave_id=saved.json()["result"]["id"])
    _cleanup(second_conversation)
    assert _remaining(email, "casual") == casual_before


def test_read_only_tools_do_not_prepare_actions(passwords):
    before = _count(LeaveRequest, "priya.nair@example.com")
    with SessionLocal() as session:
        employee = EmployeeRepository(session).get_by_email("priya.nair@example.com")
        outcome = execute_tool(
            "get_leave_balance",
            {},
            session=session,
            employee=employee,
            retriever=lambda _query: [],
        )
        assert outcome.status == ActivityStatus.SUCCESS
        assert "pending_action" not in outcome.output
        assert any(row["leave_type"] == "casual" for row in outcome.output["balances"])
    assert _count(LeaveRequest, "priya.nair@example.com") == before


def test_unknown_action_is_not_found(client, passwords):
    headers = _login(client, "rohan.mehta@example.com")
    response = client.post(f"/api/actions/{uuid.uuid4()}/confirm", headers=headers)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "action_not_found"
