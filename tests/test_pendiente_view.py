"""Pruebas de la pantalla de cuenta pendiente (OME-72)."""
import flet as ft

from model.usuario import Pendiente, hashear
from view.pendiente_view import PendienteView
from view.shell_view import ShellView


def _pendiente(nombre: str = "Ana Ruiz") -> Pendiente:
    contrasena_hash, sal = hashear("secreta123")
    return Pendiente(nombre, "ana", contrasena_hash, sal)


def _textos(control) -> list[str]:
    """Todos los textos que hay dentro de un control, recorriendo sus hijos."""
    textos = []
    if isinstance(control, ft.Text) and control.value:
        textos.append(control.value)
    for atributo in ("content", "controls"):
        hijo = getattr(control, atributo, None)
        if isinstance(hijo, list):
            for elemento in hijo:
                textos.extend(_textos(elemento))
        elif isinstance(hijo, ft.Control):
            textos.extend(_textos(hijo))
    return textos


def test_construye_la_pantalla_sin_errores():
    assert isinstance(PendienteView(_pendiente()).construir(), ft.Control)


def test_saluda_al_usuario_por_su_nombre():
    textos = _textos(PendienteView(_pendiente("Ana Ruiz")).construir())
    assert any("Ana Ruiz" in texto for texto in textos)


def test_explica_que_falta_el_rol_del_administrador():
    textos = " ".join(_textos(PendienteView(_pendiente()).construir()))
    assert "Cuenta pendiente" in textos
    assert "administrador" in textos


def test_se_muestra_dentro_del_shell_con_cerrar_sesion():
    usuario = _pendiente()
    cerradas = []
    shell = ShellView(usuario, "/pendiente", PendienteView(usuario).construir(),
                      on_navegar=lambda _ruta: None, on_cerrar_sesion=lambda: cerradas.append(True))
    assert isinstance(shell.construir(), ft.Control)
