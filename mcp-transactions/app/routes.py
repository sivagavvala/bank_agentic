from datetime import date, timedelta

from fastapi import APIRouter, HTTPException, Query

from app.dummy_data import TRANSACTIONS
from app.models import Statement, Transaction

router = APIRouter()


@router.get("/transactions/{customer_id}", response_model=list[Transaction])
def get_transactions(
    customer_id: str,
    limit: int = Query(default=20, ge=1, le=100),
) -> list[Transaction]:
    txns = TRANSACTIONS.get(customer_id)
    if txns is None:
        raise HTTPException(status_code=404, detail=f"No transactions found for customer {customer_id}")
    # Most recent first
    return sorted(txns, key=lambda t: t.date, reverse=True)[:limit]


@router.get("/statements/{customer_id}", response_model=Statement)
def get_statement(
    customer_id: str,
    days: int = Query(default=30, ge=1, le=60),
) -> Statement:
    txns = TRANSACTIONS.get(customer_id)
    if txns is None:
        raise HTTPException(status_code=404, detail=f"No transactions found for customer {customer_id}")

    period_end = date(2026, 9, 11)
    period_start = period_end - timedelta(days=days)
    period_txns = sorted(
        (t for t in txns if period_start <= t.date <= period_end),
        key=lambda t: t.date,
    )

    if not period_txns:
        raise HTTPException(status_code=404, detail="No transactions in the requested period")

    opening_balance = period_txns[0].balance_after + (
        period_txns[0].amount if period_txns[0].direction.value == "debit" else -period_txns[0].amount
    )
    closing_balance = period_txns[-1].balance_after

    return Statement(
        customer_id=customer_id,
        period_start=period_start,
        period_end=period_end,
        opening_balance=opening_balance,
        closing_balance=closing_balance,
        transactions=period_txns,
    )
