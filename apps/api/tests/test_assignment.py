import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy.orm.attributes import flag_modified

from app.core.accounts import SEED_PASSWORD
from app.db.models import Conversation, EmailDraft, LeaveRequest, PendingAction
from app.db.models.enums import ActivityStatus, LeaveStatus
from app.db.repositories import EmployeeRepository
from app.db.seed import JOINING_DATES, ensure_seed_passwords
from app.db.session import SessionLocal
from app.services.agent.tools import execute_tool
from app.services.knowledge.retrieval import RetrievedPassage
from tests.test_actions import _cleanup, _count, _day, _login, _prepare, _purge, _remaining, _status


@pytest.fixture
def passwords():
    with SessionLocal() as session:
        ensure_seed_passwords(session)
        session.commit()


@pytest.fixture(autouse=True)
def purge_rows():
    _purge()
    yield
    _purge()


def _read(email: str, name: str, arguments: dict):
    with SessionLocal() as session:
        employee = EmployeeRepository(session).get_by_email(email)
        assert employee is not None
        outcome = execute_tool(
            name,
            arguments,
            session=session,
            employee=employee,
            retriever=lambda _query: [],
        )
        session.commit()
        return outcome


def _attempt(email: str, arguments: dict, retriever=None):
    with SessionLocal() as session:
        employee = EmployeeRepository(session).get_by_email(email)
        assert employee is not None
        conversation = Conversation(id=uuid.uuid4(), employee_id=employee.id, title="phase8")
        session.add(conversation)
        session.flush()
        outcome = execute_tool(
            "create_leave_request",
            arguments,
            session=session,
            employee=employee,
            retriever=retriever or (lambda _query: []),
            conversation_id=conversation.id,
        )
        session.commit()
        return outcome, str(conversation.id)


def test_admin_collections_are_admin_only(client, passwords):
    missing = client.get("/api/admin/tickets")
    assert missing.status_code == 401

    employee = _login(client, "rohan.mehta@example.com")
    for path in ("/api/admin/tickets", "/api/admin/leave-requests", "/api/admin/activity", "/api/documents"):
        response = client.get(path, headers=employee)
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "forbidden"

    admin = _login(client, "ananya.sen@example.com")
    tickets = client.get("/api/admin/tickets", headers=admin)
    leaves = client.get("/api/admin/leave-requests", headers=admin)
    activity = client.get("/api/admin/activity", headers=admin)
    documents = client.get("/api/documents", headers=admin)
    assert tickets.status_code == 200
    assert leaves.status_code == 200
    assert activity.status_code == 200
    assert documents.status_code == 200
    assert isinstance(tickets.json(), list)
    assert isinstance(leaves.json(), list)
    assert isinstance(activity.json(), list)
    assert isinstance(documents.json(), list)


def test_employee_sees_only_their_requests(client, passwords):
    pending, conversation_id = _prepare(
        "rohan.mehta@example.com",
        "create_ticket",
        {
            "category": "HR",
            "priority": "low",
            "subject": "phase8 own ticket",
            "description": "phase8 own ticket description",
        },
    )
    rohan = _login(client, "rohan.mehta@example.com")
    created = client.post(f"/api/actions/{pending['id']}/confirm", headers=rohan)
    assert created.status_code == 200
    ticket_id = created.json()["result"]["id"]

    with SessionLocal() as session:
        rohan_employee = EmployeeRepository(session).get_by_email("rohan.mehta@example.com")
        rohan_id = str(rohan_employee.id)

    priya = _login(client, "priya.nair@example.com")
    hidden = client.get("/api/me/tickets", headers=priya, params={"employee_id": rohan_id})
    assert hidden.status_code == 200
    assert ticket_id not in {item["id"] for item in hidden.json()}

    visible = client.get("/api/me/tickets", headers=rohan, params={"employee_id": rohan_id})
    assert visible.status_code == 200
    match = next(item for item in visible.json() if item["id"] == ticket_id)
    assert match["description"] == "phase8 own ticket description"
    assert match["created_at"]
    assert match["employee_id"] == rohan_id
    _cleanup(conversation_id, ticket_id=ticket_id)


def test_profile_returns_manager_and_joining_date(passwords):
    rohan = _read("rohan.mehta@example.com", "get_employee_profile", {})
    assert rohan.status == ActivityStatus.SUCCESS
    assert rohan.output["employee_code"] == "EMP004"
    assert rohan.output["full_name"] == "Rohan Mehta"
    assert rohan.output["manager_name"] == "Vikram Das"
    assert rohan.output["manager_email"] == "vikram.das@example.com"
    assert rohan.output["joining_date"] == JOINING_DATES["EMP004"].isoformat()
    assert rohan.output["email"] == "rohan.mehta@example.com"

    rejected = _read("rohan.mehta@example.com", "get_employee_profile", {"employee_id": str(uuid.uuid4())})
    assert rejected.status == ActivityStatus.ERROR

    ananya = _read("ananya.sen@example.com", "get_employee_profile", {})
    assert ananya.output["manager_name"] is None
    assert ananya.output["manager_email"] is None
    assert ananya.output["joining_date"] == JOINING_DATES["EMP001"].isoformat()


def test_leave_policy_passage_comes_from_retrieval(passwords):
    passage = RetrievedPassage(
        document_id=str(uuid.uuid4()),
        document_name="Leave Policy",
        chunk_id=str(uuid.uuid4()),
        section="Leave Policy / Casual leave",
        page_number=2,
        upload_date="2026-12-05T00:00:00+00:00",
        content="Casual leave requires two working days of notice.",
        score=0.9,
        untrusted=True,
    )
    outcome, conversation_id = _attempt(
        "priya.nair@example.com",
        {
            "leave_type": "casual",
            "start_date": _day(12),
            "end_date": _day(12),
            "reason": "phase8 policy",
        },
        retriever=lambda _query: [passage],
    )
    assert outcome.status == ActivityStatus.SUCCESS
    stored = outcome.output["pending_action"]["payload"]["policy_passages"][0]
    assert stored["document_name"] == "Leave Policy"
    assert stored["section"] == "Leave Policy / Casual leave"
    assert stored["page_number"] == 2
    assert stored["content"] == passage.content
    assert "Vikram" not in outcome.output["pending_action"]["payload"]["email_body"]
    assert "Meera Iyer" in outcome.output["pending_action"]["payload"]["email_body"]
    _cleanup(conversation_id)


def test_past_date_certificate_probation_and_missing_joining_date(passwords):
    email = "priya.nair@example.com"
    before = _count(LeaveRequest, email)
    yesterday = (datetime.now(UTC).date() - timedelta(days=1)).isoformat()
    past, past_conversation = _attempt(
        email,
        {
            "leave_type": "casual",
            "start_date": yesterday,
            "end_date": yesterday,
            "reason": "phase8 past",
        },
    )
    assert past.status == ActivityStatus.ERROR
    assert past.output["code"] == "past_date"
    _cleanup(past_conversation)

    missing, missing_conversation = _attempt(
        email,
        {
            "leave_type": "sick",
            "start_date": _day(12),
            "end_date": _day(14),
            "reason": "phase8 certificate",
        },
    )
    assert missing.status == ActivityStatus.ERROR
    assert missing.output["code"] == "certificate_required"
    _cleanup(missing_conversation)
    assert _count(LeaveRequest, email) == before

    earned, earned_conversation = _attempt(
        "sana.iqbal@example.com",
        {
            "leave_type": "earned",
            "start_date": _day(10),
            "end_date": _day(10),
            "reason": "phase8 probation",
        },
    )
    assert earned.status == ActivityStatus.ERROR
    assert earned.output["code"] == "probation_restriction"
    _cleanup(earned_conversation)

    casual, casual_conversation = _attempt(
        "sana.iqbal@example.com",
        {
            "leave_type": "casual",
            "start_date": _day(10),
            "end_date": _day(10),
            "reason": "phase8 probation casual",
        },
    )
    assert casual.status == ActivityStatus.SUCCESS
    _cleanup(casual_conversation)

    with SessionLocal() as session:
        employee = EmployeeRepository(session).get_by_email("sana.iqbal@example.com")
        original = employee.joining_date
        employee.joining_date = None
        session.commit()
        employee_id = employee.id
    try:
        blocked, blocked_conversation = _attempt(
            "sana.iqbal@example.com",
            {
                "leave_type": "earned",
                "start_date": _day(10),
                "end_date": _day(10),
                "reason": "phase8 missing joining",
            },
        )
        assert blocked.status == ActivityStatus.ERROR
        assert blocked.output["code"] == "joining_date_required"
        _cleanup(blocked_conversation)
    finally:
        with SessionLocal() as session:
            employee = EmployeeRepository(session).get(employee_id)
            employee.joining_date = original
            session.commit()

    no_manager, no_manager_conversation = _attempt(
        "ananya.sen@example.com",
        {
            "leave_type": "casual",
            "start_date": _day(10),
            "end_date": _day(10),
            "reason": "phase8 no manager",
        },
    )
    assert no_manager.status == ActivityStatus.ERROR
    assert no_manager.output["code"] == "manager_unavailable"
    _cleanup(no_manager_conversation)


def test_manager_rejection_restores_balance_once_and_failure_rolls_back(client, passwords):
    email = "priya.nair@example.com"
    before = _remaining(email, "sick")
    pending, conversation_id = _prepare(
        email,
        "create_leave_request",
        {
            "leave_type": "sick",
            "start_date": _day(12),
            "end_date": _day(14),
            "reason": "phase8 sick reserve",
            "medical_certificate": "Clinic note 2026-12-05",
        },
    )
    priya = _login(client, email)
    confirmed = client.post(f"/api/actions/{pending['id']}/confirm", headers=priya)
    assert confirmed.status_code == 200
    body = confirmed.json()
    leave_id = body["result"]["id"]
    assert _remaining(email, "sick") == before - Decimal("3")
    again = client.post(f"/api/actions/{pending['id']}/confirm", headers=priya)
    assert again.status_code == 409
    assert _remaining(email, "sick") == before - Decimal("3")

    rohan = _login(client, "rohan.mehta@example.com")
    hidden = client.post(f"/api/leave-requests/{leave_id}/reject", headers=rohan)
    assert hidden.status_code == 404
    assert _remaining(email, "sick") == before - Decimal("3")

    meera = _login(client, "meera.iyer@example.com")
    rejected = client.post(f"/api/leave-requests/{leave_id}/reject", headers=meera)
    assert rejected.status_code == 200
    assert rejected.json()["balance_restored"] is True
    assert rejected.json()["status"] == "rejected"
    assert _remaining(email, "sick") == before
    with SessionLocal() as session:
        request = session.get(LeaveRequest, uuid.UUID(leave_id))
        draft = session.get(EmailDraft, uuid.UUID(body["result"]["email_draft_id"]))
        assert request.status == LeaveStatus.REJECTED
        assert request.balance_adjusted is False
        assert draft is not None
        assert draft.status.value == "draft"
        assert draft.to_email == "meera.iyer@example.com"
    second = client.post(f"/api/leave-requests/{leave_id}/reject", headers=meera)
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "leave_already_decided"
    assert _remaining(email, "sick") == before
    _cleanup(conversation_id, leave_id=leave_id)

    rohan_email = "rohan.mehta@example.com"
    casual_before = _remaining(rohan_email)
    leaves_before = _count(LeaveRequest, rohan_email)
    drafts_before = _count(EmailDraft, rohan_email)
    prepared, prepared_conversation = _prepare(
        rohan_email,
        "create_leave_request",
        {
            "leave_type": "casual",
            "start_date": _day(15),
            "end_date": _day(15),
            "reason": "phase8 rollback",
        },
    )
    with SessionLocal() as session:
        employee = EmployeeRepository(session).get_by_email(rohan_email)
        manager_id = employee.manager_id
        employee.manager_id = None
        session.commit()
    try:
        failed = client.post(
            f"/api/actions/{prepared['id']}/confirm",
            headers=_login(client, rohan_email),
        )
        assert failed.status_code == 422
        assert failed.json()["error"]["code"] == "manager_unavailable"
        assert _status(prepared["id"]) == "failed"
        assert _count(LeaveRequest, rohan_email) == leaves_before
        assert _count(EmailDraft, rohan_email) == drafts_before
        assert _remaining(rohan_email) == casual_before
    finally:
        with SessionLocal() as session:
            employee = EmployeeRepository(session).get_by_email(rohan_email)
            employee.manager_id = manager_id
            session.commit()
    _cleanup(prepared_conversation)


def test_certificate_removed_before_confirm_does_not_reserve_balance(client, passwords):
    email = "priya.nair@example.com"
    before = _remaining(email, "sick")
    before_leaves = _count(LeaveRequest, email)
    pending, conversation_id = _prepare(
        email,
        "create_leave_request",
        {
            "leave_type": "sick",
            "start_date": _day(12),
            "end_date": _day(14),
            "reason": "phase8 strip certificate",
            "medical_certificate": "Clinic note",
        },
    )
    with SessionLocal() as session:
        action = session.get(PendingAction, uuid.UUID(pending["id"]))
        payload = dict(action.payload)
        payload.pop("medical_certificate", None)
        action.payload = payload
        flag_modified(action, "payload")
        session.commit()
    response = client.post(f"/api/actions/{pending['id']}/confirm", headers=_login(client, email))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "certificate_required"
    assert _status(pending["id"]) == "failed"
    assert _remaining(email, "sick") == before
    assert _count(LeaveRequest, email) == before_leaves
    _cleanup(conversation_id)


def test_login_still_uses_the_seed_password(client, passwords):
    response = client.post(
        "/api/auth/login",
        json={"email": "rohan.mehta@example.com", "password": SEED_PASSWORD},
    )
    assert response.status_code == 200
