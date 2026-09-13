import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.middleware.auth import DUMMY_CUSTOMERS, mint_dummy_token
from app.services.auth_service import (
    CustomerTier,
    Permission,
    PermissionDeniedError,
    build_auth_context,
    check_permission,
)

# --- Permission / tier logic --------------------------------------------


def test_basic_tier_has_only_view_permissions():
    auth = build_auth_context("CUST001", CustomerTier.BASIC)
    assert auth.permissions == {Permission.VIEW_BALANCE, Permission.VIEW_TRANSACTIONS}


def test_standard_tier_adds_statement_and_address_change():
    auth = build_auth_context("CUST002", CustomerTier.STANDARD)
    assert Permission.REQUEST_STATEMENT in auth.permissions
    assert Permission.CHANGE_ADDRESS in auth.permissions
    assert Permission.REQUEST_CHEQUE_BOOK not in auth.permissions


def test_premium_tier_has_every_permission():
    auth = build_auth_context("CUST003", CustomerTier.PREMIUM)
    assert auth.permissions == set(Permission)


def test_check_permission_allows_when_present():
    auth = build_auth_context("CUST003", CustomerTier.PREMIUM)
    check_permission(auth, Permission.UPDATE_KYC)  # should not raise


def test_check_permission_raises_when_absent():
    auth = build_auth_context("CUST001", CustomerTier.BASIC)
    with pytest.raises(PermissionDeniedError):
        check_permission(auth, Permission.REQUEST_CHEQUE_BOOK)


# --- Dummy JWT ------------------------------------------------------------


def test_mint_dummy_token_roundtrips_through_middleware_decode():
    import jwt

    from app.config import settings

    token = mint_dummy_token("CUST002")
    payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    assert payload["customer_id"] == "CUST002"
    assert payload["tier"] == DUMMY_CUSTOMERS["CUST002"].value


def test_mint_dummy_token_rejects_unknown_customer():
    with pytest.raises(KeyError):
        mint_dummy_token("CUST999")


# --- AuthMiddleware, end to end via TestClient -----------------------------


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def test_health_is_public_without_a_token(client: TestClient):
    resp = client.get("/api/health")
    assert resp.status_code == 200


def test_demo_login_is_public_without_a_token(client: TestClient):
    resp = client.get("/api/auth/demo-customers")
    assert resp.status_code == 200


def test_protected_route_without_token_is_401(client: TestClient):
    resp = client.get("/api/sessions/nonexistent")
    assert resp.status_code == 401


def test_protected_route_with_garbage_token_is_401(client: TestClient):
    resp = client.get("/api/sessions/nonexistent", headers={"Authorization": "Bearer garbage"})
    assert resp.status_code == 401


def test_protected_route_with_valid_token_passes_auth(client: TestClient):
    token = mint_dummy_token("CUST001")
    # Past auth (no longer 401) — 404 since this particular session doesn't exist.
    resp = client.get("/api/sessions/nonexistent-id", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 404


def test_correlation_id_present_on_every_response(client: TestClient):
    resp = client.get("/api/health")
    assert "x-correlation-id" in resp.headers

    resp_401 = client.get("/api/sessions/nonexistent")
    assert "x-correlation-id" in resp_401.headers
