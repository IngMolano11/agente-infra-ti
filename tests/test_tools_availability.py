"""Suite parametrizada (>=28 casos) para la herramienta `availability` incluyendo casos límite."""

from __future__ import annotations

import math

import pytest

from agent.tools import TOOLS
from agent.tools.availability import AvailabilityTool

tool = AvailabilityTool()


@pytest.mark.parametrize(
    ("pct", "expected_year_seconds", "expected_nines"),
    [
        (99.0, 315_360.0, 2.0),
        (99.9, 31_536.0, 3.0),
        (99.95, 15_768.0, 3.301),
        (99.99, 3_153.6, 4.0),
        (99.999, 315.36, 5.0),
        (99.9999, 31.536, 6.0),
        (50.0, 15_768_000.0, 0.301),
        (0.0, 31_536_000.0, 0.0),
    ],
)
def test_sla_downtime_standard_and_boundaries(
    pct: float, expected_year_seconds: float, expected_nines: float
) -> None:
    res = tool.run({"operation": "sla_downtime", "availability_pct": pct})
    assert res.ok is True
    assert res.data is not None
    assert math.isclose(res.data["downtime_per_year_365d_seconds"], expected_year_seconds, rel_tol=1e-4)
    assert math.isclose(res.data["nines"], expected_nines, abs_tol=1e-3)


def test_sla_downtime_exact_100_percent() -> None:
    res = tool.run({"operation": "sla_downtime", "availability_pct": 100.0})
    assert res.ok is True
    assert res.data is not None
    assert res.data["downtime_per_year_365d_seconds"] == 0.0
    assert res.data["nines"] is None
    assert "infinito" in res.data["nines_label"]


@pytest.mark.parametrize(
    ("downtime_val", "unit", "period", "expected_pct"),
    [
        (525.6, "minutes", "year", 99.9),
        (5.256, "minutes", "year", 99.999),
        (43.2, "minutes", "month", 99.9),
        (0.0, "seconds", "year", 100.0),
        (24.0, "hours", "day", 0.0),
        (1.0, "hours", "day", 95.833333),
    ],
)
def test_required_availability_inverse(
    downtime_val: float, unit: str, period: str, expected_pct: float
) -> None:
    res = tool.run(
        {
            "operation": "required_availability",
            "downtime_value": downtime_val,
            "downtime_unit": unit,
            "period": period,
        }
    )
    assert res.ok is True
    assert res.data is not None
    assert math.isclose(res.data["availability_pct"], expected_pct, abs_tol=1e-4)


@pytest.mark.parametrize(
    ("components", "expected_pct"),
    [
        ([99.9, 99.9], 99.8001),
        ([99.0, 99.0, 99.0], 97.0299),
        ([100.0, 99.5], 99.5),
        ([99.9, 0.0], 0.0),
    ],
)
def test_series_availability(components: list[float], expected_pct: float) -> None:
    res = tool.run({"operation": "series", "availabilities_pct": components})
    assert res.ok is True
    assert res.data is not None
    assert math.isclose(res.data["availability_pct"], expected_pct, abs_tol=1e-4)


@pytest.mark.parametrize(
    ("components", "expected_pct"),
    [
        ([99.0, 99.0], 99.99),
        ([99.9, 99.9], 99.9999),
        ([90.0, 90.0, 90.0], 99.9),
        ([100.0, 50.0], 100.0),
    ],
)
def test_parallel_availability(components: list[float], expected_pct: float) -> None:
    res = tool.run({"operation": "parallel", "availabilities_pct": components})
    assert res.ok is True
    assert res.data is not None
    assert math.isclose(res.data["availability_pct"], expected_pct, abs_tol=1e-4)


@pytest.mark.parametrize(
    ("single_pct", "replicas", "expected_pct"),
    [
        (99.0, 1, 99.0),
        (99.0, 2, 99.99),
        (99.0, 3, 99.9999),
        (95.0, 2, 99.75),
    ],
)
def test_replicas_availability(single_pct: float, replicas: int, expected_pct: float) -> None:
    res = tool.run({"operation": "replicas", "availability_pct": single_pct, "replicas": replicas})
    assert res.ok is True
    assert res.data is not None
    assert math.isclose(res.data["availability_pct"], expected_pct, abs_tol=1e-4)


@pytest.mark.parametrize(
    ("payload", "expected_code"),
    [
        (None, "MISSING_REQUIRED_FIELD"),
        ({}, "MISSING_REQUIRED_FIELD"),
        ({"operation": "unknown"}, "VALIDATION_ERROR"),
        ({"operation": "sla_downtime"}, "MISSING_REQUIRED_FIELD"),
        ({"operation": "sla_downtime", "availability_pct": -0.1}, "VALIDATION_ERROR"),
        ({"operation": "sla_downtime", "availability_pct": 100.01}, "VALIDATION_ERROR"),
        ({"operation": "sla_downtime", "availability_pct": "noventa"}, "VALIDATION_ERROR"),
        ({"operation": "sla_downtime", "availability_pct": True}, "VALIDATION_ERROR"),
        ({"operation": "sla_downtime", "availability_pct": float("nan")}, "VALIDATION_ERROR"),
        ({"operation": "sla_downtime", "availability_pct": float("inf")}, "VALIDATION_ERROR"),
        ({"operation": "series", "availabilities_pct": []}, "VALIDATION_ERROR"),
        ({"operation": "parallel", "availabilities_pct": [99.9, 105.0]}, "VALIDATION_ERROR"),
        ({"operation": "replicas", "availability_pct": 99.0, "replicas": 0}, "VALIDATION_ERROR"),
        ({"operation": "replicas", "availability_pct": 99.0, "replicas": -2}, "VALIDATION_ERROR"),
        ({"operation": "replicas", "availability_pct": 99.0, "replicas": 9999}, "VALIDATION_ERROR"),
        (
            {
                "operation": "required_availability",
                "downtime_value": -5,
                "downtime_unit": "minutes",
                "period": "day",
            },
            "VALIDATION_ERROR",
        ),
        (
            {
                "operation": "required_availability",
                "downtime_value": 25,
                "downtime_unit": "hours",
                "period": "day",
            },
            "OUT_OF_RANGE",
        ),
    ],
)
def test_availability_invalid_inputs_never_raise(payload: dict | None, expected_code: str) -> None:
    res = TOOLS["availability"].run(payload)
    assert res.ok is False
    assert res.error is not None
    assert res.error.code == expected_code
