"""Deterministically generated dummy transaction data for the banking agentic POC.

Generates 30-50 realistic transactions per customer (UPI, NEFT, IMPS, ATM
withdrawals, POS purchases, salary credits, EMI debits) with a running
balance, seeded for reproducibility. Two salary credits are guaranteed
(roughly monthly) and debit amounts are clamped so the running balance
never goes negative.
"""

import random
from datetime import date, timedelta
from decimal import Decimal

from app.models import Transaction, TransactionDirection, TransactionType

_MERCHANTS_POS = [
    "Big Bazaar", "Reliance Fresh", "Swiggy", "Zomato", "Amazon.in",
    "Flipkart", "BookMyShow", "Café Coffee Day", "DMart", "Croma",
]
_MERCHANTS_UPI = [
    "Ramesh Grocery Store", "Auto Rickshaw - Ola", "Uber India",
    "Local Kirana Store", "Chai Point", "PhonePe Recharge", "Google Pay - Friend",
]
_NEFT_PARTIES = ["Landlord - House Rent", "Mutual Fund SIP - HDFC AMC", "Insurance Premium - LIC"]
_EMI_LENDERS = ["HDFC Bank - Car Loan EMI", "Bajaj Finserv - Consumer Loan EMI"]

_MIN_BUFFER = Decimal("500.00")  # never let the running balance dip below this

# customer_id -> (starting balance ~60 days ago, monthly salary credit)
_CUSTOMER_SEED: dict[str, tuple[Decimal, Decimal]] = {
    "CUST001": (Decimal("32000.00"), Decimal("35000.00")),
    "CUST002": (Decimal("70000.00"), Decimal("62000.00")),
    "CUST003": (Decimal("500000.00"), Decimal("250000.00")),
    "CUST004": (Decimal("35000.00"), Decimal("48000.00")),
    "CUST005": (Decimal("2000000.00"), Decimal("400000.00")),
}


def _generate_for_customer(customer_id: str, start_balance: Decimal, salary: Decimal) -> list[Transaction]:
    rng = random.Random(customer_id)  # deterministic per customer
    today = date(2026, 9, 11)
    num_debits = rng.randint(28, 48)  # + 2 guaranteed salary credits = 30-50 total

    # Two guaranteed salary credits, roughly a month apart
    salary_offsets = [58, 28]
    debit_offsets = rng.sample(
        [d for d in range(1, 61) if d not in salary_offsets], k=num_debits
    )

    events: list[tuple[int, str]] = [(o, "salary") for o in salary_offsets]
    events += [(o, "debit") for o in debit_offsets]
    events.sort(key=lambda e: -e[0])  # oldest (largest offset) first

    balance = start_balance
    transactions: list[Transaction] = []

    for i, (day_offset, kind) in enumerate(events):
        txn_date = today - timedelta(days=day_offset)

        if kind == "salary":
            amount = salary
            balance += amount
            transactions.append(
                Transaction(
                    transaction_id=f"{customer_id}-TXN{i + 1:03d}",
                    customer_id=customer_id,
                    date=txn_date,
                    type=TransactionType.SALARY_CREDIT,
                    direction=TransactionDirection.CREDIT,
                    description="Salary Credit",
                    amount=amount,
                    balance_after=balance,
                )
            )
            continue

        txn_type = rng.choices(
            [
                TransactionType.UPI,
                TransactionType.NEFT,
                TransactionType.IMPS,
                TransactionType.ATM_WITHDRAWAL,
                TransactionType.POS_PURCHASE,
                TransactionType.EMI_DEBIT,
            ],
            weights=[35, 10, 10, 15, 25, 5],
        )[0]

        if txn_type == TransactionType.UPI:
            merchant = rng.choice(_MERCHANTS_UPI)
            amount = Decimal(rng.randint(50, 2000))
            desc = f"UPI - {merchant}"
        elif txn_type == TransactionType.NEFT:
            merchant = rng.choice(_NEFT_PARTIES)
            amount = Decimal(rng.randint(2000, 25000))
            desc = f"NEFT - {merchant}"
        elif txn_type == TransactionType.IMPS:
            amount = Decimal(rng.randint(500, 10000))
            desc = "IMPS Transfer"
        elif txn_type == TransactionType.ATM_WITHDRAWAL:
            amount = Decimal(rng.choice([500, 1000, 2000, 5000, 10000]))
            desc = "ATM Withdrawal"
        elif txn_type == TransactionType.POS_PURCHASE:
            merchant = rng.choice(_MERCHANTS_POS)
            amount = Decimal(rng.randint(200, 5000))
            desc = f"POS Purchase - {merchant}"
        else:  # EMI_DEBIT
            merchant = rng.choice(_EMI_LENDERS)
            amount = Decimal(rng.randint(3000, 20000))
            desc = merchant

        # Clamp so the running balance never dips below the minimum buffer.
        # Shrink (never drop) the transaction so every event produces a row
        # and the requested transaction count is always hit exactly.
        available = balance - _MIN_BUFFER
        if available > Decimal("10"):
            amount = min(amount, available)
        else:
            amount = min(Decimal(rng.randint(10, 100)), max(balance - Decimal("1"), Decimal("1")))

        balance -= amount
        transactions.append(
            Transaction(
                transaction_id=f"{customer_id}-TXN{i + 1:03d}",
                customer_id=customer_id,
                date=txn_date,
                type=txn_type,
                direction=TransactionDirection.DEBIT,
                description=desc,
                amount=amount,
                balance_after=balance,
            )
        )

    return transactions


TRANSACTIONS: dict[str, list[Transaction]] = {
    customer_id: _generate_for_customer(customer_id, start_balance, salary)
    for customer_id, (start_balance, salary) in _CUSTOMER_SEED.items()
}
