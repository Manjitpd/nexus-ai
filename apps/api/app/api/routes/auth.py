from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_employee, get_db
from app.db.models import Employee
from app.schemas.auth import DemoEmployeeOption, DemoLoginRequest, EmployeePublic, LoginRequest, TokenResponse
from app.services.auth import demo_login, list_demo_employees, login

router = APIRouter(prefix="/auth")


@router.post("/login", response_model=TokenResponse)
def login_route(body: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    return login(db, body.email, body.password)


@router.get("/me", response_model=EmployeePublic)
def current_employee(employee: Employee = Depends(get_current_employee)) -> EmployeePublic:
    return EmployeePublic.from_employee(employee)


@router.post("/demo-login", response_model=TokenResponse)
def demo_login_route(body: DemoLoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    return demo_login(db, body.employee_code)


@router.get("/demo-employees", response_model=list[DemoEmployeeOption])
def demo_employees_route(db: Session = Depends(get_db)) -> list[DemoEmployeeOption]:
    return list_demo_employees(db)
