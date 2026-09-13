"""Hardcoded dummy service-request history for the banking agentic POC.

In-memory only: seeded with a few historical requests in various states,
and mutated at runtime as new requests come in via the POST endpoints.
"""

from datetime import datetime

from app.models import ServiceRequest, ServiceRequestStatus, ServiceRequestType

SERVICE_REQUESTS: dict[str, ServiceRequest] = {
    "SR-0001": ServiceRequest(
        request_id="SR-0001",
        customer_id="CUST002",
        request_type=ServiceRequestType.ADDRESS_CHANGE,
        status=ServiceRequestStatus.PENDING,
        created_at=datetime(2026, 9, 5, 10, 30),
        details={"new_address": "18 Residency Road, Bangalore, KA 560025"},
    ),
    "SR-0002": ServiceRequest(
        request_id="SR-0002",
        customer_id="CUST003",
        request_type=ServiceRequestType.CHEQUE_BOOK,
        status=ServiceRequestStatus.DISPATCHED,
        created_at=datetime(2026, 8, 28, 14, 15),
        details={"num_leaves": 50, "courier_tracking_id": "BLR482910IN"},
    ),
    "SR-0003": ServiceRequest(
        request_id="SR-0003",
        customer_id="CUST004",
        request_type=ServiceRequestType.CHEQUE_BOOK,
        status=ServiceRequestStatus.APPROVED,
        created_at=datetime(2026, 9, 8, 9, 0),
        details={"num_leaves": 25},
    ),
    "SR-0004": ServiceRequest(
        request_id="SR-0004",
        customer_id="CUST005",
        request_type=ServiceRequestType.KYC_UPDATE,
        status=ServiceRequestStatus.COMPLETED,
        created_at=datetime(2026, 8, 15, 16, 45),
        details={"document_type": "PAN", "document_number": "ABCDE1234F"},
    ),
}

_next_seq = len(SERVICE_REQUESTS) + 1


def next_request_id() -> str:
    global _next_seq
    request_id = f"SR-{_next_seq:04d}"
    _next_seq += 1
    return request_id
