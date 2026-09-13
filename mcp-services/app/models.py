from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class ServiceRequestType(str, Enum):
    ADDRESS_CHANGE = "address_change"
    CHEQUE_BOOK = "cheque_book"
    KYC_UPDATE = "kyc_update"


class ServiceRequestStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    DISPATCHED = "dispatched"
    REJECTED = "rejected"
    COMPLETED = "completed"


class ServiceRequest(BaseModel):
    request_id: str
    customer_id: str
    request_type: ServiceRequestType
    status: ServiceRequestStatus
    created_at: datetime
    details: dict[str, object]


class AddressChangeRequest(BaseModel):
    customer_id: str
    new_address: str = Field(min_length=5, max_length=500)


class ChequeBookRequest(BaseModel):
    customer_id: str
    num_leaves: int = Field(default=25, ge=25, le=100)
    delivery_address: str | None = None


class KYCUpdateRequest(BaseModel):
    customer_id: str
    document_type: str
    document_number: str
