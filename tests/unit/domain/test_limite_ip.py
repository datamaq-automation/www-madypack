# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/test_limite_ip.py
from __future__ import annotations

import pytest
from src.domain.cotizaciones.services import clave_de_limite


def test_ipv6_del_mismo_64_comparten_clave() -> None:
    assert clave_de_limite("2001:db8:1:2::1") == clave_de_limite("2001:db8:1:2:ffff::9")


def test_ipv6_de_distinto_64_no_comparten_clave() -> None:
    assert clave_de_limite("2001:db8:1:2::1") != clave_de_limite("2001:db8:1:3::1")


def test_la_clave_de_ipv6_es_la_red_64() -> None:
    assert clave_de_limite("2001:db8:1:2:abcd::7") == "2001:db8:1:2::/64"


@pytest.mark.parametrize("ip", ["203.0.113.7", "203.0.113.8"])
def test_ipv4_no_cambia(ip: str) -> None:
    assert clave_de_limite(ip) == ip


def test_ipv4_mapeada_se_trata_como_ipv4() -> None:
    assert clave_de_limite("::ffff:198.51.100.7") == "198.51.100.7"


@pytest.mark.parametrize("ip", ["desconocida", "", "testclient"])
def test_lo_que_no_es_ip_se_devuelve_tal_cual(ip: str) -> None:
    assert clave_de_limite(ip) == ip
