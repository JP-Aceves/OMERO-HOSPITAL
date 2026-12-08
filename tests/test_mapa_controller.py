"""Datos y permisos del mapa del campamento. Responsable: JP (OME-82)."""
from pathlib import Path
from shutil import copyfile

import pytest

from controller.actuadores_controller import ActuadoresController
from controller.dashboard_controller import DashboardController
from controller.mapa_controller import SITIOS_POR_TIPO, MapaController
from model.usuario import (Administrador, JefeSanidad, Pendiente, ResponsableCarpa,
                           TecnicoLogistica)
from model.zona import Zona
from persistence.repositorio_lecturas import RepositorioLecturas
from persistence.repositorio_zonas import RepositorioZonas
from service.simulador import Simulador

JEFE = JefeSanidad("Elena", "jefe", "", "")
CARPA = ResponsableCarpa("Marta", "carpa", "", "")
TECNICO = TecnicoLogistica("Luis", "logistica", "", "")


@pytest.fixture
def contexto(tmp_path, monkeypatch):
    """Las tres zonas de data/zonas.json con lecturas fijas: Z1 en aviso, Z2 crítica y Z3 normal."""
    ruta = tmp_path / "zonas.json"
    copyfile(Path(__file__).resolve().parents[1] / "data" / "zonas.json", ruta)
    zonas = RepositorioZonas(ruta)
    lecturas = RepositorioLecturas(tmp_path / "lecturas.json")
    simulador = Simulador(zonas, lecturas, semilla=7)
    valores = {"temperatura": 30, "humedad": 50, "calidad_aire": 10, "luz": 80,
               "humo_gas": 90, "nivel_deposito": 70, "viento": 10}
    monkeypatch.setattr(simulador, "_siguiente_valor", lambda sensor: valores[sensor.TIPO])
    controlador = MapaController(DashboardController(zonas, lecturas, simulador), ActuadoresController(zonas))
    controlador.inicializar()
    return controlador, valores, ruta


def _por_id(zonas):
    return {zona["id"]: zona for zona in zonas}


def test_el_jefe_ve_el_estado_de_todas_las_zonas(contexto):
    controlador, _, _ = contexto

    zonas = _por_id(controlador.zonas_del_mapa(JEFE))

    assert set(zonas) == {"Z1", "Z2", "Z3"}
    assert all(zona["es_suya"] for zona in zonas.values())
    assert [zonas[id_]["estado"] for id_ in ("Z1", "Z2", "Z3")] == ["aviso", "critico", "normal"]
    assert [zonas[id_]["alertas"] for id_ in ("Z1", "Z2", "Z3")] == [1, 1, 0]
    assert zonas["Z1"]["nombre"] == "Carpa de hospitalización" and zonas["Z1"]["tipo"] == "carpa"
    assert controlador.contadores(JEFE) == {"normal": 1, "aviso": 1, "critico": 1}


def test_el_responsable_de_carpa_solo_ve_el_estado_de_su_carpa(contexto):
    controlador, _, _ = contexto

    zonas = _por_id(controlador.zonas_del_mapa(CARPA))

    assert set(zonas) == {"Z1", "Z2", "Z3"}     # ve el plano entero...
    assert zonas["Z1"]["es_suya"] and zonas["Z1"]["estado"] == "aviso"
    for id_zona in ("Z2", "Z3"):                # ...pero no lo que pasa en las zonas de otros
        assert zonas[id_zona] == {**zonas[id_zona], "es_suya": False, "estado": None,
                                  "alertas": 0, "evacuacion": False}
    assert controlador.contadores(CARPA) == {"normal": 0, "aviso": 1, "critico": 0}


def test_el_tecnico_ve_la_zona_tecnica_y_el_exterior(contexto):
    controlador, _, _ = contexto

    zonas = _por_id(controlador.zonas_del_mapa(TECNICO))

    assert [zonas[id_]["es_suya"] for id_ in ("Z1", "Z2", "Z3")] == [False, True, True]
    assert zonas["Z2"]["estado"] == "critico" and zonas["Z1"]["estado"] is None


@pytest.mark.parametrize("usuario", [Administrador("Ana", "admin", "", ""), Pendiente("Nuevo", "nuevo", "", "")])
def test_un_rol_sin_mapa_no_recibe_nada(contexto, usuario):
    controlador, _, _ = contexto

    assert controlador.zonas_del_mapa(usuario) == []
    assert controlador.detalle(usuario, "Z1") == "No tienes acceso al mapa"
    assert controlador.mover_zona(usuario, "Z1", 50, 50) == "Solo el jefe de sanidad puede recolocar las zonas"


def test_el_humo_critico_marca_la_evacuacion_en_el_mapa(contexto):
    controlador, _, _ = contexto
    controlador.dashboard.actualizar()      # la ronda con humo al 90 % enciende el LED

    assert _por_id(controlador.zonas_del_mapa(TECNICO))["Z2"]["evacuacion"] is True
    assert _por_id(controlador.zonas_del_mapa(CARPA))["Z2"]["evacuacion"] is False


def test_las_zonas_sin_colocar_ocupan_el_sitio_de_su_tipo(contexto):
    controlador, _, _ = contexto

    zonas = _por_id(controlador.zonas_del_mapa(JEFE))

    assert (zonas["Z1"]["x"], zonas["Z1"]["y"]) == SITIOS_POR_TIPO["carpa"][0]
    assert (zonas["Z2"]["x"], zonas["Z2"]["y"]) == SITIOS_POR_TIPO["zona_tecnica"][0]
    assert (zonas["Z3"]["x"], zonas["Z3"]["y"]) == SITIOS_POR_TIPO["exterior"][0]


def test_cada_carpa_nueva_ocupa_un_sitio_distinto(contexto):
    controlador, _, _ = contexto
    repositorio = controlador.dashboard.repo_zonas
    for numero in range(4, 13):
        repositorio.anadir(Zona(f"Z{numero}", f"Carpa {numero}", "carpa"))

    carpas = [zona for zona in controlador.zonas_del_mapa(JEFE) if zona["tipo"] == "carpa"]

    posiciones = {(zona["x"], zona["y"]) for zona in carpas}
    assert len(carpas) == 10 and len(posiciones) == 10
    assert all(13 <= x <= 87 and 13 <= y <= 87 for x, y in posiciones)


def test_el_detalle_trae_sensores_y_actuadores_de_la_zona(contexto):
    controlador, _, _ = contexto

    detalle = controlador.detalle(JEFE, "Z1")

    assert detalle["nombre"] == "Carpa de hospitalización" and detalle["responsable"] == "carpa"
    assert detalle["estado"] == "aviso" and detalle["alertas"] == 1
    assert [(s["valor"], s["unidad"], s["estado"]) for s in detalle["sensores"]] == [
        (30, "°C", "aviso"), (50, "%", "normal"), (10, "%", "normal"), (80, "%", "normal"),
    ]
    # El semáforo no sale: ya es el color de la zona en el mapa
    assert detalle["actuadores"] == [
        {"id": "A1", "nombre": "Ventilador", "tipo": "ventilador", "encendido": False, "puede_controlar": True},
    ]


def test_el_detalle_respeta_las_zonas_de_cada_rol(contexto):
    controlador, _, _ = contexto

    assert controlador.detalle(CARPA, "Z2") == "No tienes acceso a esa zona"
    assert controlador.detalle(TECNICO, "Z1") == "No tienes acceso a esa zona"
    assert controlador.detalle(JEFE, "Z9") == "La zona no existe"
    assert controlador.detalle(CARPA, "Z1")["actuadores"][0]["puede_controlar"] is True
    led, = controlador.detalle(TECNICO, "Z2")["actuadores"]
    assert led["tipo"] == "led_evacuacion" and led["puede_controlar"] is True
    # El jefe ve el LED de evacuación pero quien lo apaga es el técnico
    assert controlador.detalle(JEFE, "Z2")["actuadores"][0]["puede_controlar"] is False


def test_el_jefe_recoloca_una_zona_y_se_guarda(contexto):
    controlador, _, ruta = contexto

    assert controlador.mover_zona(JEFE, "Z1", 40.26, 61) is None

    zona = _por_id(controlador.zonas_del_mapa(JEFE))["Z1"]
    assert (zona["x"], zona["y"]) == (40.26, 61.0)
    guardada = RepositorioZonas(ruta).buscar("Z1")      # sigue ahí al reiniciar
    assert (guardada.x, guardada.y) == (40.26, 61.0)
    assert controlador.detalle(JEFE, "Z1")["x"] == 40.26


def test_mover_una_zona_no_cambia_sus_actuadores(contexto):
    controlador, _, ruta = contexto
    assert controlador.cambiar_actuador(JEFE, "Z1", "A1", True) is None

    assert controlador.mover_zona(JEFE, "Z1", 30, 30) is None

    ventilador = RepositorioZonas(ruta).buscar("Z1").actuadores.buscar(lambda a: a.id == "A1")
    assert ventilador.encendido is True


@pytest.mark.parametrize("usuario", [CARPA, TECNICO])
def test_solo_el_jefe_puede_recolocar(contexto, usuario):
    controlador, _, ruta = contexto

    assert controlador.puede_recolocar(JEFE) and not controlador.puede_recolocar(usuario)
    assert controlador.mover_zona(usuario, "Z1", 40, 40) == "Solo el jefe de sanidad puede recolocar las zonas"
    assert RepositorioZonas(ruta).buscar("Z1").x is None


@pytest.mark.parametrize("x, y", [(-5, 50), (50, 101), ("a", 50)])
def test_no_se_puede_sacar_una_zona_del_campamento(contexto, x, y):
    controlador, _, ruta = contexto

    assert controlador.mover_zona(JEFE, "Z1", x, y) == "La posición debe estar dentro del campamento"
    assert controlador.mover_zona(JEFE, "Z9", 50, 50) == "La zona no existe"
    assert RepositorioZonas(ruta).buscar("Z1").x is None


def test_los_actuadores_se_cambian_desde_el_mapa_con_los_permisos_de_siempre(contexto):
    controlador, _, _ = contexto

    assert controlador.cambiar_actuador(CARPA, "Z1", "A1", True) is None
    assert controlador.detalle(CARPA, "Z1")["actuadores"][0]["encendido"] is True
    assert controlador.cambiar_actuador(TECNICO, "Z1", "A1", False) == "No tienes permiso para controlar ese actuador"


def test_el_mapa_sigue_las_lecturas_nuevas(contexto):
    controlador, valores, _ = contexto
    valores.update(temperatura=35, humo_gas=5)

    controlador.dashboard.actualizar()

    zonas = _por_id(controlador.zonas_del_mapa(JEFE))
    assert zonas["Z1"]["estado"] == "critico" and zonas["Z2"]["estado"] == "normal"
