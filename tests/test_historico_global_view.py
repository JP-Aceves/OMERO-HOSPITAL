"""Pantalla del histórico en la «Vista global» del jefe de sanidad. Responsable: JP (OME-76)."""
import flet as ft
import pytest

from controller.historico_controller import HistoricoController
from model.lectura import Lectura
from model.lista_enlazada import ListaEnlazada
from model.sensor import SensorHumoGas, SensorNivelDeposito, SensorTemperatura
from model.usuario import JefeSanidad, ResponsableCarpa
from model.zona import Zona
from persistence.repositorio_lecturas import RepositorioLecturas
from persistence.repositorio_zonas import RepositorioZonas
from view.historico_view import GLOBAL, POR_SENSOR, HistoricoView, porcentaje

JEFE = JefeSanidad("Elena", "jefe", "hash", "sal")


def _controles(control):
    yield control
    for hijo in getattr(control, "controls", None) or []:
        yield from _controles(hijo)
    contenido = getattr(control, "content", None)
    if isinstance(contenido, ft.Control):
        yield from _controles(contenido)
    for fila in getattr(control, "rows", None) or []:
        for celda in fila.cells:
            yield from _controles(celda.content)


def _por_clave(control, clave):
    return next(e for e in _controles(control) if getattr(e, "key", None) == clave)


def _claves(control):
    return {e.key for e in _controles(control) if getattr(e, "key", None)}


def _textos(control):
    return [e.value for e in _controles(control) if isinstance(e, ft.Text)]


@pytest.fixture
def controlador(tmp_path):
    zonas = RepositorioZonas(tmp_path / "zonas.json")
    carpa = Zona("Z1", "Carpa de hospitalización", "carpa", "carpa")
    carpa.anadir_sensor(SensorTemperatura("S1", "Temperatura", 28, 32))
    zonas.anadir(carpa)
    tecnica = Zona("Z2", "Zona técnica", "zona_tecnica", "logistica")
    tecnica.anadir_sensor(SensorNivelDeposito("S6", "Depósito", 50, 20))
    tecnica.anadir_sensor(SensorHumoGas("S5", "Humo", 20, 50))
    zonas.anadir(tecnica)
    lecturas = RepositorioLecturas(tmp_path / "lecturas.json")
    lote = ListaEnlazada()
    for hora, valor in (("09:00", 26.0), ("10:00", 29.0), ("11:00", 33.0), ("12:00", 24.0)):
        lote.insertar(Lectura("Z1", "S1", "temperatura", valor, "°C", f"2026-11-23T{hora}:00"))
    for dia, valor in (("23", 80.0), ("24", 45.0), ("25", 15.0)):
        lote.insertar(Lectura("Z2", "S6", "nivel_deposito", valor, "%", f"2026-11-{dia}T10:00:00"))
    lecturas.anadir(lote)
    return HistoricoController(zonas, lecturas)


def _abrir_global(controlador):
    vista = HistoricoView(JEFE, controlador)
    contenido = vista.construir()
    selector = _por_clave(contenido, "historico_modo")
    selector.selected = {GLOBAL}
    selector.on_change(None)
    return vista, contenido


def test_el_selector_entiende_lo_que_manda_flet(controlador):
    vista = HistoricoView(JEFE, controlador)
    vista.construir()

    vista._al_cambiar_modo(type("Evento", (), {"data": '["global"]'})())
    assert vista.modo == GLOBAL
    vista._al_cambiar_modo(type("Evento", (), {"data": '["sensor"]'})())
    assert vista.modo == POR_SENSOR


def test_el_jefe_ve_el_selector_y_por_defecto_el_detalle_de_un_sensor(controlador):
    vista = HistoricoView(JEFE, controlador)
    contenido = vista.construir()

    assert vista.modo == POR_SENSOR
    assert _por_clave(contenido, "historico_modo").visible is True
    assert _por_clave(contenido, "historico_zona").value == "Z1"


def test_el_responsable_de_carpa_no_tiene_vista_global(controlador):
    vista = HistoricoView(ResponsableCarpa("María", "carpa", "hash", "sal"), controlador)
    contenido = vista.construir()

    assert _por_clave(contenido, "historico_modo").visible is False
    vista._cambiar_modo(GLOBAL)         # aunque se intente, se queda en su vista
    assert vista.modo == POR_SENSOR
    assert "historico_global_total" not in _claves(contenido)


def test_la_vista_global_ensena_todas_las_zonas_y_sensores(controlador):
    vista, contenido = _abrir_global(controlador)

    assert vista.modo == GLOBAL
    assert vista.caja_zona.visible is False and vista.caja_sensor.visible is False
    assert _por_clave(contenido, "historico_global_total").value == "7"
    assert _por_clave(contenido, "historico_global_fuera").value == "4"
    assert _por_clave(contenido, "historico_global_criticas").value == "2"
    assert _por_clave(contenido, "historico_global_zonas_criticas").value == "2 de 2"
    assert _por_clave(contenido, "historico_global_zona_Z1").value == "Carpa de hospitalización"
    assert _por_clave(contenido, "historico_global_zona_Z2").value == "Zona técnica"
    assert _por_clave(contenido, "historico_global_valor_Z1_S1").value == "24,0 °C"
    assert _por_clave(contenido, "historico_global_valor_Z2_S6").value == "15,0 %"
    textos = _textos(contenido)
    assert "Sin lecturas" in textos                                    # el sensor de humo
    assert "Media 28,0 · Máx. 33,0 · Mín. 24,0 · 2 fuera de rango" in textos
    assert _por_clave(contenido, "historico_global_reparto_critico").value == "Crítico 28,6 %"
    graficas = [e for e in _controles(contenido) if isinstance(e, ft.LineChart)]
    assert len(graficas) == 2                                          # una por sensor con lecturas


def test_las_fechas_tambien_filtran_la_vista_global(controlador):
    vista, contenido = _abrir_global(controlador)

    vista._fijar_dia(vista.campo_desde, __import__("datetime").datetime(2026, 11, 24))

    assert _por_clave(contenido, "historico_global_total").value == "2"
    vista._quitar_fechas()
    assert _por_clave(contenido, "historico_global_total").value == "7"


def test_un_error_en_las_fechas_se_avisa(controlador):
    vista, contenido = _abrir_global(controlador)
    vista.campo_desde.value = "25/11/2026"
    vista.campo_hasta.value = "23/11/2026"

    vista._aplicar()

    assert _por_clave(contenido, "historico_error").value == "La fecha «Desde» no puede ser posterior a «Hasta»"


def test_desde_la_vista_global_se_abre_un_sensor_en_detalle(controlador):
    vista, contenido = _abrir_global(controlador)

    _por_clave(contenido, "historico_global_detalle_Z2_S6").on_click(None)

    assert vista.modo == POR_SENSOR and vista.selector_modo.selected == {POR_SENSOR}
    assert (vista.campo_zona.value, vista.campo_sensor.value) == ("Z2", "S6")
    assert vista.caja_zona.visible is True
    assert _por_clave(contenido, "historico_total").value == "3"


def test_la_vista_global_se_refresca_con_lecturas_nuevas(controlador):
    vista, contenido = _abrir_global(controlador)
    pintado = vista.resultado.controls

    vista.refrescar()                   # sin lecturas nuevas no se repinta
    assert vista.resultado.controls is pintado

    lote = ListaEnlazada()
    lote.insertar(Lectura("Z1", "S1", "temperatura", 35.0, "°C", "2026-11-23T13:00:00"))
    controlador.repo_lecturas.anadir(lote)
    vista.refrescar()

    assert vista.resultado.controls is not pintado
    assert _por_clave(contenido, "historico_global_total").value == "8"
    assert _por_clave(contenido, "historico_global_valor_Z1_S1").value == "35,0 °C"


def test_porcentaje():
    assert porcentaje(3, 40) == "7,5 %"
    assert porcentaje(1, 3) == "33,3 %"
    assert porcentaje(0, 0) == "0 %"
