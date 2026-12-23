import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.business import K, DISCOUNT_PERCENT, DISCOUNT_THRESHOLD, FILTER_MIN, FILTER_MAX, REPORT_PERIOD_DAYS, SEED_RECORDS, calculate_discount, can_edit_request
from backend.app.database import get_db
from backend.app.models import Customer, Master, RepairRequest, Service, StatusHistory, User
from backend.app.security import create_token, decode_token, hash_password, verify_password

APP_TITLE = os.getenv("APP_TITLE", "Информационная система сервисного центра")
FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"
app = FastAPI(title=APP_TITLE, description="Сервисный центр · вариант K=3420", version="1.0.0")
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")
bearer = HTTPBearer(auto_error=False)

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"

class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: str = Field(pattern=EMAIL_PATTERN)
    phone: str = Field(min_length=5, max_length=30)
    password: str = Field(min_length=8, max_length=128)
class LoginIn(BaseModel):
    email: str = Field(pattern=EMAIL_PATTERN)
    password: str
class RequestIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    equipment_type: str = Field(min_length=2, max_length=120)
    description: str = ""
    total_amount: Decimal = Field(default=Decimal("0"), ge=0)
class RequestPatch(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    equipment_type: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = None
    total_amount: Decimal | None = Field(default=None, ge=0)
class DiscountIn(BaseModel):
    total_amount: Decimal = Field(ge=0)
class StatusIn(BaseModel):
    status: Literal["new", "diagnostics", "in_repair", "waiting_parts", "completed", "cancelled"]
class MasterIn(BaseModel):
    full_name: str
    phone: str
    specialization: str
class ServiceIn(BaseModel):
    name: str
    description: str = ""
    base_price: Decimal = Field(ge=0)


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    if not credentials:
        raise HTTPException(401, "Требуется авторизация")
    try:
        user_id = int(decode_token(credentials.credentials)["sub"])
    except Exception as exc:
        raise HTTPException(401, "Недействительный токен") from exc
    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(401, "Пользователь не найден или отключён")
    return user

def admin_user(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Требуются права администратора")
    return user

def serialize_request(item: RepairRequest) -> dict:
    return {"id": item.id, "customer_name": item.customer.full_name, "title": item.title,
            "equipment_type": item.equipment_type, "description": item.description, "status": item.status,
            "total_amount": item.total_amount, "master_name": item.master.full_name if item.master else None,
            "created_at": item.created_at, "created_by_id": item.created_by_id}

def get_request(db: Session, request_id: int) -> RepairRequest:
    item = db.get(RepairRequest, request_id)
    if not item:
        raise HTTPException(404, "Заявка не найдена")
    return item

@app.get("/", include_in_schema=False)
def home():
    return FileResponse(FRONTEND_DIR / "index.html")

@app.get("/health", tags=["system"])
def health(db: Session = Depends(get_db)):
    db.execute(select(1))
    return {"status": "ok", "database": "connected"}

@app.get("/api/variant", tags=["system"])
def variant():
    return {"k": K, "subject_area": "Сервисный центр", "discount_percent": DISCOUNT_PERCENT,
            "discount_threshold": int(DISCOUNT_THRESHOLD), "report_period_days": REPORT_PERIOD_DAYS,
            "filter_min": int(FILTER_MIN), "filter_max": int(FILTER_MAX), "theme": "blue",
            "user_can_edit_own_requests": K % 2 == 0, "seed_records_required": SEED_RECORDS,
            "student_record_footer": "Зачётка: 3420"}

@app.post("/api/auth/register", status_code=201, tags=["auth"])
def register(data: RegisterIn, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == data.email)):
        raise HTTPException(409, "Email уже зарегистрирован")
    customer = Customer(full_name=data.full_name, phone=data.phone, email=data.email)
    db.add(customer); db.flush()
    user = User(full_name=data.full_name, email=data.email, password_hash=hash_password(data.password), role="user", customer_id=customer.id)
    db.add(user); db.commit(); db.refresh(user)
    return {"access_token": create_token(user.id, user.role), "token_type": "bearer", "user": {"id": user.id, "full_name": user.full_name, "email": user.email, "role": user.role}}

@app.post("/api/auth/login", tags=["auth"])
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email))
    if not user or not user.is_active or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Неверный email или пароль")
    return {"access_token": create_token(user.id, user.role), "token_type": "bearer", "user": {"id": user.id, "full_name": user.full_name, "email": user.email, "role": user.role}}

@app.get("/api/auth/me", tags=["auth"])
def me(user: User = Depends(current_user)):
    return {"id": user.id, "full_name": user.full_name, "email": user.email, "role": user.role}

@app.get("/api/requests", tags=["requests"])
def list_requests(min_amount: Decimal = Query(default=FILTER_MIN, ge=0), max_amount: Decimal = Query(default=FILTER_MAX, ge=0),
                  status_filter: str | None = Query(default=None, alias="status"), db: Session = Depends(get_db), user: User = Depends(current_user)):
    if min_amount > max_amount:
        raise HTTPException(422, "Минимум не может быть больше максимума")
    q = select(RepairRequest).where(RepairRequest.total_amount >= min_amount, RepairRequest.total_amount <= max_amount)
    if user.role != "admin": q = q.where(RepairRequest.created_by_id == user.id)
    if status_filter: q = q.where(RepairRequest.status == status_filter)
    return [serialize_request(x) for x in db.scalars(q.order_by(RepairRequest.created_at.desc()).limit(500)).all()]

@app.post("/api/requests", status_code=201, tags=["requests"])
def create_request(data: RequestIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if user.customer_id is None: raise HTTPException(400, "У пользователя нет профиля клиента")
    item = RepairRequest(customer_id=user.customer_id, created_by_id=user.id, title=data.title,
                         equipment_type=data.equipment_type, description=data.description, total_amount=data.total_amount)
    db.add(item); db.commit(); db.refresh(item)
    return serialize_request(item)

@app.get("/api/requests/{request_id}", tags=["requests"])
def get_request_route(request_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    item = get_request(db, request_id)
    if user.role != "admin" and item.created_by_id != user.id: raise HTTPException(403, "Нет доступа к заявке")
    return serialize_request(item)

@app.patch("/api/requests/{request_id}", tags=["requests"])
def update_request(request_id: int, data: RequestPatch, db: Session = Depends(get_db), user: User = Depends(current_user)):
    item = get_request(db, request_id)
    if not can_edit_request(user.role, item.created_by_id, user.id): raise HTTPException(403, "Можно редактировать только свои заявки")
    for key, value in data.model_dump(exclude_unset=True).items():
        if value is not None: setattr(item, key, value)
    db.commit(); db.refresh(item)
    return serialize_request(item)

@app.delete("/api/requests/{request_id}", status_code=204, tags=["requests"])
def delete_request(request_id: int, db: Session = Depends(get_db), _: User = Depends(admin_user)):
    db.delete(get_request(db, request_id)); db.commit()

@app.patch("/api/requests/{request_id}/status", tags=["requests"])
def change_status(request_id: int, data: StatusIn, db: Session = Depends(get_db), user: User = Depends(admin_user)):
    item = get_request(db, request_id); old = item.status; item.status = data.status
    db.add(StatusHistory(request_id=item.id, changed_by_id=user.id, old_status=old, new_status=data.status))
    db.commit(); return {"id": item.id, "old_status": old, "new_status": item.status}

@app.post("/api/operations/discount-preview", tags=["business operations"])
def discount_preview(data: DiscountIn, _: User = Depends(current_user)):
    return {"threshold": int(DISCOUNT_THRESHOLD), "rule": f"Скидка {DISCOUNT_PERCENT}% при сумме строго больше {int(DISCOUNT_THRESHOLD)} ₽", **calculate_discount(data.total_amount)}

@app.get("/api/reports/period", tags=["reports"])
def period_report(days: int = Query(default=REPORT_PERIOD_DAYS, ge=1, le=REPORT_PERIOD_DAYS), db: Session = Depends(get_db), _: User = Depends(admin_user)):
    since = datetime.now(timezone.utc) - timedelta(days=days)
    q = select(RepairRequest).where(RepairRequest.created_at >= since)
    count = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    total = db.scalar(select(func.coalesce(func.sum(RepairRequest.total_amount), 0)).where(RepairRequest.created_at >= since)) or 0
    completed = db.scalar(select(func.count()).where(RepairRequest.created_at >= since, RepairRequest.status == "completed")) or 0
    by_status = dict(db.execute(select(RepairRequest.status, func.count()).where(RepairRequest.created_at >= since).group_by(RepairRequest.status)).all())
    return {"period_days": days, "requests_count": count, "completed_count": completed, "total_amount": total, "by_status": by_status}

@app.get("/api/masters", tags=["masters"])
def list_masters(db: Session = Depends(get_db), _: User = Depends(admin_user)):
    return db.scalars(select(Master).order_by(Master.full_name)).all()

@app.post("/api/masters", status_code=201, tags=["masters"])
def create_master(data: MasterIn, db: Session = Depends(get_db), _: User = Depends(admin_user)):
    obj = Master(**data.model_dump()); db.add(obj); db.commit(); db.refresh(obj); return obj

@app.get("/api/services", tags=["services"])
def list_services(db: Session = Depends(get_db), _: User = Depends(admin_user)):
    return db.scalars(select(Service).order_by(Service.name)).all()

@app.post("/api/services", status_code=201, tags=["services"])
def create_service(data: ServiceIn, db: Session = Depends(get_db), _: User = Depends(admin_user)):
    obj = Service(**data.model_dump()); db.add(obj); db.commit(); db.refresh(obj); return obj

@app.get("/api/customers", tags=["customers"])
def list_customers(db: Session = Depends(get_db), _: User = Depends(admin_user)):
    return db.scalars(select(Customer).order_by(Customer.full_name)).all()
