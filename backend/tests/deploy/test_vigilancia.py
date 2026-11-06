"""Vigilancia externa de producción (deploy/vigilancia/): aviso por Telegram y unidades.
Sin red ni Telegram real: `curl` es un doble en una carpeta temporal que anota qué recibió.
Se prueba cuándo avisa y cuándo calla, que el token nunca viaja por argumentos, y que las
unidades coinciden con el script y con el LEEME."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

RAIZ_REPO = Path(__file__).resolve().parents[3]
VIGILANCIA = RAIZ_REPO / "deploy" / "vigilancia"
SCRIPT = VIGILANCIA / "vigilar.sh"
LEEME = RAIZ_REPO / "deploy" / "LEEME.md"
TOKEN = "123456:TOKEN-SECRETO-DE-PRUEBA"
CHAT = "424242"

CURL_DOBLE = """#!/bin/sh
# Anota los argumentos (uno por línea).
# Responde según FAKE_CAIDOS, FAKE_TELEGRAM_FALLA y FAKE_UPDATES.
{ printf '%s\\n' "$@"; echo '---'; } >> "$LOG_CURL"
cfg=""; prev=""
for a in "$@"; do
  [ "$prev" = "--config" ] && cfg="$a"
  prev="$a"
done
if [ -n "$cfg" ]; then
  url=$(cat "$cfg"); echo "$url" >> "$LOG_CONFIG"
  [ -n "${FAKE_TELEGRAM_FALLA:-}" ] && exit 22
  case "$url" in *getUpdates*) printf '%s' "${FAKE_UPDATES:-}" ;; esac
  exit 0
fi
for u in "$@"; do last="$u"; done
case "$last" in */api/medidas) nombre=api ;; *) nombre=portada ;; esac
codigo=200
for c in ${FAKE_CAIDOS:-}; do [ "$c" = "$nombre" ] && codigo=503; done
printf '%s' "$codigo"
"""


@dataclass
class Entorno:
    base: Path

    @property
    def estado(self) -> Path:
        return self.base / "estado"

    @property
    def copias(self) -> Path:
        return self.base / "copias"

    def correr(
        self, *args: str, quitar: tuple[str, ...] = (), **extra: str
    ) -> subprocess.CompletedProcess[str]:
        variables = {
            "PATH": f"{self.base / 'bin'}:/usr/bin:/bin",
            "TELEGRAM_TOKEN": TOKEN,
            "TELEGRAM_CHAT_ID": CHAT,
            "ESTADO_DIR": str(self.estado),
            "CARPETA_COPIAS": str(self.copias),
            "LOG_CURL": str(self.base / "curl.log"),
            "LOG_CONFIG": str(self.base / "config.log"),
            **extra,
        }
        for nombre in quitar:
            variables.pop(nombre)
        return subprocess.run(
            [str(SCRIPT), *args], env=variables, capture_output=True, text=True, check=False
        )

    def argumentos_de_curl(self) -> str:
        ruta = self.base / "curl.log"
        return ruta.read_text(encoding="utf-8") if ruta.exists() else ""

    def avisos(self) -> list[str]:
        """Textos enviados a Telegram, en orden."""
        return [
            linea.removeprefix("text=")
            for linea in self.argumentos_de_curl().splitlines()
            if linea.startswith("text=")
        ]

    def urls_de_telegram(self) -> list[str]:
        ruta = self.base / "config.log"
        return ruta.read_text(encoding="utf-8").splitlines() if ruta.exists() else []

    def contador(self) -> str:
        return (self.estado / "sitio.fallos").read_text(encoding="utf-8").strip()

    def copia(self, hace_horas: float, sufijo: str = "", extension: str = ".db.age") -> None:
        momento = datetime.now(UTC) - timedelta(hours=hace_horas)
        self.copias.mkdir(exist_ok=True)
        (self.copias / f"madypack-{momento:%Y%m%d-%H%M%S}{sufijo}{extension}").write_bytes(b"x")


@pytest.fixture
def entorno(tmp_path: Path) -> Entorno:
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    curl = bin_ / "curl"
    curl.write_text(CURL_DOBLE, encoding="utf-8")
    curl.chmod(0o755)
    return Entorno(tmp_path)


# --- sitio -------------------------------------------------------------------------------------


def test_sitio_sano_no_avisa_y_deja_el_contador_en_cero(entorno: Entorno) -> None:
    assert entorno.correr("sitio").returncode == 0
    assert entorno.avisos() == []
    assert entorno.contador() == "0"


def test_un_solo_fallo_no_avisa(entorno: Entorno) -> None:
    assert entorno.correr("sitio", FAKE_CAIDOS="portada").returncode == 0
    assert entorno.avisos() == [] and entorno.contador() == "1"
    # Y si se recupera antes del segundo chequeo, tampoco avisa que volvió.
    assert entorno.correr("sitio").returncode == 0
    assert entorno.avisos() == [] and entorno.contador() == "0"


def test_avisa_una_sola_vez_al_segundo_fallo_seguido(entorno: Entorno) -> None:
    for _ in range(4):
        assert entorno.correr("sitio", FAKE_CAIDOS="portada").returncode == 0
    (aviso,) = entorno.avisos()
    assert "madypack.com.ar no responde (portada)" in aviso and "2 chequeos seguidos" in aviso
    assert entorno.contador() == "4"


def test_avisa_cuando_vuelve_y_despues_calla(entorno: Entorno) -> None:
    for _ in range(2):
        entorno.correr("sitio", FAKE_CAIDOS="api")
    assert entorno.correr("sitio").returncode == 0
    assert entorno.correr("sitio").returncode == 0
    avisos = entorno.avisos()
    assert len(avisos) == 2
    assert "(API)" in avisos[0] and "volvió a responder" in avisos[1]
    assert entorno.contador() == "0"


def test_nombra_lo_que_falla_si_caen_la_portada_y_la_api(entorno: Entorno) -> None:
    for _ in range(2):
        entorno.correr("sitio", FAKE_CAIDOS="portada api")
    assert "(portada API)" in entorno.avisos()[0]


def test_si_telegram_falla_no_avanza_el_contador_y_reintenta(entorno: Entorno) -> None:
    entorno.correr("sitio", FAKE_CAIDOS="portada")
    falla = entorno.correr("sitio", FAKE_CAIDOS="portada", FAKE_TELEGRAM_FALLA="1")
    assert falla.returncode != 0  # systemd marca la unidad como fallida
    assert entorno.contador() == "1"
    # Telegram vuelve: el próximo chequeo reintenta el aviso que no salió.
    assert entorno.correr("sitio", FAKE_CAIDOS="portada").returncode == 0
    assert len(entorno.avisos()) == 2 and entorno.contador() == "2"


def test_un_contador_corrupto_no_rompe_la_vigilancia(entorno: Entorno) -> None:
    entorno.estado.mkdir()
    (entorno.estado / "sitio.fallos").write_text("basura\n", encoding="utf-8")
    assert entorno.correr("sitio", FAKE_CAIDOS="portada").returncode == 0
    assert entorno.contador() == "1"


# --- el token -----------------------------------------------------------------------------------


def test_el_token_no_viaja_por_argumentos_ni_por_la_salida(entorno: Entorno) -> None:
    entorno.correr("sitio", FAKE_CAIDOS="portada")
    resultado = entorno.correr("sitio", FAKE_CAIDOS="portada")  # el segundo fallo manda el aviso
    entorno.correr("probar")
    assert TOKEN not in entorno.argumentos_de_curl()
    assert TOKEN not in resultado.stdout + resultado.stderr
    # Sí llega a curl, por el archivo de configuración anónimo, a la API de Telegram.
    urls = entorno.urls_de_telegram()
    assert urls and all(
        u == f'url = "https://api.telegram.org/bot{TOKEN}/sendMessage"' for u in urls
    )
    # El chat y el texto viajan como datos del POST.
    assert f"chat_id={CHAT}" in entorno.argumentos_de_curl()


# --- copias -------------------------------------------------------------------------------------


def test_copia_reciente_no_avisa(entorno: Entorno) -> None:
    entorno.copia(hace_horas=3)
    assert entorno.correr("copias").returncode == 0
    assert entorno.avisos() == []


def test_copia_atrasada_avisa_con_las_horas(entorno: Entorno) -> None:
    entorno.copia(hace_horas=30)
    assert entorno.correr("copias").returncode == 0
    (aviso,) = entorno.avisos()
    assert "Respaldo atrasado" in aviso and "hace 30 h" in aviso and "límite 26 h" in aviso


def test_manda_la_mas_reciente_y_no_la_primera(entorno: Entorno) -> None:
    entorno.copia(hace_horas=100)
    entorno.copia(hace_horas=50)
    entorno.copia(hace_horas=2, sufijo="-2")
    assert entorno.correr("copias").returncode == 0
    assert entorno.avisos() == []


def test_ignora_archivos_que_no_son_copias_cifradas(entorno: Entorno) -> None:
    entorno.copia(hace_horas=2, extension=".db")  # sin cifrar: no cuenta
    entorno.copia(hace_horas=2, extension=".db.age.bak")
    (entorno.copias / "notas.txt").write_text("x", encoding="utf-8")
    assert entorno.correr("copias").returncode == 0
    assert "no hay copias cifradas" in entorno.avisos()[0]


def test_sin_carpeta_de_copias_avisa_que_no_hay(entorno: Entorno) -> None:
    assert not entorno.copias.exists()
    assert entorno.correr("copias").returncode == 0
    assert "no hay copias cifradas" in entorno.avisos()[0]


def test_el_limite_de_horas_se_puede_cambiar(entorno: Entorno) -> None:
    entorno.copia(hace_horas=30)
    assert entorno.correr("copias", MAX_HORAS_COPIA="48").returncode == 0
    assert entorno.avisos() == []


# --- probar, descubrir y argumentos -------------------------------------------------------------


def test_probar_manda_un_mensaje(entorno: Entorno) -> None:
    assert entorno.correr("probar").returncode == 0
    (aviso,) = entorno.avisos()
    assert "Prueba de aviso" in aviso


def test_descubrir_muestra_los_chat_id_sin_repetir_y_sin_el_token(entorno: Entorno) -> None:
    respuesta = (
        '{"ok":true,"result":[{"message":{"chat":{"id":424242,"type":"private"}}},'
        '{"message":{"chat":{"id":-100777,"type":"group"}}},'
        '{"message":{"chat":{"id":424242,"type":"private"}}}]}'
    )
    resultado = entorno.correr("descubrir", quitar=("TELEGRAM_CHAT_ID",), FAKE_UPDATES=respuesta)
    assert resultado.returncode == 0
    assert resultado.stdout.split() == ["-100777", "424242"]
    assert TOKEN not in resultado.stdout + resultado.stderr


def test_descubrir_sin_mensajes_explica_que_hay_que_escribirle_al_bot(entorno: Entorno) -> None:
    resultado = entorno.correr(
        "descubrir", quitar=("TELEGRAM_CHAT_ID",), FAKE_UPDATES='{"ok":true,"result":[]}'
    )
    assert resultado.returncode == 1 and "hola" in resultado.stderr


def test_descubrir_con_token_rechazado_no_dice_que_falta_escribirle_al_bot(
    entorno: Entorno,
) -> None:
    resultado = entorno.correr("descubrir", quitar=("TELEGRAM_CHAT_ID",), FAKE_TELEGRAM_FALLA="1")
    assert resultado.returncode == 1
    assert "rechazó el token" in resultado.stderr and "hola" not in resultado.stderr
    assert TOKEN not in resultado.stdout + resultado.stderr


def test_sin_token_o_sin_chat_o_con_modo_desconocido_sale_con_2_sin_llamar_a_nadie(
    entorno: Entorno,
) -> None:
    assert entorno.correr("sitio", quitar=("TELEGRAM_TOKEN",)).returncode == 2
    assert entorno.correr("sitio", quitar=("TELEGRAM_CHAT_ID",)).returncode == 2
    assert entorno.correr("copias", quitar=("TELEGRAM_CHAT_ID",)).returncode == 2
    assert entorno.correr("cualquier-cosa").returncode == 2
    assert entorno.correr().returncode == 2
    assert entorno.argumentos_de_curl() == ""


# --- unidades, ejemplo de entorno y LEEME ---------------------------------------------------------


def _claves(archivo: Path) -> dict[str, list[str]]:
    valores: dict[str, list[str]] = {}
    for linea in archivo.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith(("#", "[")):
            continue
        clave, _, valor = linea.partition("=")
        valores.setdefault(clave, []).append(valor)
    return valores


def _predeterminado(variable: str) -> str:
    """El valor por defecto de `variable` en vigilar.sh: VAR="${VAR:-valor}"."""
    for linea in SCRIPT.read_text(encoding="utf-8").splitlines():
        if linea.startswith(f'{variable}="${{{variable}:-'):
            return linea.split(":-", 1)[1].rstrip('}"')
    raise AssertionError(f"{variable} no tiene valor por defecto en vigilar.sh")


def test_la_unidad_corre_el_script_con_el_modo_y_guarda_estado_donde_el_script_lo_espera() -> None:
    servicio = _claves(VIGILANCIA / "madypack-vigilancia@.service")
    assert servicio["Type"] == ["oneshot"]
    assert servicio["ExecStart"] == ["/usr/local/sbin/madypack-vigilar %i"]
    assert servicio["EnvironmentFile"] == ["/etc/madypack-vigilancia/vigilancia.env"]
    (carpeta,) = servicio["StateDirectory"]
    assert f"/var/lib/{carpeta}" == _predeterminado("ESTADO_DIR")
    # Mismo usuario que descarga las copias: es el dueño de la carpeta que se vigila.
    assert servicio["User"] == ["bkp-madypack"]


def test_los_temporizadores_disparan_cada_modo() -> None:
    sitio = _claves(VIGILANCIA / "madypack-vigilancia-sitio.timer")
    copias = _claves(VIGILANCIA / "madypack-vigilancia-copias.timer")
    assert sitio["Unit"] == ["madypack-vigilancia@sitio.service"]
    assert sitio["OnCalendar"] == ["*:0/5"]
    assert copias["Unit"] == ["madypack-vigilancia@copias.service"]
    assert copias["Persistent"] == ["true"]
    # Después de la descarga de las 04:30, para no avisar de una copia que todavía no llegó.
    (calendario,) = copias["OnCalendar"]
    assert calendario.endswith(" 06:00:00")


def test_el_ejemplo_de_entorno_no_trae_secretos() -> None:
    claves = _claves(VIGILANCIA / "vigilancia.env.ejemplo")
    assert claves["TELEGRAM_TOKEN"] == [""]
    assert claves["TELEGRAM_CHAT_ID"] == [""]


def test_el_leeme_nombra_las_rutas_que_usan_el_script_y_las_unidades() -> None:
    texto = LEEME.read_text(encoding="utf-8")
    for ruta in (
        "/usr/local/sbin/madypack-vigilar",
        "/etc/madypack-vigilancia/vigilancia.env",
        _predeterminado("CARPETA_COPIAS"),
        _predeterminado("ESTADO_DIR"),
    ):
        assert ruta in texto, f"el LEEME no menciona {ruta}"
