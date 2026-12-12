from unittest.mock import Mock

import flet as ft
import pytest

from model.usuario import JefeSanidad, ResponsableCarpa, TecnicoLogistica
from view.historial_alertas_view import HistorialAlertasView


def _alerta(sensor="Temperatura", zona="Carpa", fecha="2026-12-03T18:30:00", valor=33.2):
    return {
        "zona": "Z1", "zona_nombre": zona, "sensor": "S1", "sensor_nombre": sensor,
        "tipo": "temperatura", "valor": valor, "unidad": "°C", "nivel": "critico",
        "fecha_hora": fecha,
    }


def _controles(control):
    yield control
    for hijo in getattr(control, "controls", None) or []:
        yield from _controles(hijo)
    contenido = getattr(control, "content", None)
    if isinstance(contenido, ft.Control):
        yield from _controles(contenido)


def _textos(control):
    return [dato.value for dato in _controles(control) if isinstance(dato, ft.Text)]


@pytest.fixture
def usuario():
    return ResponsableCarpa("Ana", "ana", "hash", "sal")


@pytest.fixture
def controlador():
    controlador = Mock()
    controlador.zonas.return_value = [{"id": "Z1", "nombre": "Carpa"}]
    controlador.consultar.return_value = [_alerta()]
    return controlador


@pytest.mark.parametrize(
    ("clase", "todas"),
    [
        (JefeSanidad, "Todas las zonas"),
        (ResponsableCarpa, "Todas mis zonas"),
        (TecnicoLogistica, "Todas mis zonas"),
    ],
)
def test_consulta_con_el_usuario_y_solo_ofrece_zonas_del_controlador(clase, todas, controlador):
    usuario = clase("Ana", "ana", "hash", "sal")
    controlador.ve_todas_las_zonas.return_value = clase is JefeSanidad  # OME-84: lo decide el controlador
    vista = HistorialAlertasView(usuario, controlador)

    contenido = vista.construir()

    controlador.ve_todas_las_zonas.assert_called_with(usuario)
    controlador.zonas.assert_called_once_with(usuario)
    controlador.consultar.assert_called_once_with(usuario, "")
    opciones = vista.campo_zona.options
    assert opciones[0].text == todas
    assert opciones[0].key == vista.campo_zona.value
    assert [(opcion.key, opcion.text) for opcion in opciones[1:]] == [("Z1", "Carpa")]
    assert "Historial de alertas" in _textos(contenido)
    assert "33,2 °C" in _textos(contenido)
    assert "Crítico" in _textos(contenido)
    assert "03/12/2026 18:30:00" in _textos(contenido)


def test_cambiar_zona_aplica_el_filtro_y_refrescar_lo_conserva(usuario, controlador):
    vista = HistorialAlertasView(usuario, controlador)
    vista.construir()
    vista.campo_zona.value = "Z1"

    vista.campo_zona.on_change(None)
    controlador.consultar.assert_called_with(usuario, "Z1")
    controlador.consultar.return_value = [_alerta(sensor="Humedad", valor=75)]
    vista.refrescar()

    controlador.consultar.assert_called_with(usuario, "Z1")
    assert vista.campo_zona.value == "Z1"
    assert "Humedad" in _textos(vista.resultado)
    assert "Temperatura" not in _textos(vista.resultado)
    controlador.actualizar.assert_not_called()
    controlador.inicializar.assert_not_called()


def test_actualizar_consulta_no_genera_rondas_y_respeta_el_filtro(usuario, controlador):
    vista = HistorialAlertasView(usuario, controlador)
    contenido = vista.construir()
    vista.campo_zona.value = "Z1"
    boton = next(
        dato for dato in _controles(contenido) if dato.key == "historial_alertas_actualizar"
    )

    boton.on_click(None)

    controlador.consultar.assert_called_with(usuario, "Z1")
    controlador.actualizar.assert_not_called()
    controlador.inicializar.assert_not_called()


def test_respeta_el_orden_mas_reciente_primero_del_controlador(usuario, controlador):
    controlador.consultar.return_value = [
        _alerta(sensor="Nueva", fecha="2026-12-04T10:00:00"),
        _alerta(sensor="Anterior", fecha="2026-12-03T18:30:00"),
    ]
    vista = HistorialAlertasView(usuario, controlador)

    vista.construir()

    textos = _textos(vista.resultado)
    assert textos.index("Nueva") < textos.index("Anterior")
    assert vista.cantidad.value == "2 alertas"


@pytest.mark.parametrize("zona", ["", "Z1"])
def test_estado_vacio_se_adapta_al_filtro(usuario, controlador, zona):
    controlador.consultar.return_value = []
    vista = HistorialAlertasView(usuario, controlador)
    vista.construir()
    vista.campo_zona.value = zona

    vista.refrescar()

    assert vista.vacio.visible
    assert vista.vacio.value == (
        "No hay alertas registradas para esta zona." if zona else "No hay alertas registradas."
    )
    assert vista.cantidad.value == "0 alertas"
    assert vista.resultado.controls == []


def test_zona_no_autorizada_limpia_resultados_anteriores(usuario, controlador):
    vista = HistorialAlertasView(usuario, controlador)
    vista.construir()
    vista.campo_zona.value = "Z2"
    controlador.consultar.return_value = "No tienes acceso a esta zona"

    vista.refrescar()

    assert vista.error.visible
    assert vista.error.value == "No tienes acceso a esta zona"
    assert vista.resultado.controls == []
    assert vista.vacio.visible is False
    assert vista.campo_zona.value == vista.campo_zona.options[0].key


def test_actualizacion_de_zonas_quita_opciones_que_ya_no_estan_asignadas(usuario, controlador):
    vista = HistorialAlertasView(usuario, controlador)
    vista.construir()
    vista.campo_zona.value = "Z1"
    controlador.zonas.return_value = [{"id": "Z3", "nombre": "Otra carpa"}]
    controlador.consultar.return_value = "No tienes acceso a esta zona"

    vista.refrescar()

    assert [opcion.key for opcion in vista.campo_zona.options[1:]] == ["Z3"]
    assert vista.resultado.controls == []
    assert vista.error.visible


def test_error_de_lectura_conserva_el_filtro_y_se_recupera(usuario, controlador):
    vista = HistorialAlertasView(usuario, controlador)
    vista.construir()
    vista.campo_zona.value = "Z1"
    controlador.consultar.side_effect = OSError("Sin acceso al fichero")

    vista.refrescar()

    assert vista.error.visible
    assert vista.error.value == "No se pudo consultar el historial de alertas. Vuelve a intentarlo."
    assert vista.campo_zona.value == "Z1"
    assert vista.vacio.visible is False
    assert vista.resultado.controls == []
    controlador.consultar.side_effect = None
    controlador.consultar.return_value = [_alerta(sensor="Recuperada")]

    vista.refrescar()

    assert vista.error.visible is False
    assert vista.campo_zona.value == "Z1"
    assert "Recuperada" in _textos(vista.resultado)


def test_error_al_cargar_zonas_permite_abrir_pantalla_y_reintentar(usuario, controlador):
    controlador.zonas.side_effect = OSError("Sin acceso al fichero")
    vista = HistorialAlertasView(usuario, controlador)

    contenido = vista.construir()

    assert contenido is vista.contenido
    assert vista.error.visible
    assert vista.vacio.visible is False
    controlador.consultar.assert_not_called()
    controlador.zonas.side_effect = None

    vista.refrescar()

    assert vista.error.visible is False
    assert "Temperatura" in _textos(vista.resultado)
