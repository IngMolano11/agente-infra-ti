"""Registro central de herramientas deterministas del agente."""

from __future__ import annotations

from typing import Any, Protocol

from agent.schemas import ToolResult
from agent.tools.availability import AvailabilityTool
from agent.tools.subnets import SubnetsTool


class AgentTool(Protocol):
    """Contrato común expuesto por cualquier herramienta registrada."""

    name: str
    description: str
    args_schema: Any

    def run(self, args: dict[str, Any] | None) -> ToolResult: ...


TOOLS: dict[str, AgentTool] = {
    "availability": AvailabilityTool(),
    "subnets": SubnetsTool(),
}


def describe_tools_for_router() -> str:
    """Genera una descripción compacta de herramientas y parámetros para el router."""
    return (
        "Herramientas disponibles:\n"
        "1) `availability`: cálculo de disponibilidad y SLA.\n"
        "   - operation='sla_downtime': {operation, availability_pct}\n"
        "   - operation='required_availability': {operation, downtime_value, downtime_unit ('seconds'|'minutes'|'hours'), period ('day'|'month'|'year')}\n"
        "   - operation='series': {operation, availabilities_pct: [float, ...]}\n"
        "   - operation='parallel': {operation, availabilities_pct: [float, ...]}\n"
        "   - operation='replicas': {operation, availability_pct, replicas: int}\n"
        "2) `subnets`: cálculo de subredes IPv4, CIDR y VLSM.\n"
        "   - operation='inspect': {operation, network: 'IP/prefijo'} o {operation, ip, netmask}\n"
        "   - operation='split_count': {operation, network: 'IP/prefijo', num_subnets: int}\n"
        "   - operation='vlsm': {operation, network: 'IP/prefijo', host_requirements: [int, ...]}\n"
    )


__all__ = ["TOOLS", "AgentTool", "AvailabilityTool", "SubnetsTool", "describe_tools_for_router"]
