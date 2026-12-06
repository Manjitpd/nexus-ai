import uuid
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from app.db.models import AgentActivityLog, LeaveBalance, LeaveRequest, PendingAction
from app.db.models.enums import (
    ActivityStatus,
    EmployeeRole,
    LeaveStatus,
    LeaveType,
    PendingActionStatus,
    PendingActionType,
)
from app.db.repositories import (
    ActivityLogRepository,
    EmployeeRepository,
    LeaveRepository,
    PendingActionRepository,
)
from app.db.seed import SEED_YEAR


def test_seed_creates_employees_managers_and_leave_balances(session):
    employees = EmployeeRepository(session).list_active()
    assert len(employees) >= 5

    admins = [employee for employee in employees if employee.role == EmployeeRole.ADMIN]
    assert len(admins) == 1
    assert admins[0].manager_id is None

    departments = {employee.department for employee in employees}
    assert {"HR", "IT", "Operations"} <= departments

    managed = [employee for employee in employees if employee.employee_code != "EMP001"]
    assert managed
    assert all(employee.manager_id is not None for employee in managed)

    leave = LeaveRepository(session)
    remainings = set()
    for employee in employees:
        balances = leave.list_balances(employee.id, SEED_YEAR)
        assert {balance.leave_type for balance in balances} == {
            LeaveType.CASUAL,
            LeaveType.SICK,
            LeaveType.EARNED,
        }
        for balance in balances:
            assert balance.remaining_days == balance.allocated_days - balance.used_days
            assert balance.employee_id == employee.id
        casual = next(balance for balance in balances if balance.leave_type == LeaveType.CASUAL)
        remainings.add(casual.remaining_days)

    assert len(remainings) > 1


def test_leave_queries_stay_on_the_requested_employee(session):
    employees = EmployeeRepository(session)
    rohan = employees.get_by_code("EMP004")
    priya = employees.get_by_code("EMP005")
    assert rohan is not None and priya is not None

    leave = LeaveRepository(session)
    rohan_balances = leave.list_balances(rohan.id, SEED_YEAR)
    priya_balances = leave.list_balances(priya.id, SEED_YEAR)

    assert rohan_balances and priya_balances
    assert {balance.employee_id for balance in rohan_balances} == {rohan.id}
    assert {balance.id for balance in rohan_balances}.isdisjoint(balance.id for balance in priya_balances)


def test_duplicate_leave_balance_is_rejected(session):
    employee = EmployeeRepository(session).get_by_code("EMP004")
    assert employee is not None
    with pytest.raises(IntegrityError):
        with session.begin_nested():
            LeaveRepository(session).add_balance(
                LeaveBalance(
                    employee_id=employee.id,
                    leave_type=LeaveType.CASUAL,
                    year=SEED_YEAR,
                    allocated_days=Decimal("12"),
                    used_days=Decimal("0"),
                    remaining_days=Decimal("12"),
                )
            )
            session.flush()


def test_overlapping_pending_leave_is_rejected_and_cancelled_is_allowed(session):
    employee = EmployeeRepository(session).get_by_code("EMP004")
    assert employee is not None
    leave = LeaveRepository(session)
    leave.add_request(
        LeaveRequest(
            employee_id=employee.id,
            manager_id=employee.manager_id,
            leave_type=LeaveType.CASUAL,
                start_date=date(2026, 12, 20),
                end_date=date(2026, 12, 21),
            days=Decimal("2"),
            reason="Family event",
            status=LeaveStatus.PENDING,
        )
    )
    session.flush()

    with pytest.raises(IntegrityError):
        with session.begin_nested():
            leave.add_request(
                LeaveRequest(
                    employee_id=employee.id,
                    manager_id=employee.manager_id,
                    leave_type=LeaveType.CASUAL,
                    start_date=date(2026, 12, 21),
                    end_date=date(2026, 12, 22),
                    days=Decimal("2"),
                    reason="Overlap",
                    status=LeaveStatus.PENDING,
                )
            )
            session.flush()

    leave.add_request(
        LeaveRequest(
            employee_id=employee.id,
            manager_id=employee.manager_id,
            leave_type=LeaveType.CASUAL,
            start_date=date(2026, 12, 21),
            end_date=date(2026, 12, 22),
            days=Decimal("2"),
            reason="Earlier request was cancelled",
            status=LeaveStatus.CANCELLED,
        )
    )
    session.flush()
    statuses = {request.status for request in leave.list_requests(employee.id)}
    assert LeaveStatus.PENDING in statuses
    assert LeaveStatus.CANCELLED in statuses
    assert all(request.employee_id == employee.id for request in leave.list_requests(employee.id))


def test_activity_and_pending_actions_are_employee_scoped(session):
    employees = EmployeeRepository(session)
    rohan = employees.get_by_code("EMP004")
    priya = employees.get_by_code("EMP005")
    assert rohan is not None and priya is not None

    activity = ActivityLogRepository(session)
    activity.add(
        AgentActivityLog(
            employee_id=rohan.id,
            tool_name="get_leave_balance",
            tool_input={"year": SEED_YEAR},
            tool_output={"remaining": "1"},
            status=ActivityStatus.SUCCESS,
            latency_ms=12,
        )
    )
    activity.add(
        AgentActivityLog(
            employee_id=priya.id,
            tool_name="get_leave_balance",
            tool_input={"year": SEED_YEAR},
            tool_output={"remaining": "9"},
            status=ActivityStatus.SUCCESS,
            latency_ms=9,
        )
    )
    session.flush()
    rohan_logs = activity.list_for_employee(rohan.id)
    assert rohan_logs
    assert {entry.employee_id for entry in rohan_logs} == {rohan.id}

    action = PendingAction(
        id=uuid.uuid4(),
        employee_id=rohan.id,
        action_type=PendingActionType.CREATE_LEAVE_REQUEST,
        payload={"days": 2},
        status=PendingActionStatus.AWAITING_CONFIRMATION,
        summary="Casual leave for 10-11 December",
    )
    pending = PendingActionRepository(session)
    pending.add(action)
    session.flush()

    assert pending.get_for_employee(action.id, rohan.id) is not None
    assert pending.get_for_employee(action.id, priya.id) is None
    assert all(item.employee_id == rohan.id for item in pending.list_for_employee(rohan.id))
