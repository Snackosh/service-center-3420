from datetime import datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy import func, select
from backend.app.business import FILTER_MIN, FILTER_MAX, K, SEED_RECORDS
from backend.app.database import SessionLocal
from backend.app.models import Customer, Master, RepairRequest, Service, User
from backend.app.security import hash_password

def run():
    db = SessionLocal()
    try:
        admin = db.scalar(select(User).where(User.email == "admin@service.local"))
        if not admin:
            admin = User(full_name="Администратор", email="admin@service.local", password_hash=hash_password("Admin12345!"), role="admin")
            db.add(admin); db.flush()
        customer = db.scalar(select(Customer).where(Customer.email == "user@service.local"))
        if not customer:
            customer = Customer(full_name="Демонстрационный клиент", phone="+7 900 000-00-01", email="user@service.local")
            db.add(customer); db.flush()
        user = db.scalar(select(User).where(User.email == "user@service.local"))
        if not user:
            user = User(full_name="Демонстрационный пользователь", email="user@service.local", password_hash=hash_password("User12345!"), role="user", customer_id=customer.id)
            db.add(user); db.flush()
        customers = [customer]
        for i in range(1, 21):
            email = f"client{i}@example.local"
            row = db.scalar(select(Customer).where(Customer.email == email))
            if not row:
                row = Customer(full_name=f"Клиент {i:02d}", phone=f"+7 900 100-{i:02d}-{i:02d}", email=email)
                db.add(row); db.flush()
            customers.append(row)
        masters = []
        for i, spec in enumerate(["Смартфоны", "Ноутбуки", "Бытовая техника", "Телевизоры", "Компьютеры"], 1):
            name = f"Мастер {i}"
            row = db.scalar(select(Master).where(Master.full_name == name))
            if not row:
                row = Master(full_name=name, phone=f"+7 901 200-00-0{i}", specialization=spec)
                db.add(row); db.flush()
            masters.append(row)
        for i, name in enumerate(["Диагностика", "Замена дисплея", "Замена аккумулятора", "Чистка", "Ремонт платы"], 1):
            if not db.scalar(select(Service).where(Service.name == name)):
                db.add(Service(name=name, description=f"Услуга: {name.lower()}", base_price=Decimal(1500 * i)))
        db.commit()
        count = db.scalar(select(func.count()).select_from(RepairRequest)) or 0
        if count == 0:
            start = datetime.now(timezone.utc) - timedelta(days=K)
            statuses = ["new", "diagnostics", "in_repair", "waiting_parts", "completed"]
            low, high = int(FILTER_MIN), int(FILTER_MAX)
            rows = []
            for i in range(SEED_RECORDS):
                created = start + timedelta(days=(i % K), minutes=i % 1440)
                rows.append({"customer_id": customers[i % len(customers)].id, "created_by_id": user.id,
                    "master_id": masters[i % len(masters)].id, "title": f"Заявка на ремонт №{i+1}",
                    "equipment_type": ["Смартфон", "Ноутбук", "Телевизор", "Планшет", "ПК"][i % 5],
                    "description": "Демонстрационная заявка для фильтра и отчётов.", "status": statuses[i % len(statuses)],
                    "total_amount": Decimal(low + ((i * 7919) % (high-low+1))), "created_at": created, "updated_at": created})
                if len(rows) == 2000:
                    db.bulk_insert_mappings(RepairRequest, rows); db.commit(); rows.clear()
            if rows: db.bulk_insert_mappings(RepairRequest, rows); db.commit()
            print(f"Создано заявок: {SEED_RECORDS}")
        else:
            print(f"Сиды пропущены: в базе уже {count} заявок")
        print("ADMIN: admin@service.local / Admin12345!")
        print("USER:  user@service.local / User12345!")
    finally:
        db.close()

if __name__ == "__main__":
    run()
