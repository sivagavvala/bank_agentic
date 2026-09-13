"""Hardcoded dummy account data for the banking agentic POC."""

from decimal import Decimal

from app.models import Account, AccountType, CustomerTier

ACCOUNTS: dict[str, Account] = {
    "CUST001": Account(
        customer_id="CUST001",
        customer_name="Rajesh Kumar",
        account_number="1234567890",
        account_type=AccountType.SAVINGS,
        tier=CustomerTier.BASIC,
        balance=Decimal("45230.50"),
    ),
    "CUST002": Account(
        customer_id="CUST002",
        customer_name="Priya Sharma",
        account_number="2345678901",
        account_type=AccountType.SAVINGS,
        tier=CustomerTier.STANDARD,
        balance=Decimal("182450.00"),
    ),
    "CUST003": Account(
        customer_id="CUST003",
        customer_name="Amit Patel",
        account_number="3456789012",
        account_type=AccountType.CURRENT,
        tier=CustomerTier.PREMIUM,
        balance=Decimal("1234567.89"),
    ),
    "CUST004": Account(
        customer_id="CUST004",
        customer_name="Sneha Reddy",
        account_number="4567890123",
        account_type=AccountType.SAVINGS,
        tier=CustomerTier.STANDARD,
        balance=Decimal("67890.25"),
    ),
    "CUST005": Account(
        customer_id="CUST005",
        customer_name="Vikram Singh",
        account_number="5678901234",
        account_type=AccountType.CURRENT,
        tier=CustomerTier.PREMIUM,
        balance=Decimal("4567890.00"),
    ),
}
