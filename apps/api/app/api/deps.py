import uuid
from collections.abc import Generator

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import decode_access_token
from app.db.models import Employee
from app.db.models.enums import EmployeeRole
from app.db.repositories import EmployeeRepository
from app.db.session import SessionLocal

bearer_scheme = HTTPBearer(auto_error=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_employee(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Employee:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError(401, "not_authenticated", "Sign in required.")

    employee_id = decode_access_token(credentials.credentials)
    employee = EmployeeRepository(db).get(employee_id)
    if employee is None or not employee.is_active:
        raise AppError(401, "not_authenticated", "Sign in required.")
    return employee


def require_admin(employee: Employee = Depends(get_current_employee)) -> Employee:
    if employee.role != EmployeeRole.ADMIN:
        raise AppError(403, "forbidden", "Admin access is required.")
    return employee


def actor_employee_id(employee: Employee = Depends(get_current_employee)) -> uuid.UUID:
    """Identity for personal data. Comes from the verified token, not the request body."""
    return employee.id
