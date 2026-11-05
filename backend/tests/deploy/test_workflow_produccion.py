"""Garantías del job desplegar-produccion de .github/workflows/ci.yml.

No hay PyYAML en el entorno de pruebas (ni conviene sumarlo al lock con hashes solo para esto): se
extrae el bloque del job por texto. Esto no ejecuta el workflow; fija lo que no puede cambiar sin
que alguien lo note: cuándo corre, qué secretos usa, a quién se conecta y cómo verifica el host.
"""

from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
CI = RAIZ / ".github" / "workflows" / "ci.yml"
SUDOERS_PRODUCCION = RAIZ / "deploy" / "sudoers.produccion.ejemplo"


def _workflow() -> str:
    return CI.read_text(encoding="utf-8")


def _job(nombre: str) -> str:
    """Texto del job: desde su clave hasta la siguiente clave de job (o el final del archivo)."""
    lineas = _workflow().splitlines()
    inicio = lineas.index(f"  {nombre}:")
    fin = next(
        (i for i in range(inicio + 1, len(lineas)) if re.match(r"^  [A-Za-z0-9_-]+:", lineas[i])),
        len(lineas),
    )
    return "\n".join(lineas[inicio:fin])


def test_corre_solo_en_push_a_main_y_con_el_interruptor_encendido() -> None:
    job = _job("desplegar-produccion")
    assert "needs: paquete" in job
    condicion = job.split("if: >-", 1)[1].split("runs-on:", 1)[0]
    for parte in (
        "github.event_name == 'push'",
        "github.ref == 'refs/heads/main'",
        "vars.PRODUCCION_DEPLOY_HABILITADO == 'true'",
    ):
        assert parte in condicion, f"falta en la condición: {parte}"


def test_usa_solo_secretos_de_produccion() -> None:
    job = _job("desplegar-produccion")
    assert set(re.findall(r"secrets\.(\w+)", job)) == {
        "PRODUCCION_SSH_KEY",
        "PRODUCCION_HOST_KEY",
        "PRODUCCION_HOST",
        "PRODUCCION_PORT",
    }
    assert "staging" not in job.lower(), "el job de producción no puede nombrar nada de staging"


def test_se_conecta_con_la_cuenta_que_autoriza_el_sudoers_de_produccion() -> None:
    destino = re.search(r'"([a-z-]+)@\$PRODUCCION_HOST"', _job("desplegar-produccion"))
    assert destino, "no se encontró el destino SSH"
    regla = re.search(r"^Defaults:(\S+) env_reset$", SUDOERS_PRODUCCION.read_text("utf-8"), re.M)
    assert regla
    assert destino.group(1) == regla.group(1) == "deploy-madypack"


def test_verifica_el_host_y_no_acepta_llaves_desconocidas() -> None:
    job = _job("desplegar-produccion")
    for opcion in ("StrictHostKeyChecking=yes", "BatchMode=yes", "IdentitiesOnly=yes"):
        assert opcion in job
    assert "StrictHostKeyChecking=no" not in _workflow()
    assert "UserKnownHostsFile" in job


def test_envia_exactamente_los_dos_archivos_que_espera_el_wrapper() -> None:
    job = _job("desplegar-produccion")
    assert 'tar -cf - "madypack-backend-${GITHUB_SHA}.tar.gz"' in job
    assert '"madypack-backend-${GITHUB_SHA}.tar.gz.sha256"' in job
    # El commit viaja como comando SSH: el wrapper exige 40 hexadecimales y el sudoers también.
    assert re.search(r'@\$PRODUCCION_HOST" "\$GITHUB_SHA"', job)


def test_la_llave_se_borra_siempre_y_nunca_se_imprime() -> None:
    job = _job("desplegar-produccion")
    paso = job.split("- name: Borrar la clave", 1)[1]
    assert "if: always()" in paso
    assert 'rm -rf "$RUNNER_TEMP/ssh"' in paso
    assert "set -x" not in _workflow()
    for linea in job.splitlines():
        if "PRODUCCION_SSH_KEY" in linea and "printf" in linea:
            assert '> "$RUNNER_TEMP/ssh/id_deploy"' in linea, "la llave solo se escribe al archivo"
        assert not re.search(r"\becho\b.*PRODUCCION_SSH_KEY", linea)


def test_permisos_minimos() -> None:
    assert re.search(r"permissions:\s*\n\s+contents: read", _job("desplegar-produccion"))


def test_todas_las_acciones_estan_fijadas_a_un_commit() -> None:
    usos = re.findall(r"^\s*-?\s*uses:\s*(\S+)", _workflow(), re.M)
    assert usos
    for uso in usos:
        assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", uso), f"acción sin fijar a un commit: {uso}"


def test_main_no_cancela_corridas_en_curso() -> None:
    """Cortar a mitad de un envío a producción no aporta nada: en main se encolan."""
    linea = next(
        linea for linea in _workflow().splitlines() if linea.startswith("  cancel-in-progress:")
    )
    assert "refs/heads/main" in linea
    assert "!=" in linea
