# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/infrastructure/test_sqlite_minimo.py
"""El SQL de `src/` tiene que andar en SQLite 3.26, la versión mínima admitida.

La PC y la CI traen una versión más nueva: ahí un `RETURNING` pasa las pruebas y falla publicado.

Es un control por texto sobre las cadenas del código. No cubre:
- el SQL armado de a pedazos en varias cadenas, o leído de un archivo;
- las funciones y cláusulas que no están en `POSTERIORES`;
- las diferencias de comportamiento entre versiones con la misma sintaxis.
Versiones tomadas de https://sqlite.org/changes.html.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[3] / "src"
AJENOS = (SRC / "infrastructure" / "mysql",)  # otro motor

_FUNCIONES = {
    "3.32": "iif",
    "3.35": "ceil|ceiling|floor|ln|log|log10|log2|mod|pi|pow|power|sqrt|trunc",
    "3.38": "unixepoch|format",
    "3.41": "unhex",
    "3.43": "timediff|octet_length",
    "3.44": "concat|concat_ws|string_agg",
    "3.45": r"jsonb\w*",
    "3.46": "json_pretty",
    "3.50": "unistr|unistr_quote",
}
POSTERIORES: dict[str, str] = {
    r"\bVACUUM\b.*\bINTO\b": "3.27",
    r"\bGROUPS\s+(BETWEEN|UNBOUNDED|CURRENT|\d)": "3.28",
    r"\)\s*FILTER\s*\(": "3.30 (en agregados)",
    r"\bNULLS\s+(FIRST|LAST)\b": "3.30",
    r"\bGENERATED\s+ALWAYS\b|\bAS\s*\(.*\)\s*(STORED|VIRTUAL)\b": "3.31",
    r"\bUPDATE\b[^;]*\bSET\b(?:(?!\bWHERE\b|\bSELECT\b|;).)*\bFROM\b": "3.33",
    r"\bRETURNING\b": "3.35",
    r"\bDROP\s+COLUMN\b": "3.35",
    r"\bAS\s+(NOT\s+)?MATERIALIZED\b": "3.35",
    r"\)\s*STRICT\b|,\s*STRICT\s*;?\s*$": "3.37",
    r"->": "3.38",
    r"\b(RIGHT|FULL)\s+(OUTER\s+)?JOIN\b": "3.39",
    r"\bIS\s+(NOT\s+)?DISTINCT\s+FROM\b": "3.39",
    **{rf"\b({nombres})\s*\(": version for version, nombres in _FUNCIONES.items()},
}
_ES_SQL = re.compile(
    r"^\s*(SELECT|INSERT|UPDATE|DELETE|REPLACE|WITH|CREATE|ALTER|DROP|VACUUM|PRAGMA)\s"
    r"|\bON\s+CONFLICT\b|\bRETURNING\b|\bORDER\s+BY\b|\bWHERE\b",
)


def posteriores_en(sql: str) -> list[str]:
    """Lo que `sql` usa y SQLite 3.26 no tiene. No mira dentro de los textos entre comillas."""
    limpio = re.sub(r"'[^']*'|--[^\n]*", "''", sql)
    return [
        f"{hallado.group(0)[:40]!r} necesita SQLite {version}"
        for patron, version in POSTERIORES.items()
        if (hallado := re.search(patron, limpio, re.IGNORECASE | re.DOTALL))
    ]


def _cadenas(arbol: ast.AST) -> Iterator[tuple[int, str]]:
    """Las cadenas del código, sin docstrings. En una f-string, cada valor se ve como `x`."""
    sueltas = {id(n.value) for n in ast.walk(arbol) if isinstance(n, ast.Expr)}
    partes = {id(v) for n in ast.walk(arbol) if isinstance(n, ast.JoinedStr) for v in n.values}
    for nodo in ast.walk(arbol):
        if id(nodo) in sueltas | partes:
            continue
        if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str):
            yield nodo.lineno, nodo.value
        elif isinstance(nodo, ast.JoinedStr):
            yield (
                nodo.lineno,
                "".join(str(v.value) if isinstance(v, ast.Constant) else "x" for v in nodo.values),
            )


def _sql_del_codigo() -> list[tuple[str, str]]:
    return [
        (f"{ruta.relative_to(SRC.parent)}:{linea}", texto)
        for ruta in sorted(SRC.rglob("*.py"))
        if not any(ruta.is_relative_to(ajeno) for ajeno in AJENOS)
        for linea, texto in _cadenas(ast.parse(ruta.read_text(encoding="utf-8")))
        if _ES_SQL.search(texto)
    ]


def test_el_sql_del_codigo_anda_en_la_version_minima() -> None:
    consultas = _sql_del_codigo()
    assert len(consultas) > 50, "el control dejó de encontrar el SQL"
    fallas = [f"{donde}: {f}" for donde, sql in consultas for f in posteriores_en(sql)]
    assert not fallas, "\n".join(fallas)


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO t (a) VALUES (?) RETURNING id",
        "ALTER TABLE t DROP COLUMN a",
        "CREATE TABLE t (a INTEGER) STRICT",
        "CREATE TABLE t (a INTEGER PRIMARY KEY) WITHOUT ROWID, STRICT",
        "CREATE TABLE t (a INTEGER, b INTEGER GENERATED ALWAYS AS (a * 2))",
        "CREATE TABLE t (a INTEGER, b INTEGER AS (a * 2) STORED)",
        "SELECT datos ->> '$.a' FROM t",
        "SELECT unixepoch('now')",
        "SELECT iif(a, 1, 2) FROM t",
        "SELECT count(*) FILTER (WHERE a > 1) FROM t",
        "SELECT a FROM t ORDER BY a NULLS LAST",
        "UPDATE t SET a = o.a FROM o WHERE o.id = t.id",
        "SELECT sum(a) OVER (ORDER BY a GROUPS BETWEEN 1 PRECEDING AND CURRENT ROW) FROM t",
        "WITH x AS MATERIALIZED (SELECT 1) SELECT * FROM x",
        "SELECT * FROM a FULL OUTER JOIN b ON a.id = b.id",
        "SELECT * FROM t WHERE a IS NOT DISTINCT FROM b",
        "VACUUM main INTO 'copia.db'",
    ],
)
def test_detecta_lo_posterior(sql: str) -> None:
    assert _ES_SQL.search(sql) and posteriores_en(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO t (a) VALUES (?) ON CONFLICT(a) DO UPDATE SET a = excluded.a WHERE a < 1",
        "UPDATE t SET a = (SELECT max(b) FROM o) WHERE id = ?",
        "SELECT json_extract(d, '$.a'), row_number() OVER (ORDER BY a) FROM t",
        "ALTER TABLE t ADD COLUMN a TEXT NOT NULL DEFAULT 'RETURNING -> STRICT'",
        "ALTER TABLE t RENAME COLUMN a TO b",
        "SELECT a FROM t LEFT JOIN o ON o.id = t.id WHERE strftime('%s', a) > 1",
    ],
)
def test_admite_lo_que_ya_estaba(sql: str) -> None:
    assert posteriores_en(sql) == []
