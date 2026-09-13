"""Demo login — mints a dummy JWT for one of the 5 seeded demo customers.

There's no password here: this stands in for the chat UI's customer
selector dropdown (plan.md's POC scope). Public route (see
AuthMiddleware._PUBLIC_PATH_PREFIXES) since obtaining a token can't itself
require one.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.middleware.auth import DUMMY_CUSTOMERS, mint_dummy_token

router = APIRouter()


class DemoLoginRequest(BaseModel):
    customer_id: str


class DemoLoginResponse(BaseModel):
    token: str
    customer_id: str
    tier: str


@router.get("/api/auth/demo-customers")
def list_demo_customers() -> dict[str, str]:
    return {customer_id: tier.value for customer_id, tier in DUMMY_CUSTOMERS.items()}


@router.post("/api/auth/demo-login", response_model=DemoLoginResponse)
def demo_login(body: DemoLoginRequest) -> DemoLoginResponse:
    if body.customer_id not in DUMMY_CUSTOMERS:
        raise HTTPException(status_code=404, detail=f"Unknown demo customer: {body.customer_id}")
    token = mint_dummy_token(body.customer_id)
    tier = DUMMY_CUSTOMERS[body.customer_id]
    return DemoLoginResponse(token=token, customer_id=body.customer_id, tier=tier.value)
