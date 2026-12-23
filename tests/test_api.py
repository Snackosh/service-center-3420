from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app import main
from backend.app.database import Base, get_db
from backend.app.models import Customer, User
from backend.app.security import hash_password


@pytest.fixture()
def client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    with TestClient(main.app) as test_client:
        yield test_client
    main.app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def register_user(client, email="user@example.com", full_name="Test User"):
    response = client.post(
        "/api/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "phone": "+70000000000",
            "password": "Password123!",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["access_token"]


def create_admin(client):
    # Add an administrator directly as registration intentionally creates only user-role accounts.
    override = main.app.dependency_overrides[get_db]
    db_generator = override()
    db = next(db_generator)
    try:
        customer = Customer(full_name="Admin Customer", phone="+70000000001", email="admin-customer@example.com")
        db.add(customer)
        db.flush()
        admin = User(
            full_name="Admin",
            email="admin@example.com",
            password_hash=hash_password("AdminPassword123!"),
            role="admin",
            customer_id=customer.id,
        )
        db.add(admin)
        db.commit()
    finally:
        db_generator.close()
    response = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "AdminPassword123!"},
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_health_and_variant(client):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["database"] == "connected"
    variant = client.get("/api/variant").json()
    assert variant["k"] == 3420
    assert variant["filter_min"] == 171000
    assert variant["filter_max"] == 513000


def test_register_login_and_current_user(client):
    token = register_user(client)
    assert client.get("/api/auth/me", headers=auth(token)).json()["role"] == "user"
    login = client.post(
        "/api/auth/login",
        json={"email": "user@example.com", "password": "Password123!"},
    )
    assert login.status_code == 200
    assert login.json()["token_type"] == "bearer"


def test_duplicate_registration_is_rejected(client):
    register_user(client)
    response = client.post(
        "/api/auth/register",
        json={"full_name": "Test User", "email": "user@example.com", "phone": "+70000000000", "password": "Password123!"},
    )
    assert response.status_code == 409


def test_invalid_login_is_rejected(client):
    response = client.post("/api/auth/login", json={"email": "missing@example.com", "password": "wrong-password"})
    assert response.status_code == 401


def test_authentication_is_required(client):
    assert client.get("/api/requests").status_code == 401


def test_user_creates_lists_reads_and_updates_own_request(client):
    token = register_user(client)
    headers = auth(token)
    created = client.post(
        "/api/requests",
        headers=headers,
        json={"title": "Laptop repair", "equipment_type": "Laptop", "description": "Does not start", "total_amount": 350000},
    )
    assert created.status_code == 201, created.text
    request_id = created.json()["id"]
    assert client.get(f"/api/requests/{request_id}", headers=headers).status_code == 200
    listed = client.get("/api/requests?min_amount=171000&max_amount=513000", headers=headers)
    assert any(item["id"] == request_id for item in listed.json())
    updated = client.patch(
        f"/api/requests/{request_id}",
        headers=headers,
        json={"title": "Laptop repair updated", "total_amount": 360000},
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "Laptop repair updated"


def test_user_cannot_access_another_users_request(client):
    owner_token = register_user(client, "owner@example.com", "Owner")
    other_token = register_user(client, "other@example.com", "Other")
    created = client.post(
        "/api/requests",
        headers=auth(owner_token),
        json={"title": "Owner request", "equipment_type": "Phone", "description": "Broken screen", "total_amount": 200000},
    )
    request_id = created.json()["id"]
    assert client.get(f"/api/requests/{request_id}", headers=auth(other_token)).status_code == 403
    assert client.patch(
        f"/api/requests/{request_id}", headers=auth(other_token), json={"title": "Unauthorized edit"}
    ).status_code == 403


def test_discount_preview_uses_variant_rule(client):
    token = register_user(client)
    response = client.post(
        "/api/operations/discount-preview",
        headers=auth(token),
        json={"total_amount": "350000"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["eligible"] is True
    assert body["discount_percent"] == 0
    assert Decimal(str(body["final_amount"])) == Decimal("350000.00")


def test_admin_can_change_status_and_view_report(client):
    user_token = register_user(client)
    created = client.post(
        "/api/requests",
        headers=auth(user_token),
        json={"title": "Report request", "equipment_type": "PC", "description": "No power", "total_amount": 250000},
    )
    admin_token = create_admin(client)
    request_id = created.json()["id"]
    status = client.patch(
        f"/api/requests/{request_id}/status", headers=auth(admin_token), json={"status": "completed"}
    )
    assert status.status_code == 200
    report = client.get("/api/reports/period", headers=auth(admin_token))
    assert report.status_code == 200
    assert report.json()["period_days"] == 3420
    assert report.json()["requests_count"] >= 1
    assert report.json()["completed_count"] >= 1


def test_regular_user_cannot_use_admin_endpoints(client):
    token = register_user(client)
    assert client.get("/api/reports/period", headers=auth(token)).status_code == 403
    assert client.get("/api/masters", headers=auth(token)).status_code == 403
    assert client.get("/api/services", headers=auth(token)).status_code == 403
    assert client.get("/api/customers", headers=auth(token)).status_code == 403


def test_admin_manages_master_and_service_directories(client):
    token = create_admin(client)
    master = client.post(
        "/api/masters", headers=auth(token),
        json={"full_name": "Master Test", "phone": "+70000000002", "specialization": "Laptops"},
    )
    assert master.status_code == 201
    assert any(item["full_name"] == "Master Test" for item in client.get("/api/masters", headers=auth(token)).json())
    service = client.post(
        "/api/services", headers=auth(token),
        json={"name": "Diagnostics Test", "description": "Full diagnosis", "base_price": 1500},
    )
    assert service.status_code == 201
    assert any(item["name"] == "Diagnostics Test" for item in client.get("/api/services", headers=auth(token)).json())


def test_admin_can_delete_request(client):
    user_token = register_user(client)
    created = client.post(
        "/api/requests", headers=auth(user_token),
        json={"title": "Delete test", "equipment_type": "Tablet", "description": "Test", "total_amount": 1000},
    )
    admin_token = create_admin(client)
    request_id = created.json()["id"]
    deleted = client.delete(f"/api/requests/{request_id}", headers=auth(admin_token))
    assert deleted.status_code == 204
    assert client.get(f"/api/requests/{request_id}", headers=auth(admin_token)).status_code == 404
