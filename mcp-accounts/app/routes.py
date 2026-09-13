from fastapi import APIRouter, HTTPException

from app.dummy_data import ACCOUNTS
from app.models import Account, Balance

router = APIRouter()


@router.get("/accounts/{customer_id}", response_model=Account)
def get_account(customer_id: str) -> Account:
    account = ACCOUNTS.get(customer_id)
    if account is None:
        raise HTTPException(status_code=404, detail=f"No account found for customer {customer_id}")
    return account


@router.get("/accounts/{customer_id}/balance", response_model=Balance)
def get_balance(customer_id: str) -> Balance:
    account = ACCOUNTS.get(customer_id)
    if account is None:
        raise HTTPException(status_code=404, detail=f"No account found for customer {customer_id}")
    return Balance(
        customer_id=account.customer_id,
        account_number=account.account_number,
        balance=account.balance,
        currency=account.currency,
    )
