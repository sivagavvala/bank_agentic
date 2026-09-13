from typing import Any, ClassVar

from app.agents.tools.base_mcp_tool import BaseMCPTool, EmptyArgsSchema
from app.config import settings
from app.services.auth_service import Permission


class GetBalanceTool(BaseMCPTool):
    name: str = "get_balance"
    description: str = "Get the current account balance for the authenticated customer. Takes no arguments."
    args_schema: type = EmptyArgsSchema

    service_name: ClassVar[str] = "accounts"
    service_url: ClassVar[str] = settings.mcp_accounts_url
    required_permission: ClassVar[Permission] = Permission.VIEW_BALANCE

    def _call_mcp(self, **kwargs: Any) -> dict[str, Any]:
        return self._get(f"/accounts/{self.auth_context.customer_id}/balance")


class GetAccountInfoTool(BaseMCPTool):
    name: str = "get_account_info"
    description: str = (
        "Get the authenticated customer's account details (account number, type, tier). Takes no arguments."
    )
    args_schema: type = EmptyArgsSchema

    service_name: ClassVar[str] = "accounts"
    service_url: ClassVar[str] = settings.mcp_accounts_url
    required_permission: ClassVar[Permission] = Permission.VIEW_BALANCE

    def _call_mcp(self, **kwargs: Any) -> dict[str, Any]:
        return self._get(f"/accounts/{self.auth_context.customer_id}")
