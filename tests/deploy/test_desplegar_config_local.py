# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_desplegar_config_local.py
"""Config local y --verificar-despues de desplegar-produccion.sh (#494). Sin red ni servidor."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from tests.deploy.test_desplegar_produccion import HOST, SHA_INSTALADOR, Entorno, _correr
from tests.deploy.test_desplegar_produccion import entorno as entorno

VERIFICAR_DOBLE = """#!/bin/bash
echo "$*" >> "{log}"
n=$(wc -l < "{log}")
[ "$n" -eq 1 ] && exit "${{FAKE_VS_BASE:-0}}"
exit "${{FAKE_VS_POST:-0}}"
"""


def _config(e: Entorno, contenido: str, modo: int = 0o600) -> Path:
    ruta = e.base / "despliegue.env"
    ruta.write_text(contenido, encoding="utf-8")
    ruta.chmod(modo)
    return ruta


def _sin_argumentos(e: Entorno, *extra: str) -> subprocess.CompletedProcess[str]:
    """Corre el script sin --llave, --host, etc.: todo viene del archivo (modo --artefacto-ci)."""
    return subprocess.run(
        [str(e.clon / "scripts" / "desplegar-produccion.sh"), "--artefacto-ci", *extra],
        capture_output=True,
        text=True,
        input="DESPLEGAR\n",
        cwd=e.clon,
        timeout=120,
        check=False,
        env={
            **os.environ,
            "PATH": f"{e.bin}:{os.environ['PATH']}",
            "FAKE_RUNS": '[{"databaseId": 1, "conclusion": "success", "event": "push", '
            '"headBranch": "main"}]',
            "FAKE_ARTEFACTO": str(_artefacto_de(e)),
        },
    )


def _artefacto_de(e: Entorno) -> Path:
    from tests.deploy.test_desplegar_produccion import _artefacto

    return _artefacto(e, e.c2)


def _contenido_valido(e: Entorno) -> str:
    return (
        f"HOST={HOST}\nPUERTO=22\nLLAVE={e.llave}\nKNOWN_HOSTS={e.known}\n"
        f"SHA256_INSTALADOR={SHA_INSTALADOR}\n"
    )


def test_todo_sale_del_archivo_de_configuracion(entorno: Entorno) -> None:
    ruta = _config(entorno, "# comentario\n\n" + _contenido_valido(entorno))
    resultado = _sin_argumentos(entorno, "--config", str(ruta))
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert f"deploy-madypack@{HOST}:22" in resultado.stdout
    assert "LLAVE FALSA" not in resultado.stdout + resultado.stderr  # nunca imprime la llave


def test_la_linea_de_comandos_manda_sobre_el_archivo(entorno: Entorno) -> None:
    ruta = _config(entorno, _contenido_valido(entorno).replace(f"HOST={HOST}", "HOST=otro.test"))
    resultado = _sin_argumentos(entorno, "--config", str(ruta), "--host", HOST)
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert f"deploy-madypack@{HOST}:22" in resultado.stdout


def test_un_archivo_con_permisos_abiertos_se_rechaza(entorno: Entorno) -> None:
    ruta = _config(entorno, _contenido_valido(entorno), modo=0o644)
    resultado = _sin_argumentos(entorno, "--config", str(ruta))
    assert resultado.returncode == 2 and "modo 600" in resultado.stderr


def test_una_linea_desconocida_se_rechaza_y_no_se_ejecuta(entorno: Entorno) -> None:
    marca = entorno.base / "ejecutado"
    ruta = _config(entorno, _contenido_valido(entorno) + f"$(touch {marca})\nTOKEN=abc\n")
    resultado = _sin_argumentos(entorno, "--config", str(ruta))
    assert resultado.returncode == 2 and "línea no válida" in resultado.stderr
    assert not marca.exists()


def _con_verificador(e: Entorno) -> Path:
    log = e.base / "verificar.log"
    doble = e.clon / "scripts" / "verificar-sitio.sh"
    doble.write_text(VERIFICAR_DOBLE.format(log=log), encoding="utf-8")
    doble.chmod(0o755)
    return log


def test_verificar_despues_corre_la_linea_base_y_la_verificacion_posterior(
    entorno: Entorno,
) -> None:
    log = _con_verificador(entorno)
    resultado = _correr(entorno, "--verificar-despues", "--url-sitio", "https://sitio.test")
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert log.read_text().splitlines() == [
        "https://sitio.test --produccion --linea-base",
        "https://sitio.test --produccion",
    ]


def test_si_la_linea_base_falla_no_se_envia_nada(entorno: Entorno) -> None:
    _con_verificador(entorno)
    resultado = _correr(entorno, "--verificar-despues", FAKE_VS_BASE="1")
    assert resultado.returncode == 2 and "línea base" in resultado.stderr
    assert not entorno.log_ssh.exists()


def test_si_falla_la_verificacion_posterior_sale_con_4(entorno: Entorno) -> None:
    _con_verificador(entorno)
    resultado = _correr(entorno, "--verificar-despues", FAKE_VS_POST="1")
    assert resultado.returncode == 4 and "FALLÓ" in resultado.stderr
    assert entorno.log_ssh.exists()  # se desplegó: la decisión de rollback queda para el dueño
