import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_employee, get_db, require_admin
from app.db.models import Employee
from app.schemas.auth import EmployeePublic
from app.services.employees import get_employee_for_actor, list_employees

router = APIRouter(prefix="/employees")


@router.get("", response_model=list[EmployeePublic])
def list_employees_route(
    _: Employee = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[EmployeePublic]:
    return list_employees(db)


@router.get("/me", response_model=EmployeePublic)
def my_employee(employee: Employee = Depends(get_current_employee)) -> EmployeePublic:
    return EmployeePublic.from_employee(employee)


@router.get("/{employee_id}", response_model=EmployeePublic)
def get_employee_route(
    employee_id: uuid.UUID,
    actor: Employee = Depends(get_current_employee),
    db: Session = Depends(get_db),
) -> EmployeePublic:
    return get_employee_for_actor(db, actor, employee_id)
