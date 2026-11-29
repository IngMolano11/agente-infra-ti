"""Herramienta propia 1: Calculadora determinista de Disponibilidad, SLA y Redundancia.

Implementada en Python puro (sin LLM interno), validada con Pydantic y diseñada
para devolver siempre un `ToolResult` estructurado sin lanzar excepciones no
controladas ante entradas inválidas o casos límite.
"""

from __future__ import annotations

import math
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from agent.schemas import ToolError, ToolResult

SECONDS_PER_DAY = 86_400.0
SECONDS_PER_MONTH_30D = 30.0 * SECONDS_PER_DAY  # 2,592,000 s (estándar SLA 30 días)
SECONDS_PER_YEAR_365D = 365.0 * SECONDS_PER_DAY  # 31,536,000 s (estándar SLA 365 días)

PERIOD_SECONDS: dict[str, float] = {
    "day": SECONDS_PER_DAY,
    "month": SECONDS_PER_MONTH_30D,
    "year": SECONDS_PER_YEAR_365D,
}

UNIT_MULTIPLIERS: dict[str, float] = {
    "seconds": 1.0,
    "minutes": 60.0,
    "hours": 3600.0,
}


def _reject_bool_and_non_finite(val: Any) -> float:
    if isinstance(val, bool):
        raise ValueError("No se aceptan valores booleanos como números.")
    try:
        num = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError("El valor debe ser numérico.") from exc
    if not math.isfinite(num):
        raise ValueError("El valor debe ser finito (no NaN ni infinito).")
    return num


def _format_duration(seconds: float) -> str:
    """Convierte segundos a una cadena legible (d, h, m, s)."""
    if seconds <= 0.0:
        return "0s"
    if seconds < 1.0:
        return f"{seconds * 1000:.2f} ms"
    days, rem = divmod(seconds, SECONDS_PER_DAY)
    hours, rem = divmod(rem, 3600.0)
    minutes, secs = divmod(rem, 60.0)
    parts: list[str] = []
    if days >= 1:
        parts.append(f"{int(days)}d")
    if hours >= 1:
        parts.append(f"{int(hours)}h")
    if minutes >= 1:
        parts.append(f"{int(minutes)}m")
    if secs > 0 or not parts:
        parts.append(f"{secs:.2f}s")
    return " ".join(parts)


def _compute_metrics_from_ratio(ratio: float) -> dict[str, Any]:
    """Calcula porcentaje, número de nueves y downtime permitido dado A en [0, 1]."""
    ratio = max(0.0, min(1.0, ratio))
    pct = ratio * 100.0
    unavailability = 1.0 - ratio

    if unavailability <= 0.0:
        nines: float | None = None
        nines_label = "infinito (100 % exacto, sin inactividad)"
    elif ratio <= 0.0:
        nines = 0.0
        nines_label = "0.00 nueves"
    else:
        nines = round(-math.log10(unavailability), 4)
        nines_label = f"{nines:.2f} nueves"

    day_s = unavailability * SECONDS_PER_DAY
    month_s = unavailability * SECONDS_PER_MONTH_30D
    year_s = unavailability * SECONDS_PER_YEAR_365D

    return {
        "availability_pct": round(pct, 6),
        "nines": nines,
        "nines_label": nines_label,
        "downtime_per_day_seconds": round(day_s, 4),
        "downtime_per_day_human": _format_duration(day_s),
        "downtime_per_month_30d_seconds": round(month_s, 4),
        "downtime_per_month_30d_minutes": round(month_s / 60.0, 4),
        "downtime_per_month_30d_human": _format_duration(month_s),
        "downtime_per_year_365d_seconds": round(year_s, 4),
        "downtime_per_year_365d_minutes": round(year_s / 60.0, 4),
        "downtime_per_year_365d_hours": round(year_s / 3600.0, 4),
        "downtime_per_year_365d_human": _format_duration(year_s),
        "basis": "Mes = 30 días (2,592,000 s); Año = 365 días (31,536,000 s)",
    }


class AvailabilityArgs(BaseModel):
    """Esquema de validación de argumentos para la calculadora de disponibilidad/SLA."""

    model_config = ConfigDict(extra="forbid")

    operation: Literal[
        "sla_downtime",
        "required_availability",
        "series",
        "parallel",
        "replicas",
    ] = Field(description="Operación de cálculo de disponibilidad a ejecutar.")

    availability_pct: float | None = Field(
        default=None,
        description="Disponibilidad porcentual entre 0 y 100 (para sla_downtime y replicas).",
    )
    availabilities_pct: list[float] | None = Field(
        default=None,
        description="Lista de disponibilidades porcentuales entre 0 y 100 (para series y parallel).",
    )
    replicas: int | None = Field(
        default=None,
        description="Número de réplicas activas en paralelo entre 1 y 1000 (para replicas).",
    )
    downtime_value: float | None = Field(
        default=None,
        description="Tiempo máximo de inactividad permitido >= 0 (para required_availability).",
    )
    downtime_unit: Literal["seconds", "minutes", "hours"] | None = Field(
        default=None,
        description="Unidad de downtime_value: seconds, minutes o hours.",
    )
    period: Literal["day", "month", "year"] | None = Field(
        default=None,
        description="Periodo de referencia: day, month (30d) o year (365d).",
    )

    @field_validator("availability_pct", mode="before")
    @classmethod
    def _validate_pct(cls, v: Any) -> float | None:
        if v is None:
            return None
        num = _reject_bool_and_non_finite(v)
        if not (0.0 <= num <= 100.0):
            raise ValueError("availability_pct debe estar en el rango [0, 100].")
        return num

    @field_validator("availabilities_pct", mode="before")
    @classmethod
    def _validate_pct_list(cls, v: Any) -> list[float] | None:
        if v is None:
            return None
        if not isinstance(v, list) or len(v) == 0:
            raise ValueError("availabilities_pct debe ser una lista no vacía de porcentajes.")
        if len(v) > 100:
            raise ValueError("availabilities_pct admite un máximo de 100 componentes.")
        parsed: list[float] = []
        for item in v:
            num = _reject_bool_and_non_finite(item)
            if not (0.0 <= num <= 100.0):
                raise ValueError(
                    f"Cada disponibilidad debe estar en [0, 100]; se recibió {num}."
                )
            parsed.append(num)
        return parsed

    @field_validator("replicas", mode="before")
    @classmethod
    def _validate_replicas(cls, v: Any) -> int | None:
        if v is None:
            return None
        if isinstance(v, bool) or not isinstance(v, int):
            raise ValueError("replicas debe ser un número entero.")
        if not (1 <= v <= 1000):
            raise ValueError("replicas debe estar entre 1 y 1000.")
        return v

    @field_validator("downtime_value", mode="before")
    @classmethod
    def _validate_downtime(cls, v: Any) -> float | None:
        if v is None:
            return None
        num = _reject_bool_and_non_finite(v)
        if num < 0.0:
            raise ValueError("downtime_value no puede ser negativo.")
        return num


class AvailabilityTool:
    """Calculadora de disponibilidad, SLA, serie, paralelo, N réplicas y downtime."""

    name = "availability"
    description = (
        "Calcula disponibilidad y SLA: downtime permitido a partir de un porcentaje "
        "(sla_downtime), porcentaje requerido a partir de un downtime máximo "
        "(required_availability), disponibilidad en serie (series), en paralelo "
        "(parallel) y con N réplicas idénticas (replicas)."
    )
    args_schema = AvailabilityArgs

    def run(self, args: dict[str, Any] | None) -> ToolResult:
        """Ejecuta el cálculo validando entradas y devolviendo siempre `ToolResult`."""
        raw_args = args if isinstance(args, dict) else {}
        if not isinstance(args, dict) or not raw_args:
            return ToolResult(
                ok=False,
                tool_name=self.name,
                inputs=raw_args,
                error=ToolError(
                    code="MISSING_REQUIRED_FIELD",
                    message=(
                        "Faltan los parámetros del cálculo de disponibilidad "
                        "(al menos `operation` y los valores numéricos requeridos)."
                    ),
                ),
            )

        try:
            parsed = AvailabilityArgs.model_validate(raw_args)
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

        if op == "sla_downtime":
            if parsed.availability_pct is None:
                return self._missing(op, raw_args, "availability_pct")
            data = _compute_metrics_from_ratio(parsed.availability_pct / 100.0)
            return ToolResult(ok=True, tool_name=self.name, operation=op, inputs=raw_args, data=data)

        if op == "required_availability":
            if parsed.downtime_value is None:
                return self._missing(op, raw_args, "downtime_value")
            unit = parsed.downtime_unit or "minutes"
            period = parsed.period or "year"
            downtime_s = parsed.downtime_value * UNIT_MULTIPLIERS[unit]
            period_s = PERIOD_SECONDS[period]
            if downtime_s > period_s:
                return ToolResult(
                    ok=False,
                    tool_name=self.name,
                    operation=op,
                    inputs=raw_args,
                    error=ToolError(
                        code="OUT_OF_RANGE",
                        message=(
                            f"El downtime solicitado ({downtime_s:.2f} s) supera la duración "
                            f"total del periodo '{period}' ({period_s:.0f} s)."
                        ),
                    ),
                )
            ratio = 1.0 - (downtime_s / period_s)
            data = _compute_metrics_from_ratio(ratio)
            data["input_downtime_seconds"] = round(downtime_s, 4)
            data["input_period"] = period
            return ToolResult(ok=True, tool_name=self.name, operation=op, inputs=raw_args, data=data)

        if op == "series":
            if not parsed.availabilities_pct:
                return self._missing(op, raw_args, "availabilities_pct")
            ratio = 1.0
            for pct in parsed.availabilities_pct:
                ratio *= pct / 100.0
            data = _compute_metrics_from_ratio(ratio)
            data["component_count"] = len(parsed.availabilities_pct)
            data["components_pct"] = parsed.availabilities_pct
            data["formula"] = "A_serie = prod(A_i)"
            return ToolResult(ok=True, tool_name=self.name, operation=op, inputs=raw_args, data=data)

        if op == "parallel":
            if not parsed.availabilities_pct:
                return self._missing(op, raw_args, "availabilities_pct")
            unavail_prod = 1.0
            for pct in parsed.availabilities_pct:
                unavail_prod *= 1.0 - (pct / 100.0)
            ratio = 1.0 - unavail_prod
            data = _compute_metrics_from_ratio(ratio)
            data["component_count"] = len(parsed.availabilities_pct)
            data["components_pct"] = parsed.availabilities_pct
            data["formula"] = "A_paralelo = 1 - prod(1 - A_i)"
            return ToolResult(ok=True, tool_name=self.name, operation=op, inputs=raw_args, data=data)

        if op == "replicas":
            if parsed.availability_pct is None:
                return self._missing(op, raw_args, "availability_pct")
            if parsed.replicas is None:
                return self._missing(op, raw_args, "replicas")
            single_ratio = parsed.availability_pct / 100.0
            combined_ratio = 1.0 - ((1.0 - single_ratio) ** parsed.replicas)
            data = _compute_metrics_from_ratio(combined_ratio)
            data["single_replica_pct"] = parsed.availability_pct
            data["replicas"] = parsed.replicas
            data["formula"] = "A_N = 1 - (1 - A)^N"
            return ToolResult(ok=True, tool_name=self.name, operation=op, inputs=raw_args, data=data)

        return ToolResult(
            ok=False,
            tool_name=self.name,
            operation=str(op),
            inputs=raw_args,
            error=ToolError(code="INVALID_OPERATION", message=f"Operación no soportada: {op}"),
        )

    def _missing(self, op: str, raw_args: dict[str, Any], field_name: str) -> ToolResult:
        return ToolResult(
            ok=False,
            tool_name=self.name,
            operation=op,
            inputs=raw_args,
            error=ToolError(
                code="MISSING_REQUIRED_FIELD",
                message=f"Falta el parámetro obligatorio '{field_name}' para la operación '{op}'.",
            ),
        )
