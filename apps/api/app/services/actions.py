import logging
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models import AgentActivityLog, EmailDraft, Employee, LeaveRequest, PendingAction, Ticket
from app.db.models.enums import (
    ActivityStatus,
    EmailDraftStatus,
    EmployeeRole,
    LeaveStatus,
    LeaveType,
    PendingActionStatus,
    PendingActionType,
    TicketStatus,
)
from app.db.repositories import (
    ActivityLogRepository,
    EmailDraftRepository,
    EmployeeRepository,
    LeaveRepository,
    PendingActionRepository,
    TicketRepository,
)
from app.services.agent.tools import EmailArgs, LeaveRequestArgs, TicketArgs

logger = logging.getLogger(__name__)

# Leave policy used by the sample documents: 90 days of probation, and earned leave
# does not accrue until it ends. Casual and sick leave are available from day one.
PROBATION_DAYS = 90
_LEAVE_FIELDS = ("leave_type", "start_date", "end_date", "reason", "medical_certificate")

def prepare_action(
    session: Session,
    employee: Employee,
    conversation_id: uuid.UUID | None,
    action_type: PendingActionType,
    payload: dict,
    summary: str,
) -> dict:
    """Store a validated action. The leave request, ticket, or draft is not created here."""
    action = PendingAction(
        id=uuid.uuid4(),
        employee_id=employee.id,
        conversation_id=conversation_id,
        action_type=action_type,
        payload=payload,
        status=PendingActionStatus.AWAITING_CONFIRMATION,
        summary=summary,
        expires_at=datetime.now(UTC) + timedelta(minutes=get_settings().pending_action_minutes),
    )
    PendingActionRepository(session).add(action)
    session.flush()
    _log(
        session,
        employee.id,
        conversation_id,
        "prepare_action",
        {"action_id": str(action.id), "action_type": action.action_type.value},
        {"status": action.status.value},
        ActivityStatus.SUCCESS,
    )
    return public_action(action)


def list_pending(session: Session, employee: Employee) -> list[dict]:
    repository = PendingActionRepository(session)
    actions = repository.list_for_employee(employee.id, PendingActionStatus.AWAITING_CONFIRMATION)
    visible = []
    changed = False
    for action in actions:
        if _is_expired(action):
            action.status = PendingActionStatus.EXPIRED
            changed = True
            _log(
                session,
                employee.id,
                action.conversation_id,
                "expire_action",
                {"action_id": str(action.id), "action_type": action.action_type.value},
                {"status": "expired"},
                ActivityStatus.REJECTED,
            )
            continue
        visible.append(public_action(action))
    if changed:
        session.commit()
    return visible


def confirm_action(session: Session, employee: Employee, action_id: uuid.UUID) -> dict:
    action = _locked(session, employee.id, action_id)
    _reject_unless_open(session, employee.id, action)
    try:
        result = _execute(session, employee, action)
        action.status = PendingActionStatus.CONFIRMED
        action.confirmed_at = datetime.now(UTC)
        _log(
            session,
            employee.id,
            action.conversation_id,
            "confirm_action",
            {"action_id": str(action.id), "action_type": action.action_type.value},
            result,
            ActivityStatus.SUCCESS,
        )
        session.commit()
    except AppError as exc:
        _fail(session, employee.id, action_id, exc.message)
        raise
    except IntegrityError:
        _fail(session, employee.id, action_id, "Those dates overlap an existing leave request.")
        raise AppError(409, "leave_overlap", "Those dates overlap an existing leave request.") from None
    session.refresh(action)
    return {"action": public_action(action), "result": result}


def cancel_action(session: Session, employee: Employee, action_id: uuid.UUID) -> dict:
    action = _locked(session, employee.id, action_id)
    _reject_unless_open(session, employee.id, action)
    action.status = PendingActionStatus.CANCELLED
    _log(
        session,
        employee.id,
        action.conversation_id,
        "cancel_action",
        {"action_id": str(action.id), "action_type": action.action_type.value},
        {"status": "cancelled"},
        ActivityStatus.SUCCESS,
    )
    session.commit()
    session.refresh(action)
    return public_action(action)


def public_action(action: PendingAction) -> dict:
    return {
        "id": str(action.id),
        "action_type": action.action_type.value,
        "status": action.status.value,
        "summary": action.summary,
        "payload": action.payload,
        "expires_at": action.expires_at.isoformat() if action.expires_at else None,
        "confirmed_at": action.confirmed_at.isoformat() if action.confirmed_at else None,
    }


def _locked(session: Session, employee_id: uuid.UUID, action_id: uuid.UUID) -> PendingAction:
    action = PendingActionRepository(session).lock_for_employee(action_id, employee_id)
    if action is None:
        raise AppError(404, "action_not_found", "Pending action not found.")
    return action


def _reject_unless_open(session: Session, employee_id: uuid.UUID, action: PendingAction) -> None:
    if _is_expired(action) and action.status == PendingActionStatus.AWAITING_CONFIRMATION:
        action.status = PendingActionStatus.EXPIRED
        _log(
            session,
            employee_id,
            action.conversation_id,
            "expire_action",
            {"action_id": str(action.id), "action_type": action.action_type.value},
            {"status": "expired"},
            ActivityStatus.REJECTED,
        )
        session.commit()
        raise AppError(409, "action_expired", "This action has expired. Ask for it again.")
    if action.status == PendingActionStatus.CONFIRMED:
        raise AppError(409, "action_already_confirmed", "This action was already confirmed.")
    if action.status == PendingActionStatus.CANCELLED:
        raise AppError(409, "action_cancelled", "This action was cancelled.")
    if action.status == PendingActionStatus.EXPIRED:
        raise AppError(409, "action_expired", "This action has expired. Ask for it again.")
    if action.status == PendingActionStatus.FAILED:
        raise AppError(409, "action_failed", "This action could not be completed.")
    if action.status != PendingActionStatus.AWAITING_CONFIRMATION:
        raise AppError(409, "action_not_pending", "This action is not waiting for confirmation.")


def _execute(session: Session, employee: Employee, action: PendingAction) -> dict:
    payload = dict(action.payload or {})
    payload.pop("employee_id", None)
    if action.action_type == PendingActionType.CREATE_LEAVE_REQUEST:
        return _confirm_leave(session, employee, payload)
    if action.action_type == PendingActionType.CREATE_TICKET:
        return _confirm_ticket(session, employee, payload)
    if action.action_type == PendingActionType.DRAFT_EMAIL:
        return _confirm_email(session, employee, payload)
    raise AppError(422, "invalid_action_payload", "This action type cannot be confirmed.")


def _confirm_leave(session: Session, employee: Employee, payload: dict) -> dict:
    args = _leave_args(payload)
    days = Decimal((args.end_date - args.start_date).days + 1)
    current = EmployeeRepository(session).get(employee.id) or employee
    _validate_leave(session, current, args, days)
    manager = _manager_for(session, current)
    balance = LeaveRepository(session).lock_balance(current.id, args.leave_type, args.start_date.year)
    if balance is None or balance.remaining_days < days:
        raise AppError(422, "insufficient_balance", "The leave balance does not cover those dates.")
    certificate = args.medical_certificate.strip() if args.medical_certificate else None
    request = LeaveRequest(
        id=uuid.uuid4(),
        employee_id=current.id,
        manager_id=manager.id,
        leave_type=args.leave_type,
        start_date=args.start_date,
        end_date=args.end_date,
        days=days,
        reason=args.reason,
        status=LeaveStatus.PENDING,
        medical_certificate=certificate or None,
        balance_adjusted=True,
    )
    LeaveRepository(session).add_request(request)
    balance.used_days = balance.used_days + days
    balance.remaining_days = balance.allocated_days - balance.used_days
    to_email, subject, body = _manager_notice(current, manager, args, days)
    draft = EmailDraft(
        id=uuid.uuid4(),
        employee_id=current.id,
        to_email=to_email,
        subject=subject,
        body=body,
        related_leave_request_id=request.id,
        status=EmailDraftStatus.DRAFT,
    )
    EmailDraftRepository(session).add(draft)
    session.flush()
    return {
        "kind": "leave_request",
        "id": str(request.id),
        "email_draft_id": str(draft.id),
        "message": (
            f"Leave request saved for {days} {args.leave_type.value} day(s). "
            "It is pending manager approval. "
            f"{days} day(s) were reserved from the leave balance. "
            f"A draft email to {manager.full_name} was saved and was not sent."
        ),
    }


def _confirm_ticket(session: Session, employee: Employee, payload: dict) -> dict:
    try:
        args = TicketArgs.model_validate(payload)
    except ValidationError as exc:
        raise AppError(422, "invalid_action_payload", "The ticket is no longer valid.") from exc
    ticket = Ticket(
        id=uuid.uuid4(),
        employee_id=employee.id,
        category=args.category,
        priority=args.priority,
        subject=args.subject,
        description=args.description,
        status=TicketStatus.OPEN,
    )
    TicketRepository(session).add(ticket)
    session.flush()
    return {
        "kind": "ticket",
        "id": str(ticket.id),
        "message": "Ticket created and left open. It is assigned to you.",
    }


def _confirm_email(session: Session, employee: Employee, payload: dict) -> dict:
    try:
        args = EmailArgs.model_validate(payload)
    except ValidationError as exc:
        raise AppError(422, "invalid_action_payload", "The email draft is no longer valid.") from exc
    draft = EmailDraft(
        id=uuid.uuid4(),
        employee_id=employee.id,
        to_email=args.to_email,
        subject=args.subject,
        body=args.body,
        status=EmailDraftStatus.DRAFT,
    )
    EmailDraftRepository(session).add(draft)
    session.flush()
    return {
        "kind": "email_draft",
        "id": str(draft.id),
        "message": "Email draft saved. It was not sent.",
    }


def build_leave_preview(session: Session, employee: Employee, args: LeaveRequestArgs, retriever) -> tuple[dict, str]:
    """Validate a leave request and build the confirmation payload. Nothing is saved."""
    days = Decimal((args.end_date - args.start_date).days + 1)
    current = EmployeeRepository(session).get(employee.id) or employee
    _validate_leave(session, current, args, days)
    manager = _manager_for(session, current)
    balances = LeaveRepository(session).list_balances(current.id, args.start_date.year)
    balance = next((row for row in balances if row.leave_type == args.leave_type), None)
    if balance is None or balance.remaining_days < days:
        raise AppError(422, "insufficient_balance", "The leave balance does not cover those dates.")
    to_email, subject, body = _manager_notice(current, manager, args, days)
    day_count = int(days)
    payload = {
        **args.model_dump(mode="json"),
        "days": day_count,
        "balance": {
            "leave_type": args.leave_type.value,
            "year": args.start_date.year,
            "remaining_before": format(balance.remaining_days, "f"),
            "remaining_after": format(balance.remaining_days - days, "f"),
        },
        "policy_passages": _policy_passages(retriever, args.leave_type.value),
        "validation": _validation_notes(args, day_count),
        "manager_name": manager.full_name,
        "manager_email": manager.email,
        "email_subject": subject,
        "email_body": body,
    }
    summary = (
        f"If you confirm, a {args.leave_type.value} leave request from {args.start_date.isoformat()} "
        f"to {args.end_date.isoformat()} ({day_count} day(s)) will be saved for manager approval, "
        f"{day_count} day(s) will be reserved from the balance, and a draft email to {manager.full_name} "
        "will be saved. Nothing is saved until you confirm. The email will not be sent."
    )
    return payload, summary


def reject_leave_request(session: Session, actor: Employee, request_id: uuid.UUID) -> dict:
    request = session.scalars(select(LeaveRequest).where(LeaveRequest.id == request_id).with_for_update()).first()
    if request is None or (actor.role != EmployeeRole.ADMIN and actor.id != request.manager_id):
        raise AppError(404, "leave_request_not_found", "Leave request not found.")
    if request.status != LeaveStatus.PENDING:
        raise AppError(409, "leave_already_decided", "This leave request is no longer pending.")
    restored = restore_leave_balance(session, request)
    request.status = LeaveStatus.REJECTED
    _log(
        session,
        actor.id,
        None,
        "reject_leave_request",
        {"leave_request_id": str(request.id)},
        {"status": request.status.value, "balance_restored": restored},
        ActivityStatus.SUCCESS,
    )
    session.commit()
    return {"id": request.id, "status": request.status, "balance_restored": restored}


def restore_leave_balance(session: Session, request: LeaveRequest) -> bool:
    """Put a reserved balance back exactly once.

    Confirmation reserves days by increasing used_days while the request stays
    pending. The assistant does not approve leave. Rejection restores those days
    only when balance_adjusted is still true, then clears the flag in the same
    transaction. A second rejection finds the flag clear and does not restore again.
    Cancelling before confirmation never reserves a balance.
    """
    if not request.balance_adjusted:
        return False
    balance = LeaveRepository(session).lock_balance(request.employee_id, request.leave_type, request.start_date.year)
    if balance is None:
        raise AppError(422, "balance_not_found", "The reserved leave balance could not be found.")
    balance.used_days = balance.used_days - request.days
    balance.remaining_days = balance.allocated_days - balance.used_days
    request.balance_adjusted = False
    return True


def _leave_args(payload: dict) -> LeaveRequestArgs:
    data = {key: payload[key] for key in _LEAVE_FIELDS if key in payload and payload[key] is not None}
    try:
        return LeaveRequestArgs.model_validate(data)
    except ValidationError as exc:
        raise AppError(422, "invalid_action_payload", "The leave request is no longer valid.") from exc


def _validate_leave(session: Session, employee: Employee, args: LeaveRequestArgs, days: Decimal) -> None:
    _check_dates(args.start_date, args.end_date)
    _check_notice(args.leave_type.value, args.start_date)
    _check_certificate(args.leave_type.value, days, args.medical_certificate)
    _check_probation(employee, args.leave_type.value, args.start_date)
    _check_overlap(session, employee.id, args.start_date, args.end_date)
    _check_balance(session, employee.id, args.leave_type.value, args.start_date.year, days)


def _manager_for(session: Session, employee: Employee) -> Employee:
    manager = EmployeeRepository(session).get(employee.manager_id) if employee.manager_id else None
    if manager is None or not (manager.email or "").strip():
        raise AppError(
            422,
            "manager_unavailable",
            "This employee has no manager email on record, so the notification draft cannot be prepared.",
        )
    return manager


def _manager_notice(employee: Employee, manager: Employee, args: LeaveRequestArgs, days: Decimal) -> tuple[str, str, str]:
    subject = f"Leave notification: {employee.full_name}"[:200]
    body = (
        f"Dear {manager.full_name},\n\n"
        f"{employee.full_name} has requested {days} day(s) of {args.leave_type.value} leave "
        f"from {args.start_date.isoformat()} to {args.end_date.isoformat()}.\n"
        f"Reason: {args.reason.strip()}\n\n"
        "Please review this request. This message is a draft and has not been sent.\n"
    )
    return manager.email, subject, body


def _policy_passages(retriever: Callable | None, leave_type: str) -> list[dict]:
    if retriever is None:
        return []
    try:
        passages = retriever(f"{leave_type} leave entitlement notice probation medical certificate") or []
    except Exception as exc:
        logger.warning("Leave policy retrieval failed: %s", type(exc).__name__)
        return []
    items = []
    for passage in list(passages)[:3]:
        content = getattr(passage, "content", None)
        name = getattr(passage, "document_name", None)
        if not content or not name:
            continue
        items.append(
            {
                "document_name": name,
                "section": getattr(passage, "section", None),
                "page_number": getattr(passage, "page_number", None),
                "content": str(content)[:800],
            }
        )
    return items


def _validation_notes(args: LeaveRequestArgs, days: int) -> list[str]:
    notes = [
        "The dates are not in the past.",
        "The date range is valid.",
        "The request does not overlap a pending or approved leave request.",
        f"The {args.leave_type.value} balance covers {days} day(s).",
    ]
    if args.leave_type == LeaveType.CASUAL:
        notes.append("Casual leave meets the 2 working day notice rule.")
    if args.leave_type == LeaveType.SICK and days > 2:
        notes.append("A medical certificate was provided for sick leave longer than two days.")
    if args.leave_type == LeaveType.EARNED:
        notes.append("The joining date is on record and the 90-day probation period has ended.")
    return notes


def _check_dates(start: date, end: date) -> None:
    today = datetime.now(UTC).date()
    if start < today or end < today:
        raise AppError(422, "past_date", "Leave cannot start or end in the past.")


def _check_certificate(leave_type: str, days: Decimal, certificate: str | None) -> None:
    if leave_type != LeaveType.SICK.value or days <= 2:
        return
    if certificate is None or not certificate.strip():
        raise AppError(
            422,
            "certificate_required",
            "Sick leave longer than two days needs a medical certificate before it can be confirmed.",
        )


def _check_probation(employee: Employee, leave_type: str, start: date) -> None:
    if leave_type != LeaveType.EARNED.value:
        return
    if employee.joining_date is None:
        raise AppError(
            422,
            "joining_date_required",
            "Earned leave cannot be requested because the joining date is not on record. Probation is not assumed to be complete.",
        )
    if start < employee.joining_date + timedelta(days=PROBATION_DAYS):
        raise AppError(
            422,
            "probation_restriction",
            "Earned leave is not available during the 90-day probation period.",
        )


def _check_notice(leave_type: str, start: date) -> None:
    if leave_type != "casual":
        return
    today = datetime.now(UTC).date()
    if _working_days_until(today, start) < 2:
        raise AppError(
            422,
            "insufficient_notice",
            "Casual leave must be requested at least 2 working days before it starts.",
        )


def _working_days_until(today: date, start: date) -> int:
    if start <= today:
        return 0
    cursor = today + timedelta(days=1)
    count = 0
    while cursor < start:
        if cursor.weekday() < 5:
            count += 1
        cursor += timedelta(days=1)
    return count


def _check_balance(session: Session, employee_id: uuid.UUID, leave_type: str, year: int, days: Decimal) -> None:
    balances = LeaveRepository(session).list_balances(employee_id, year)
    match = next((row for row in balances if row.leave_type.value == leave_type), None)
    if match is None or match.remaining_days < days:
        raise AppError(422, "insufficient_balance", "The leave balance does not cover those dates.")


def _check_overlap(session: Session, employee_id: uuid.UUID, start: date, end: date) -> None:
    for existing in LeaveRepository(session).list_requests(employee_id):
        if existing.status not in {LeaveStatus.PENDING, LeaveStatus.APPROVED}:
            continue
        if existing.start_date <= end and start <= existing.end_date:
            raise AppError(409, "leave_overlap", "Those dates overlap an existing leave request.")


def _fail(session: Session, employee_id: uuid.UUID, action_id: uuid.UUID, message: str) -> None:
    session.rollback()
    action = PendingActionRepository(session).get_for_employee(action_id, employee_id)
    if action is None or action.status != PendingActionStatus.AWAITING_CONFIRMATION:
        return
    action.status = PendingActionStatus.FAILED
    _log(
        session,
        employee_id,
        action.conversation_id,
        "confirm_action",
        {"action_id": str(action.id), "action_type": action.action_type.value},
        {"error": message},
        ActivityStatus.ERROR,
    )
    session.commit()


def _is_expired(action: PendingAction) -> bool:
    expires_at = action.expires_at
    if expires_at is None:
        return False
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    return expires_at <= datetime.now(UTC)


def _log(session, employee_id, conversation_id, tool_name, tool_input, tool_output, status) -> None:
    ActivityLogRepository(session).add(
        AgentActivityLog(
            employee_id=employee_id,
            conversation_id=conversation_id,
            tool_name=tool_name,
            tool_input=tool_input,
            tool_output=tool_output,
            status=status,
            latency_ms=0,
        )
    )
