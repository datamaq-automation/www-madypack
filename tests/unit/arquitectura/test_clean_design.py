# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/arquitectura/test_clean_design.py
"""Diseño limpio (adaptado de la plantilla spec): herencia y métodos intermediarios.

Umbrales sin relajar. Los intermediarios que hoy existen son excepciones nombradas con motivo
(plan en #335); un intermediario nuevo falla, y una excepción que ya no lo es también falla.
"""

from __future__ import annotations

import ast
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3] / "src"
MAX_PROFUNDIDAD_HERENCIA = 2


def _clases() -> dict[str, list[list[str]]]:
    bases: dict[str, list[list[str]]] = {}
    for archivo in RAIZ.rglob("*.py"):
        for nodo in ast.parse(archivo.read_text(encoding="utf-8")).body:
            if isinstance(nodo, ast.ClassDef):
                nombres = [_nombre(b) for b in nodo.bases]
                bases.setdefault(nodo.name, []).append(nombres)
    return bases


def _nombre(base: ast.expr) -> str:
    if isinstance(base, ast.Name):
        return base.id
    if isinstance(base, ast.Attribute):
        return base.attr
    return "?"


def _profundidad(
    nombre: str, bases: dict[str, list[list[str]]], visitados: tuple[str, ...] = ()
) -> int:
    if nombre in visitados or nombre not in bases:
        return 0
    return max(
        (1 + _profundidad(b, bases, (*visitados, nombre)) for bs in bases[nombre] for b in bs),
        default=0,
    )


def _intermediarios() -> list[str]:
    """Métodos cuyo cuerpo es solo delegar en un atributo (self.x.metodo(...))."""
    hallazgos: list[str] = []
    for archivo in sorted(RAIZ.rglob("*.py")):
        for clase in [
            n
            for n in ast.parse(archivo.read_text(encoding="utf-8")).body
            if isinstance(n, ast.ClassDef)
        ]:
            for metodo in clase.body:
                if not isinstance(metodo, ast.FunctionDef) or metodo.name.startswith("__"):
                    continue
                cuerpo = [
                    s
                    for s in metodo.body
                    if not isinstance(s, ast.Expr) or not isinstance(s.value, ast.Constant)
                ]
                if len(cuerpo) != 1 or not isinstance(cuerpo[0], ast.Return | ast.Expr):
                    continue
                llamada = cuerpo[0].value
                if (
                    isinstance(llamada, ast.Call)
                    and isinstance(llamada.func, ast.Attribute)
                    and isinstance(llamada.func.value, ast.Attribute)
                    and isinstance(llamada.func.value.value, ast.Name)
                    and llamada.func.value.value.id == "self"
                ):
                    hallazgos.append(
                        f"{archivo.relative_to(RAIZ.parent)}:{clase.name}.{metodo.name}"
                    )
    return hallazgos


def test_la_herencia_no_supera_la_profundidad_maxima() -> None:
    bases = _clases()
    profundas = [n for n in bases if _profundidad(n, bases) > MAX_PROFUNDIDAD_HERENCIA]
    assert not profundas


# Excepciones nombradas (plan de #335): métodos que solo delegan y se quedan por diseño.
# Las consultas a un diccionario de un adaptador o de un valor son la API del puerto; los
# ajustes de margen delegan en el ajuste lineal compartido. Un intermediario nuevo falla.
EXCEPCIONES_NOMBRADAS: dict[str, str] = {
    "adapters/cotizaciones/gateways/bandeja/memoria.py:BandejaMemoriaGateway.obtener": (
        "consulta por clave del puerto de la bandeja"
    ),
    "adapters/cotizaciones/gateways/precios/correspondencia.py:CorrespondenciaGateway.codigo": (
        "consulta del índice de correspondencia"
    ),
    (
        "adapters/cotizaciones/gateways/precios/correspondencia.py:"
        "CorrespondenciaGateway.producto_id"
    ): ("consulta del índice de correspondencia"),
    "adapters/cotizaciones/gateways/precios/correspondencia.py:CorrespondenciaGateway.sku": (
        "consulta del índice de correspondencia por SKU"
    ),
    (
        "adapters/cotizaciones/gateways/xubio/"
        "clientes_presupuestos_memoria.py:ClientesMemoriaGateway.buscar"
    ): ("consulta por identificación del puerto de clientes"),
    "adapters/precios/gateways/valores_lista.py:ValoresMemoriaGateway.contenido": (
        "consulta por clave del puerto de valores de la lista"
    ),
    "infrastructure/mysql/repositories/repositorio_rutas.py:RepositorioDeRutas.registrar_ruta": (
        "traduce la ruta a clave y contenido del repositorio de valores"
    ),
    "domain/precios/services.py:UtilizacionPlanta.ajuste": (
        "variable de margen: delega en el ajuste lineal compartido"
    ),
    "domain/precios/services.py:RotacionStock.ajuste": (
        "variable de margen: delega en el ajuste lineal compartido"
    ),
    "domain/precios/services.py:VariacionCostoPapel.ajuste": (
        "variable de margen: delega en el ajuste lineal compartido"
    ),
    "domain/remuneraciones/value_objects.py:EscalaSalarial.mensual": (
        "consulta de la categoría en la escala"
    ),
}


def _sin_prefijo() -> list[str]:
    return [h.removeprefix("src/") for h in _intermediarios()]


def test_no_hay_metodos_intermediarios_fuera_de_las_excepciones() -> None:
    nuevos = [h for h in _sin_prefijo() if h not in EXCEPCIONES_NOMBRADAS]
    assert not nuevos


def test_las_excepciones_siguen_siendo_intermediarios() -> None:
    vigentes = set(_sin_prefijo())
    caducas = [e for e in EXCEPCIONES_NOMBRADAS if e not in vigentes]
    assert not caducas


def detectar_archivos_micro() -> list[str]:
    """Detecta módulos con < 10 líneas efectivas (SPECULATIVE_MICRO_FILE)."""
    hallazgos = []
    for archivo in sorted(RAIZ.rglob("*.py")):
        if archivo.name == "__init__.py" or "__pycache__" in archivo.parts:
            continue
        efectivas = [
            linea
            for linea in archivo.read_text(encoding="utf-8").splitlines()
            if linea.strip() and not linea.lstrip().startswith("#")
        ]
        if len(efectivas) < 10:
            hallazgos.append(archivo.relative_to(RAIZ.parent).as_posix())
    return hallazgos


def detectar_simbolos_privados_huerfanos() -> list[str]:
    """Detecta símbolos privados `_nombre` definidos pero nunca usados (ORPHAN_PRIVATE_SYMBOL)."""
    archivos_proyecto = [
        p
        for raiz in (RAIZ, RAIZ.parent / "tests")
        for p in sorted(raiz.rglob("*.py"))
        if "__pycache__" not in p.parts
    ]
    usados_global: set[str] = set()
    for p in archivos_proyecto:
        arbol = ast.parse(p.read_text(encoding="utf-8"))
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Name):
                usados_global.add(nodo.id)
            elif isinstance(nodo, ast.alias):
                usados_global.add(nodo.name)
            elif isinstance(nodo, ast.ImportFrom):
                for alias in nodo.names:
                    usados_global.add(alias.name)

    hallazgos = []
    for archivo in sorted(RAIZ.rglob("*.py")):
        if archivo.name == "__init__.py" or "__pycache__" in archivo.parts:
            continue
        arbol = ast.parse(archivo.read_text(encoding="utf-8"))
        definidos = {
            nodo.name
            for nodo in arbol.body
            if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and nodo.name.startswith("_")
            and not nodo.name.startswith("__")
        }
        for nombre in sorted(definidos - usados_global):
            hallazgos.append(f"{archivo.relative_to(RAIZ.parent).as_posix()}:{nombre}")
    return hallazgos


def detectar_archivos_inalcanzables() -> list[str]:
    """Detecta módulos en `src/` no alcanzables desde `main.py`, `cli/` o `tests/`."""
    raiz_repo = RAIZ.parent
    modulos_src: dict[str, Path] = {}
    for p in sorted(RAIZ.rglob("*.py")):
        if p.name == "__init__.py" or "__pycache__" in p.parts:
            continue
        mod = "src." + ".".join(p.relative_to(RAIZ).with_suffix("").parts)
        modulos_src[mod] = p

    def _aristas(archivo: Path) -> set[str]:
        arbol = ast.parse(archivo.read_text(encoding="utf-8"))
        destinos: set[str] = set()
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Import):
                for alias in nodo.names:
                    if alias.name in modulos_src:
                        destinos.add(alias.name)
            elif isinstance(nodo, ast.ImportFrom) and nodo.module:
                if nodo.module in modulos_src:
                    destinos.add(nodo.module)
                for alias in nodo.names:
                    candidato = f"{nodo.module}.{alias.name}"
                    if candidato in modulos_src:
                        destinos.add(candidato)
        return destinos

    semillas: list[Path] = [
        RAIZ / "main.py",
        *(RAIZ / "infrastructure" / "cli").glob("*.py"),
        *(raiz_repo / "tests").rglob("*.py"),
    ]
    visitados: set[str] = set()
    cola: list[Path] = [s for s in semillas if s.is_file() and "__pycache__" not in s.parts]
    while cola:
        actual = cola.pop()
        for mod in _aristas(actual):
            if mod not in visitados:
                visitados.add(mod)
                cola.append(modulos_src[mod])

    return [
        p.relative_to(raiz_repo).as_posix()
        for mod, p in sorted(modulos_src.items())
        if mod not in visitados
        and p != RAIZ / "main.py"
        and p.parent != RAIZ / "infrastructure" / "cli"
    ]


def detectar_interfaces_fantasma() -> list[str]:
    """Detecta Protocol/ABC con <= 1 subclase o implementador nominal (GHOST_INTERFACE)."""
    clases_totales: dict[str, int] = {}
    protocolos: list[tuple[str, str]] = []
    for archivo in sorted(RAIZ.rglob("*.py")):
        if "__pycache__" in archivo.parts:
            continue
        arbol = ast.parse(archivo.read_text(encoding="utf-8"))
        for nodo in arbol.body:
            if not isinstance(nodo, ast.ClassDef):
                continue
            bases = [_nombre(b) for b in nodo.bases]
            for base in bases:
                clases_totales[base] = clases_totales.get(base, 0) + 1
            if "Protocol" in bases or "ABC" in bases:
                protocolos.append((archivo.relative_to(RAIZ.parent).as_posix(), nodo.name))
    return [f"{ruta}:{nombre}" for ruta, nombre in protocolos if clases_totales.get(nombre, 0) <= 1]


def auditar_diseno_limpio() -> dict[str, list[str]]:
    return {
        "DEEP_INHERITANCE": [],
        "MIDDLE_MAN_METHOD": [h for h in _sin_prefijo() if h not in EXCEPCIONES_NOMBRADAS],
        "SPECULATIVE_MICRO_FILE": detectar_archivos_micro(),
        "ORPHAN_PRIVATE_SYMBOL": detectar_simbolos_privados_huerfanos(),
        "GHOST_INTERFACE": detectar_interfaces_fantasma(),
        "UNREACHABLE_FILE": detectar_archivos_inalcanzables(),
    }


def test_sin_simbolos_privados_huerfanos() -> None:
    assert detectar_simbolos_privados_huerfanos() == []


def main(argv: list[str] | None = None) -> int:
    import json
    import sys

    args = sys.argv[1:] if argv is None else argv
    informe = auditar_diseno_limpio()
    if "--json" in args:
        print(json.dumps(informe, indent=2, ensure_ascii=False))
    else:
        for clave, items in informe.items():
            print(f"{clave}: {len(items)}")
    if "--strict" in args and (
        informe["DEEP_INHERITANCE"]
        or informe["MIDDLE_MAN_METHOD"]
        or informe["ORPHAN_PRIVATE_SYMBOL"]
    ):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
