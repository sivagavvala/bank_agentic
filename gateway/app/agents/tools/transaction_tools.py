from typing import Any, ClassVar

from pydantic import BaseModel, Field

from app.agents.tools.base_mcp_tool import BaseMCPTool
from app.config import settings
from app.services.auth_service import Permission


class GetTransactionsArgs(BaseModel):
    limit: int = Field(default=10, ge=1, le=50, description="Number of recent transactions to return")


class GetTransactionsTool(BaseMCPTool):
    name: str = "get_transactions"
    description: str = "Get the authenticated customer's most recent transactions."
    args_schema: type = GetTransactionsArgs

    service_name: ClassVar[str] = "transactions"
    service_url: ClassVar[str] = settings.mcp_transactions_url
    required_permission: ClassVar[Permission] = Permission.VIEW_TRANSACTIONS

    def _call_mcp(self, limit: int = 10, **kwargs: Any) -> dict[str, Any]:
        return {
            "transactions": self._get(
                f"/transactions/{self.auth_context.customer_id}", params={"limit": limit}
            )
        }


class GetStatementArgs(BaseModel):
    days: int = Field(default=30, ge=1, le=60, description="Number of days to include in the statement")


class GetStatementTool(BaseMCPTool):
    name: str = "get_statement"
    description: str = "Get the authenticated customer's account statement for a given period."
    args_schema: type = GetStatementArgs

    service_name: ClassVar[str] = "transactions"
    service_url: ClassVar[str] = settings.mcp_transactions_url
    required_permission: ClassVar[Permission] = Permission.REQUEST_STATEMENT

    def _call_mcp(self, days: int = 30, **kwargs: Any) -> dict[str, Any]:
        return self._get(f"/statements/{self.auth_context.customer_id}", params={"days": days})
