"""Suite parametrizada (>=30 casos) para la herramienta `subnets` incluyendo /31, /32, /0 y VLSM."""

from __future__ import annotations

import ipaddress

import pytest

from agent.tools import TOOLS
from agent.tools.subnets import SubnetsTool

tool = SubnetsTool()


@pytest.mark.parametrize(
    ("cidr", "exp_net", "exp_bcast", "exp_usable", "exp_first", "exp_last", "exp_mask", "exp_wild"),
    [
        (
            "192.168.10.5/24",
            "192.168.10.0",
            "192.168.10.255",
            254,
            "192.168.10.1",
            "192.168.10.254",
            "255.255.255.0",
            "0.0.0.255",
        ),
        (
            "10.0.0.0/8",
            "10.0.0.0",
            "10.255.255.255",
            16_777_214,
            "10.0.0.1",
            "10.255.255.254",
            "255.0.0.0",
            "0.255.255.255",
        ),
        (
            "172.16.5.200/26",
            "172.16.5.192",
            "172.16.5.255",
            62,
            "172.16.5.193",
            "172.16.5.254",
            "255.255.255.192",
            "0.0.0.63",
        ),
        (
            "192.0.2.1/30",
            "192.0.2.0",
            "192.0.2.3",
            2,
            "192.0.2.1",
            "192.0.2.2",
            "255.255.255.252",
            "0.0.0.3",
        ),
        # Casos límite obligatorios: /31 (RFC 3021), /32 (host único) y /0 (todo IPv4)
        (
            "10.1.1.0/31",
            "10.1.1.0",
            None,
            2,
            "10.1.1.0",
            "10.1.1.1",
            "255.255.255.254",
            "0.0.0.1",
        ),
        (
            "203.0.113.7/32",
            "203.0.113.7",
            None,
            1,
            "203.0.113.7",
            "203.0.113.7",
            "255.255.255.255",
            "0.0.0.0",
        ),
        (
            "0.0.0.0/0",
            "0.0.0.0",
            "255.255.255.255",
            4_294_967_294,
            "0.0.0.1",
            "255.255.255.254",
            "0.0.0.0",
            "255.255.255.255",
        ),
    ],
)
def test_inspect_cross_checked_with_stdlib_ipaddress(
    cidr: str,
    exp_net: str,
    exp_bcast: str | None,
    exp_usable: int,
    exp_first: str,
    exp_last: str,
    exp_mask: str,
    exp_wild: str,
) -> None:
    res = tool.run({"operation": "inspect", "network": cidr})
    assert res.ok is True
    assert res.data is not None
    ref = ipaddress.IPv4Network(cidr, strict=False)
    assert res.data["network_address"] == exp_net == str(ref.network_address)
    assert res.data["broadcast_address"] == exp_bcast
    assert res.data["usable_hosts"] == exp_usable
    assert res.data["first_usable_host"] == exp_first
    assert res.data["last_usable_host"] == exp_last
    assert res.data["netmask"] == exp_mask == str(ref.netmask)
    assert res.data["wildcard_mask"] == exp_wild == str(ref.hostmask)


def test_inspect_ip_and_decimal_netmask() -> None:
    res = tool.run({"operation": "inspect", "ip": "192.168.50.33", "netmask": "255.255.255.224"})
    assert res.ok is True
    assert res.data is not None
    assert res.data["cidr"] == "192.168.50.32/27"
    assert res.data["usable_hosts"] == 30


@pytest.mark.parametrize(
    ("network", "num_subnets", "exp_prefix", "exp_created", "exp_usable"),
    [
        ("192.168.1.0/24", 1, 24, 1, 254),
        ("192.168.1.0/24", 4, 26, 4, 62),
        ("192.168.1.0/24", 5, 27, 8, 30),
        ("10.0.0.0/16", 64, 22, 64, 1022),
        ("192.168.1.0/30", 2, 31, 2, 2),
    ],
)
def test_split_count_valid(
    network: str, num_subnets: int, exp_prefix: int, exp_created: int, exp_usable: int
) -> None:
    res = tool.run({"operation": "split_count", "network": network, "num_subnets": num_subnets})
    assert res.ok is True
    assert res.data is not None
    assert res.data["new_prefix_length"] == exp_prefix
    assert res.data["actual_subnets_created"] == exp_created
    assert res.data["usable_hosts_per_subnet"] == exp_usable
    # Verifica no solapamiento entre subredes mostradas
    shown_nets = [ipaddress.IPv4Network(s["cidr"]) for s in res.data["subnets_shown"]]
    for i in range(len(shown_nets)):
        for j in range(i + 1, len(shown_nets)):
            assert not shown_nets[i].overlaps(shown_nets[j])


@pytest.mark.parametrize(
    ("network", "reqs", "exp_cidrs"),
    [
        (
            "192.168.10.0/24",
            [100, 50, 12, 2],
            ["192.168.10.0/25", "192.168.10.128/26", "192.168.10.192/28", "192.168.10.208/30"],
        ),
        (
            "10.10.0.0/24",
            [10, 60, 20],  # Desordenado: debe ordenarse descendentemente (60, 20, 10)
            ["10.10.0.0/26", "10.10.0.64/27", "10.10.0.96/28"],
        ),
    ],
)
def test_vlsm_allocations_non_overlapping(
    network: str, reqs: list[int], exp_cidrs: list[str]
) -> None:
    res = tool.run({"operation": "vlsm", "network": network, "host_requirements": reqs})
    assert res.ok is True
    assert res.data is not None
    got_cidrs = [a["cidr"] for a in res.data["allocations"]]
    assert got_cidrs == exp_cidrs
    # Valida no solapamiento y pertenencia a la red base
    base = ipaddress.IPv4Network(network)
    nets = [ipaddress.IPv4Network(c) for c in got_cidrs]
    for net in nets:
        assert net.subnet_of(base)
    for i in range(len(nets)):
        for j in range(i + 1, len(nets)):
            assert not nets[i].overlaps(nets[j])


@pytest.mark.parametrize(
    ("payload", "expected_code"),
    [
        (None, "MISSING_REQUIRED_FIELD"),
        ({}, "MISSING_REQUIRED_FIELD"),
        ({"operation": "bad_op", "network": "10.0.0.0/24"}, "VALIDATION_ERROR"),
        ({"operation": "inspect"}, "INVALID_NETWORK"),
        ({"operation": "inspect", "network": ""}, "INVALID_NETWORK"),
        ({"operation": "inspect", "network": "192.168.1.1"}, "INVALID_NETWORK"),
        ({"operation": "inspect", "network": "999.168.1.0/24"}, "INVALID_NETWORK"),
        ({"operation": "inspect", "network": "192.168.1.0/33"}, "INVALID_NETWORK"),
        ({"operation": "inspect", "network": "192.168.1.0/-1"}, "INVALID_NETWORK"),
        ({"operation": "inspect", "network": "2001:db8::/32"}, "INVALID_NETWORK"),
        (
            {"operation": "inspect", "ip": "192.168.1.1", "netmask": "255.0.255.0"},
            "INVALID_NETWORK",
        ),
        ({"operation": "split_count", "network": "192.168.1.0/24"}, "MISSING_REQUIRED_FIELD"),
        (
            {"operation": "split_count", "network": "192.168.1.0/24", "num_subnets": 0},
            "VALIDATION_ERROR",
        ),
        (
            {"operation": "split_count", "network": "192.168.1.0/30", "num_subnets": 8},
            "INSUFFICIENT_ADDRESS_SPACE",
        ),
        (
            {"operation": "split_count", "network": "192.168.1.0/32", "num_subnets": 2},
            "INSUFFICIENT_ADDRESS_SPACE",
        ),
        ({"operation": "vlsm", "network": "192.168.1.0/24"}, "MISSING_REQUIRED_FIELD"),
        (
            {"operation": "vlsm", "network": "192.168.1.0/24", "host_requirements": []},
            "VALIDATION_ERROR",
        ),
        (
            {"operation": "vlsm", "network": "192.168.1.0/24", "host_requirements": [0]},
            "VALIDATION_ERROR",
        ),
        (
            {"operation": "vlsm", "network": "192.168.1.0/24", "host_requirements": [200, 100]},
            "INSUFFICIENT_ADDRESS_SPACE",
        ),
    ],
)
def test_subnets_invalid_inputs_never_raise(payload: dict | None, expected_code: str) -> None:
    res = TOOLS["subnets"].run(payload)
    assert res.ok is False
    assert res.error is not None
    assert res.error.code == expected_code
