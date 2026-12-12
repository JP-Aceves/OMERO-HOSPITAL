"""Reglas de capas del MVC (OME-84): las vistas no acceden a los ficheros ni crean repositorios."""
from pathlib import Path

VISTAS = sorted((Path(__file__).resolve().parent.parent / "view").glob("*.py"))


def test_hay_vistas_que_revisar():
    assert VISTAS


def test_ninguna_vista_importa_la_capa_de_persistencia():
    culpables = [v.name for v in VISTAS if "from persistence" in v.read_text(encoding="utf-8")
                 or "import persistence" in v.read_text(encoding="utf-8")]
    assert culpables == []
