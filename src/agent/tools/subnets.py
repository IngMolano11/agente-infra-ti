"""Herramienta propia 2: Calculadora determinista de Subredes IPv4, CIDR y VLSM.

Contrastada contra `ipaddress` de la biblioteca estándar de Python. Valida
estrictamente formatos y rangos, contempla RFC 3021 (/31), /32 y /0, y nunca
propaga excepciones sin controlar.
"""

from __future__ import annotations

import ipaddress
import math
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from agent.schemas import ToolError, ToolResult

MAX_SUBNET_ROWS_IN_OUTPUT = 16


def _describe_network(net: ipaddress.IPv4Network) -> dict[str, Any]:
    """Genera el resumen técnico completo de una red IPv4 contemplando /0, /31 y /32."""
    total = net.num_addresses
    prefix = net.prefixlen

    if prefix == 32:
        usable = 1
        first_host: str | None = str(net.network_address)
        last_host: str | None = str(net.network_address)
        broadcast: str | None = None
        note = "Ruta de host único (/32): 1 dirección utilizable, sin broadcast."
    elif prefix == 31:
        # RFC 3021: enlaces punto a punto /31 usan ambas direcciones sin broadcast
        usable = 2
        first_host = str(net.network_address)
        last_host = str(net.broadcast_address)
        broadcast = None
        note = "Enlace punto a punto RFC 3021 (/31): 2 hosts utilizables, sin dirección de broadcast."
    else:
        usable = total - 2
        first_host = str(net.network_address + 1)
        last_host = str(net.broadcast_address - 1)
        broadcast = str(net.broadcast_address)
        note = "Red global /0 (todo el espacio IPv4)." if prefix == 0 else "Subred IPv4 estándar."

    return {
        "cidr": str(net),
        "network_address": str(net.network_address),
        "broadcast_address": broadcast,
        "netmask": str(net.netmask),
        "wildcard_mask": str(net.hostmask),
        "prefix_length": prefix,
        "total_addresses": total,
        "usable_hosts": usable,
        "first_usable_host": first_host,
        "last_usable_host": last_host,
        "is_private_rfc1918": net.is_private,
        "special_note": note,
    }


def _parse_ipv4_network(
    network: str | None, ip: str | None, netmask: str | None
) -> ipaddress.IPv4Network:
    """Construye un `IPv4Network` válido a partir de CIDR o de IP + máscara decimal."""
    if network and network.strip():
        raw = network.strip()
        if "/" not in raw:
            raise ValueError(
                f"La red '{raw}' debe incluir prefijo CIDR (ejemplo: 192.168.10.0/24)."
            )
        # Validación estricta: solo IPv4 (no IPv6)
        net = ipaddress.IPv4Network(raw, strict=False)
        return net

    if ip and netmask:
        ip_clean = ip.strip()
        mask_clean = netmask.strip()
        # Verifica IP válida y máscara contigua válida
        ipaddress.IPv4Address(ip_clean)
        net = ipaddress.IPv4Network(f"{ip_clean}/{mask_clean}", strict=False)
        return net

    raise ValueError(
        "Debes proporcionar `network` en formato CIDR (p. ej. '192.168.1.0/24') "
        "o bien `ip` junto con `netmask` (p. ej. '255.255.255.0')."
    )


class SubnetsArgs(BaseModel):
    """Esquema de validación para la calculadora de subredes IPv4/CIDR/VLSM."""

    model_config = ConfigDict(extra="forbid")

    operation: Literal["inspect", "split_count", "vlsm"] = Field(
        description="Operación: inspect (analizar CIDR), split_count (dividir en N) o vlsm."
    )
    network: str | None = Field(
        default=None,
        description="Red IPv4 en notación CIDR (p. ej. '10.0.0.0/24').",
    )
    ip: str | None = Field(
        default=None,
        description="Dirección IPv4 cuando se suministra separada de la máscara.",
    )
    netmask: str | None = Field(
        default=None,
        description="Máscara decimal contigua (p. ej. '255.255.255.0') o prefijo numérico.",
    )
    num_subnets: int | None = Field(
        default=None,
        description="Número deseado de subredes iguales (1 a 4096) para split_count.",
    )
    host_requirements: list[int] | None = Field(
        default=None,
        description="Lista de hosts útiles requeridos por subred para vlsm (p. ej. [100, 50, 12]).",
    )

    @field_validator("num_subnets", mode="before")
    @classmethod
    def _validate_num_subnets(cls, v: Any) -> int | None:
        if v is None:
            return None
        if isinstance(v, bool) or not isinstance(v, int):
            raise ValueError("num_subnets debe ser un número entero.")
        if not (1 <= v <= 4096):
            raise ValueError("num_subnets debe estar entre 1 y 4096.")
        return v

    @field_validator("host_requirements", mode="before")
    @classmethod
    def _validate_hosts(cls, v: Any) -> list[int] | None:
        if v is None:
            return None
        if not isinstance(v, list) or len(v) == 0:
            raise ValueError("host_requirements debe ser una lista no vacía de enteros positivos.")
        if len(v) > 64:
            raise ValueError("host_requirements admite un máximo de 64 subredes por cálculo.")
        out: list[int] = []
        for item in v:
            if isinstance(item, bool) or not isinstance(item, int):
                raise ValueError("Cada requisito de hosts en VLSM debe ser un entero.")
            if item < 1 or item > 2**32 - 2:
                raise ValueError(f"Requisito de hosts fuera de rango IPv4: {item}.")
            out.append(item)
        return out


class SubnetsTool:
    """Calculadora de subredes IPv4, CIDR, división fija y VLSM."""

    name = "subnets"
    description = (
        "Analiza redes IPv4/CIDR o IP+máscara (inspect: red, broadcast, rango de hosts, "
        "hosts útiles, máscara y wildcard), divide una red en N subredes iguales "
        "(split_count) o calcula asignación de subredes por hosts requeridos (vlsm)."
    )
    args_schema = SubnetsArgs

    def run(self, args: dict[str, Any] | None) -> ToolResult:
        """Ejecuta el cálculo IPv4 devolviendo siempre `ToolResult` sin excepciones."""
        raw_args = args if isinstance(args, dict) else {}
        if not isinstance(args, dict) or not raw_args:
            return ToolResult(
                ok=False,
                tool_name=self.name,
                inputs=raw_args,
                error=ToolError(
                    code="MISSING_REQUIRED_FIELD",
                    message=(
                        "Faltan los parámetros de red IPv4 (al menos `operation` y `network` "
                        "en formato CIDR, por ejemplo '192.168.10.0/24')."
                    ),
                ),
            )

        try:
            parsed = SubnetsArgs.model_validate(raw_args)
        except ValidationError as exc:
            first_msg = exc.errors()[0].get("msg", "Error de validación.")
            return ToolResult(
                ok=False,
                tool_name=self.name,
                operation=str(raw_args.get("operation", "")),
                inputs=raw_args,
                error=ToolError(
                    code="VALIDATION_ERROR",
                    message=first_msg,
                    details={"errors": [e.get("msg", "") for e in exc.errors()]},
                ),
            )

        op = parsed.operation
        try:
            base_net = _parse_ipv4_network(parsed.network, parsed.ip, parsed.netmask)
        except ValueError as exc:
            return ToolResult(
                ok=False,
                tool_name=self.name,
                operation=op,
                inputs=raw_args,
                error=ToolError(code="INVALID_NETWORK", message=str(exc)),
            )

        if op == "inspect":
            data = _describe_network(base_net)
            return ToolResult(ok=True, tool_name=self.name, operation=op, inputs=raw_args, data=data)

        if op == "split_count":
            if parsed.num_subnets is None:
                return ToolResult(
                    ok=False,
                    tool_name=self.name,
                    operation=op,
                    inputs=raw_args,
                    error=ToolError(
                        code="MISSING_REQUIRED_FIELD",
                        message="Falta el parámetro obligatorio `num_subnets` para dividir la red.",
                    ),
                )
            bits_needed = 0 if parsed.num_subnets == 1 else math.ceil(math.log2(parsed.num_subnets))
            new_prefix = base_net.prefixlen + bits_needed
            if new_prefix > 32:
                max_possible = 2 ** (32 - base_net.prefixlen)
                return ToolResult(
                    ok=False,
                    tool_name=self.name,
                    operation=op,
                    inputs=raw_args,
                    error=ToolError(
                        code="INSUFFICIENT_ADDRESS_SPACE",
                        message=(
                            f"No es posible dividir {base_net} en {parsed.num_subnets} subredes: "
                            f"requiere /{new_prefix} (> /32). Máximo posible: {max_possible}."
                        ),
                    ),
                )
            all_subnets = list(base_net.subnets(new_prefix=new_prefix))
            shown = [_describe_network(s) for s in all_subnets[:MAX_SUBNET_ROWS_IN_OUTPUT]]
            data = {
                "base_network": str(base_net),
                "requested_subnets": parsed.num_subnets,
                "actual_subnets_created": len(all_subnets),
                "spare_subnets": len(all_subnets) - parsed.num_subnets,
                "borrowed_bits": bits_needed,
                "new_prefix_length": new_prefix,
                "new_netmask": str(all_subnets[0].netmask),
                "usable_hosts_per_subnet": shown[0]["usable_hosts"],
                "subnets_shown": shown,
                "truncated": len(all_subnets) > MAX_SUBNET_ROWS_IN_OUTPUT,
            }
            return ToolResult(ok=True, tool_name=self.name, operation=op, inputs=raw_args, data=data)

        if op == "vlsm":
            if not parsed.host_requirements:
                return ToolResult(
                    ok=False,
                    tool_name=self.name,
                    operation=op,
                    inputs=raw_args,
                    error=ToolError(
                        code="MISSING_REQUIRED_FIELD",
                        message="Falta la lista `host_requirements` para el cálculo VLSM.",
                    ),
                )
            # Regla VLSM: ordenar de mayor a menor demanda de hosts para evitar fragmentación
            ordered_reqs = sorted(parsed.host_requirements, reverse=True)
            allocations: list[dict[str, Any]] = []
            cursor = int(base_net.network_address)
            base_end = int(base_net.broadcast_address)

            for req in ordered_reqs:
                # Menor bloque estándar 2^h tal que 2^h - 2 >= req (mínimo /30 con 2 hosts útiles)
                host_bits = max(2, math.ceil(math.log2(req + 2)))
                if host_bits > 32:
                    return self._space_error(op, raw_args, base_net, req)
                prefix = 32 - host_bits
                block_size = 1 << host_bits
                # Alinear al múltiplo del tamaño del bloque
                if cursor % block_size != 0:
                    cursor += block_size - (cursor % block_size)
                if cursor + block_size - 1 > base_end:
                    return self._space_error(op, raw_args, base_net, req)

                sub = ipaddress.IPv4Network((ipaddress.IPv4Address(cursor), prefix))
                info = _describe_network(sub)
                info["requested_hosts"] = req
                info["wasted_hosts"] = info["usable_hosts"] - req
                allocations.append(info)
                cursor += block_size

            used_addresses = sum(a["total_addresses"] for a in allocations)
            data = {
                "base_network": str(base_net),
                "base_total_addresses": base_net.num_addresses,
                "allocated_addresses": used_addresses,
                "remaining_addresses": base_net.num_addresses - used_addresses,
                "allocations": allocations,
            }
            return ToolResult(ok=True, tool_name=self.name, operation=op, inputs=raw_args, data=data)

        return ToolResult(
            ok=False,
            tool_name=self.name,
            operation=str(op),
            inputs=raw_args,
            error=ToolError(code="INVALID_OPERATION", message=f"Operación no soportada: {op}"),
        )

    def _space_error(
        self, op: str, raw_args: dict[str, Any], base_net: ipaddress.IPv4Network, req: int
    ) -> ToolResult:
        return ToolResult(
            ok=False,
            tool_name=self.name,
            operation=op,
            inputs=raw_args,
            error=ToolError(
                code="INSUFFICIENT_ADDRESS_SPACE",
                message=(
                    f"Espacio insuficiente en {base_net} ({base_net.num_addresses} direcciones) "
                    f"para asignar una subred VLSM de {req} hosts útiles."
                ),
            ),
        )
