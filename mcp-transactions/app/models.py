from datetime import date
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel


class TransactionType(str, Enum):
    UPI = "upi"
    NEFT = "neft"
    IMPS = "imps"
    ATM_WITHDRAWAL = "atm_withdrawal"
    POS_PURCHASE = "pos_purchase"
    SALARY_CREDIT = "salary_credit"
    EMI_DEBIT = "emi_debit"


class TransactionDirection(str, Enum):
    CREDIT = "credit"
    DEBIT = "debit"


class Transaction(BaseModel):
    transaction_id: str
    customer_id: str
    date: date
    type: TransactionType
    direction: TransactionDirection
    description: str
    amount: Decimal
    balance_after: Decimal
    currency: str = "INR"


class Statement(BaseModel):
    customer_id: str
    period_start: date
    period_end: date
    opening_balance: Decimal
    closing_balance: Decimal
    transactions: list[Transaction]
