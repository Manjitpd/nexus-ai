import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Employee


class EmployeeRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, employee: Employee) -> Employee:
        self.session.add(employee)
        return employee

    def get(self, employee_id: uuid.UUID) -> Employee | None:
        return self.session.get(Employee, employee_id)

    def get_by_code(self, employee_code: str) -> Employee | None:
        return self.session.scalar(select(Employee).where(Employee.employee_code == employee_code))

    def get_by_email(self, email: str) -> Employee | None:
        return self.session.scalar(select(Employee).where(Employee.email == email))

    def list_active(self) -> list[Employee]:
        statement = select(Employee).where(Employee.is_active.is_(True)).order_by(Employee.full_name)
        return list(self.session.scalars(statement))

    def list_by_department(self, department: str) -> list[Employee]:
        statement = (
            select(Employee)
            .where(Employee.department == department, Employee.is_active.is_(True))
            .order_by(Employee.full_name)
        )
        return list(self.session.scalars(statement))
