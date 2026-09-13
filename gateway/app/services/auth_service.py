from enum import Enum

from pydantic import BaseModel


class Permission(str, Enum):
    VIEW_BALANCE = "view_balance"
    VIEW_TRANSACTIONS = "view_transactions"
    REQUEST_STATEMENT = "request_statement"
    CHANGE_ADDRESS = "change_address"
    REQUEST_CHEQUE_BOOK = "request_cheque_book"
    UPDATE_KYC = "update_kyc"


class CustomerTier(str, Enum):
    BASIC = "basic"
    STANDARD = "standard"
    PREMIUM = "premium"


class AuthContext(BaseModel):
    customer_id: str
    tier: CustomerTier
    permissions: set[Permission]


TIER_PERMISSIONS: dict[CustomerTier, set[Permission]] = {
    CustomerTier.BASIC: {Permission.VIEW_BALANCE, Permission.VIEW_TRANSACTIONS},
    CustomerTier.STANDARD: {
        Permission.VIEW_BALANCE,
        Permission.VIEW_TRANSACTIONS,
        Permission.REQUEST_STATEMENT,
        Permission.CHANGE_ADDRESS,
    },
    CustomerTier.PREMIUM: set(Permission),  # all permissions
}


class PermissionDeniedError(Exception):
    """Raised when a customer's tier doesn't include a required permission."""

    def __init__(self, required: Permission, tier: CustomerTier) -> None:
        self.required = required
        self.tier = tier
        super().__init__(f"Tier '{tier.value}' does not include permission '{required.value}'")


def check_permission(auth: AuthContext, required: Permission) -> None:
    """Raises PermissionDeniedError if the customer's tier doesn't include `required`."""
    if required not in auth.permissions:
        raise PermissionDeniedError(required, auth.tier)


def build_auth_context(customer_id: str, tier: CustomerTier) -> AuthContext:
    """Construct an AuthContext with the full permission set for the given tier."""
    return AuthContext(customer_id=customer_id, tier=tier, permissions=TIER_PERMISSIONS[tier])
