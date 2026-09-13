from decimal import Decimal
from enum import Enum

from pydantic import BaseModel


class AccountType(str, Enum):
    SAVINGS = "savings"
    CURRENT = "current"


class CustomerTier(str, Enum):
    BASIC = "basic"
    STANDARD = "standard"
    PREMIUM = "premium"


class Account(BaseModel):
    customer_id: str
    customer_name: str
    account_number: str
    account_type: AccountType
    tier: CustomerTier
    balance: Decimal
    currency: str = "INR"


class Balance(BaseModel):
    customer_id: str
    account_number: str
    balance: Decimal
    currency: str = "INR"
