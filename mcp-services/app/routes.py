from datetime import datetime

from fastapi import APIRouter, HTTPException

from app.dummy_data import SERVICE_REQUESTS, next_request_id
from app.models import (
    AddressChangeRequest,
    ChequeBookRequest,
    KYCUpdateRequest,
    ServiceRequest,
    ServiceRequestStatus,
    ServiceRequestType,
)

router = APIRouter()


@router.get("/service-requests/by-id/{request_id}", response_model=ServiceRequest)
def get_service_request(request_id: str) -> ServiceRequest:
    # Registered before /service-requests/{customer_id} so "by-id" isn't
    # swallowed as a customer_id path parameter.
    request = SERVICE_REQUESTS.get(request_id)
    if request is None:
        raise HTTPException(status_code=404, detail=f"No service request found with id {request_id}")
    return request


@router.get("/service-requests/{customer_id}", response_model=list[ServiceRequest])
def get_service_requests(customer_id: str) -> list[ServiceRequest]:
    requests = [r for r in SERVICE_REQUESTS.values() if r.customer_id == customer_id]
    return sorted(requests, key=lambda r: r.created_at, reverse=True)


@router.post("/address-change", response_model=ServiceRequest)
def request_address_change(body: AddressChangeRequest) -> ServiceRequest:
    request_id = next_request_id()
    request = ServiceRequest(
        request_id=request_id,
        customer_id=body.customer_id,
        request_type=ServiceRequestType.ADDRESS_CHANGE,
        status=ServiceRequestStatus.PENDING,
        created_at=datetime.now(),
        details={"new_address": body.new_address},
    )
    SERVICE_REQUESTS[request_id] = request
    return request


@router.post("/cheque-book", response_model=ServiceRequest)
def request_cheque_book(body: ChequeBookRequest) -> ServiceRequest:
    request_id = next_request_id()
    request = ServiceRequest(
        request_id=request_id,
        customer_id=body.customer_id,
        request_type=ServiceRequestType.CHEQUE_BOOK,
        status=ServiceRequestStatus.PENDING,
        created_at=datetime.now(),
        details={
            "num_leaves": body.num_leaves,
            "delivery_address": body.delivery_address,
        },
    )
    SERVICE_REQUESTS[request_id] = request
    return request


@router.post("/kyc-update", response_model=ServiceRequest)
def request_kyc_update(body: KYCUpdateRequest) -> ServiceRequest:
    request_id = next_request_id()
    request = ServiceRequest(
        request_id=request_id,
        customer_id=body.customer_id,
        request_type=ServiceRequestType.KYC_UPDATE,
        status=ServiceRequestStatus.PENDING,
        created_at=datetime.now(),
        details={
            "document_type": body.document_type,
            "document_number": body.document_number,
        },
    )
    SERVICE_REQUESTS[request_id] = request
    return request
