from sqlalchemy.orm import Session

from app.core.accounts import DEMO_EMPLOYEE_CODES
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import create_access_token, verify_password
from app.db.models import Employee
from app.db.repositories import EmployeeRepository
from app.schemas.auth import DemoEmployeeOption, EmployeePublic, TokenResponse


def demo_login_allowed() -> bool:
    settings = get_settings()
    return settings.demo_login_enabled and settings.app_env != "production"


def _token_response(employee: Employee) -> TokenResponse:
    token, expires_in = create_access_token(employee.id)
    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        employee=EmployeePublic.from_employee(employee),
    )


def login(session: Session, email: str, password: str) -> TokenResponse:
    employee = EmployeeRepository(session).get_by_email(email.strip().lower())
    if employee is None or not employee.is_active or not verify_password(password, employee.password_hash):
        raise AppError(401, "invalid_credentials", "Invalid email or password.")
    return _token_response(employee)


def demo_login(session: Session, employee_code: str) -> TokenResponse:
    if not demo_login_allowed():
        raise AppError(404, "demo_disabled", "Demo login is not available.")

    code = employee_code.strip().upper()
    if code not in DEMO_EMPLOYEE_CODES:
        raise AppError(404, "demo_employee_not_found", "Demo employee is not available.")

    employee = EmployeeRepository(session).get_by_code(code)
    if employee is None or not employee.is_active:
        raise AppError(404, "demo_employee_not_found", "Demo employee is not available.")
    return _token_response(employee)


def list_demo_employees(session: Session) -> list[DemoEmployeeOption]:
    if not demo_login_allowed():
        raise AppError(404, "demo_disabled", "Demo login is not available.")

    employees = EmployeeRepository(session).list_active()
    return [
        DemoEmployeeOption(
            employee_code=employee.employee_code,
            full_name=employee.full_name,
            email=employee.email,
            department=employee.department,
            designation=employee.job_title,
            role=employee.role,
        )
        for employee in employees
        if employee.employee_code in DEMO_EMPLOYEE_CODES
    ]
