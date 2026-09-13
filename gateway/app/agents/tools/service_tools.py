from typing import Any, ClassVar

from pydantic import BaseModel, Field

from app.agents.tools.base_mcp_tool import BaseMCPTool
from app.config import settings
from app.services.auth_service import Permission


class ChangeAddressArgs(BaseModel):
    new_address: str = Field(min_length=5, max_length=500, description="The customer's new address")


class ChangeAddressTool(BaseMCPTool):
    name: str = "change_address"
    description: str = "Submit an address change request for the authenticated customer."
    args_schema: type = ChangeAddressArgs

    service_name: ClassVar[str] = "services"
    service_url: ClassVar[str] = settings.mcp_services_url
    required_permission: ClassVar[Permission] = Permission.CHANGE_ADDRESS

    def _call_mcp(self, new_address: str, **kwargs: Any) -> dict[str, Any]:
        return self._post(
            "/address-change",
            {"customer_id": self.auth_context.customer_id, "new_address": new_address},
        )


class RequestChequeBookArgs(BaseModel):
    num_leaves: int = Field(default=25, ge=25, le=100, description="Number of cheque leaves requested")


class RequestChequeBookTool(BaseMCPTool):
    name: str = "request_cheque_book"
    description: str = "Submit a cheque book request for the authenticated customer."
    args_schema: type = RequestChequeBookArgs

    service_name: ClassVar[str] = "services"
    service_url: ClassVar[str] = settings.mcp_services_url
    required_permission: ClassVar[Permission] = Permission.REQUEST_CHEQUE_BOOK

    def _call_mcp(self, num_leaves: int = 25, **kwargs: Any) -> dict[str, Any]:
        return self._post(
            "/cheque-book",
            {"customer_id": self.auth_context.customer_id, "num_leaves": num_leaves},
        )


class UpdateKYCArgs(BaseModel):
    document_type: str = Field(description="Type of KYC document, e.g. PAN, Aadhaar, Passport")
    document_number: str = Field(description="The document number")


class UpdateKYCTool(BaseMCPTool):
    name: str = "update_kyc"
    description: str = "Submit a KYC document update request for the authenticated customer."
    args_schema: type = UpdateKYCArgs

    service_name: ClassVar[str] = "services"
    service_url: ClassVar[str] = settings.mcp_services_url
    required_permission: ClassVar[Permission] = Permission.UPDATE_KYC

    def _call_mcp(self, document_type: str, document_number: str, **kwargs: Any) -> dict[str, Any]:
        return self._post(
            "/kyc-update",
            {
                "customer_id": self.auth_context.customer_id,
                "document_type": document_type,
                "document_number": document_number,
            },
        )
