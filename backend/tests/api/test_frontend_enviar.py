"""El PHP viejo se quitó del frontend y el formulario sigue apuntando a enviar.php (#2)."""

from __future__ import annotations

from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[3]


def test_frontend_ya_no_contiene_el_php_viejo() -> None:
    assert not (RAIZ_REPO / "frontend" / "enviar.php").exists()


def test_formulario_sigue_enviando_a_enviar_php() -> None:
    html = (RAIZ_REPO / "frontend" / "index.html").read_text(encoding="utf-8")
    assert 'action="enviar.php"' in html
