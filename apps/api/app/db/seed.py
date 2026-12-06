import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.accounts import DEMO_EMPLOYEE_CODES, SEED_PASSWORD
from app.core.security import hash_password
from app.db.models import Employee, LeaveBalance
from app.db.models.enums import EmployeeRole, LeaveType
from app.db.repositories import EmployeeRepository, LeaveRepository
from app.db.session import SessionLocal

SEED_YEAR = 2026

# Applied only when joining_date is null. Sana joined 1 Nov 2026 and is still inside
# the 90-day probation window used by the leave policy. The others joined earlier.
JOINING_DATES: dict[str, date] = {
    "EMP001": date(2022, 3, 14),
    "EMP002": date(2021, 7, 1),
    "EMP003": date(2023, 1, 9),
    "EMP004": date(2024, 6, 17),
    "EMP005": date(2020, 11, 2),
    "EMP006": date(2026, 11, 1),
}

# allocated, used, remaining. Remaining is always allocated minus used.
BALANCES: dict[str, dict[LeaveType, tuple[str, str, str]]] = {
    "EMP001": {
        LeaveType.CASUAL: ("12", "4", "8"),
        LeaveType.SICK: ("10", "0", "10"),
        LeaveType.EARNED: ("15", "3", "12"),
    },
    "EMP002": {
        LeaveType.CASUAL: ("12", "6", "6"),
        LeaveType.SICK: ("10", "2", "8"),
        LeaveType.EARNED: ("15", "10", "5"),
    },
    "EMP003": {
        LeaveType.CASUAL: ("12", "1", "11"),
        LeaveType.SICK: ("10", "1", "9"),
        LeaveType.EARNED: ("15", "0", "15"),
    },
    "EMP004": {
        LeaveType.CASUAL: ("12", "11", "1"),
        LeaveType.SICK: ("10", "6", "4"),
        LeaveType.EARNED: ("15", "8", "7"),
    },
    "EMP005": {
        LeaveType.CASUAL: ("12", "3", "9"),
        LeaveType.SICK: ("10", "0", "10"),
        LeaveType.EARNED: ("15", "12", "3"),
    },
    "EMP006": {
        LeaveType.CASUAL: ("12", "0", "12"),
        LeaveType.SICK: ("10", "8", "2"),
        LeaveType.EARNED: ("15", "5", "10"),
    },
}


def ensure_joining_dates(session: Session) -> None:
    missing = list(
        session.scalars(
            select(Employee).where(
                Employee.employee_code.in_(tuple(JOINING_DATES)),
                Employee.joining_date.is_(None),
            )
        )
    )
    for employee in missing:
        employee.joining_date = JOINING_DATES[employee.employee_code]


def ensure_seed_passwords(session: Session) -> None:
    ensure_joining_dates(session)
    missing = list(
        session.scalars(
            select(Employee).where(
                Employee.employee_code.in_(DEMO_EMPLOYEE_CODES),
                Employee.password_hash.is_(None),
            )
        )
    )
    if not missing:
        return
    password_hash = hash_password(SEED_PASSWORD)
    for employee in missing:
        employee.password_hash = password_hash


def seed_database(session: Session) -> None:
    employees = EmployeeRepository(session)
    if employees.get_by_code("EMP001") is not None:
        ensure_seed_passwords(session)
        return

    ananya = Employee(
        id=uuid.uuid4(),
        employee_code="EMP001",
        full_name="Ananya Sen",
        email="ananya.sen@example.com",
        role=EmployeeRole.ADMIN,
        department="HR",
        job_title="HR Admin",
        joining_date=JOINING_DATES["EMP001"],
    )
    vikram = Employee(
        id=uuid.uuid4(),
        employee_code="EMP002",
        full_name="Vikram Das",
        email="vikram.das@example.com",
        role=EmployeeRole.MANAGER,
        department="IT",
        job_title="IT Manager",
        joining_date=JOINING_DATES["EMP002"],
        manager_id=ananya.id,
    )
    meera = Employee(
        id=uuid.uuid4(),
        employee_code="EMP003",
        full_name="Meera Iyer",
        email="meera.iyer@example.com",
        role=EmployeeRole.MANAGER,
        department="Operations",
        job_title="Operations Manager",
        joining_date=JOINING_DATES["EMP003"],
        manager_id=ananya.id,
    )
    rohan = Employee(
        id=uuid.uuid4(),
        employee_code="EMP004",
        full_name="Rohan Mehta",
        email="rohan.mehta@example.com",
        role=EmployeeRole.EMPLOYEE,
        department="IT",
        job_title="Support Engineer",
        joining_date=JOINING_DATES["EMP004"],
        manager_id=vikram.id,
    )
    priya = Employee(
        id=uuid.uuid4(),
        employee_code="EMP005",
        full_name="Priya Nair",
        email="priya.nair@example.com",
        role=EmployeeRole.EMPLOYEE,
        department="Operations",
        job_title="Operations Associate",
        joining_date=JOINING_DATES["EMP005"],
        manager_id=meera.id,
    )
    sana = Employee(
        id=uuid.uuid4(),
        employee_code="EMP006",
        full_name="Sana Iqbal",
        email="sana.iqbal@example.com",
        role=EmployeeRole.EMPLOYEE,
        department="HR",
        job_title="HR Executive",
        joining_date=JOINING_DATES["EMP006"],
        manager_id=ananya.id,
    )

    for employee in (ananya, vikram, meera, rohan, priya, sana):
        employees.add(employee)

    leave = LeaveRepository(session)
    for employee in (ananya, vikram, meera, rohan, priya, sana):
        for leave_type, amounts in BALANCES[employee.employee_code].items():
            allocated, used, remaining = (Decimal(value) for value in amounts)
            leave.add_balance(
                LeaveBalance(
                    employee_id=employee.id,
                    leave_type=leave_type,
                    year=SEED_YEAR,
                    allocated_days=allocated,
                    used_days=used,
                    remaining_days=remaining,
                )
            )
    session.flush()
    ensure_seed_passwords(session)


def main() -> None:
    with SessionLocal() as session:
        seed_database(session)
        session.commit()
        count = session.scalar(select(Employee.id).limit(1))
        print("seed_ok" if count is not None else "seed_empty")


if __name__ == "__main__":
    main()
