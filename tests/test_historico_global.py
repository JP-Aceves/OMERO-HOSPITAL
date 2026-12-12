"""Histórico global del jefe de sanidad: todas las zonas y sensores a la vez. Responsable: JP (OME-76)."""
import pytest

from controller.historico_controller import PUNTOS_MINIGRAFICA, HistoricoController
from model.lectura import Lectura
from model.lista_enlazada import ListaEnlazada
from model.sensor import SensorHumoGas, SensorNivelDeposito, SensorTemperatura
from model.usuario import Administrador, JefeSanidad, ResponsableCarpa, TecnicoLogistica
from model.zona import Zona
from persistence.repositorio_lecturas import RepositorioLecturas
from persistence.repositorio_zonas import RepositorioZonas

JEFE = JefeSanidad("Elena", "jefe", "hash", "sal")


@pytest.fixture
def historico(tmp_path):
    """Carpa con temperatura (26, 29, 33, 24 °C), zona técnica con depósito y humo, y un exterior sin sensores."""
    zonas = RepositorioZonas(tmp_path / "zonas.json")
    carpa = Zona("Z1", "Carpa de hospitalización", "carpa", "carpa")
    carpa.anadir_sensor(SensorTemperatura("S1", "Temperatura", 28, 32))
    zonas.anadir(carpa)
    tecnica = Zona("Z2", "Zona técnica", "zona_tecnica", "logistica")
    tecnica.anadir_sensor(SensorNivelDeposito("S6", "Depósito", 50, 20))
    tecnica.anadir_sensor(SensorHumoGas("S5", "Humo", 20, 50))
    zonas.anadir(tecnica)
    zonas.anadir(Zona("Z3", "Exterior", "exterior", "logistica"))
    lecturas = RepositorioLecturas(tmp_path / "lecturas.json")
    lote = ListaEnlazada()
    for hora, valor in (("09:00", 26.0), ("10:00", 29.0), ("11:00", 33.0), ("12:00", 24.0)):
        lote.insertar(Lectura("Z1", "S1", "temperatura", valor, "°C", f"2026-11-23T{hora}:00"))
    for dia, valor in (("23", 80.0), ("24", 45.0), ("25", 15.0)):
        lote.insertar(Lectura("Z2", "S6", "nivel_deposito", valor, "%", f"2026-11-{dia}T10:00:00"))
    lecturas.anadir(lote)
    return HistoricoController(zonas, lecturas)


def _zona(datos, id_zona):
    return next(zona for zona in datos["zonas"] if zona["id"] == id_zona)


def test_el_jefe_ve_todas_las_zonas_y_todos_sus_sensores(historico):
    datos = historico.consultar_global(JEFE)

    assert [zona["id"] for zona in datos["zonas"]] == ["Z1", "Z2", "Z3"]
    assert [s["id"] for s in _zona(datos, "Z2")["sensores"]] == ["S6", "S5"]
    assert _zona(datos, "Z3")["sensores"] == []
    assert _zona(datos, "Z1")["nombre"] == "Carpa de hospitalización"
    assert _zona(datos, "Z1")["responsable"] == "carpa"


def test_estadisticas_de_cada_sensor(historico):
    temperatura, = _zona(historico.consultar_global(JEFE), "Z1")["sensores"]

    assert (temperatura["total"], temperatura["media"]) == (4, 28.0)
    assert temperatura["maximo"] == {"fecha_hora": "2026-11-23T11:00:00", "valor": 33.0, "estado": "critico"}
    assert temperatura["minimo"]["valor"] == 24.0
    assert temperatura["ultima"] == {"fecha_hora": "2026-11-23T12:00:00", "valor": 24.0, "estado": "normal"}
    assert (temperatura["fuera"], temperatura["criticas"]) == (2, 1)    # 29 en aviso y 33 en crítico
    assert (temperatura["unidad"], temperatura["umbral_aviso"], temperatura["umbral_critico"]) == ("°C", 28, 32)
    assert [p["valor"] for p in temperatura["serie"]] == [26.0, 29.0, 33.0, 24.0]


def test_un_sensor_sin_lecturas_sale_vacio(historico):
    humo = _zona(historico.consultar_global(JEFE), "Z2")["sensores"][1]

    assert humo["total"] == 0 and humo["fuera"] == 0
    assert humo["media"] is humo["maximo"] is humo["minimo"] is humo["ultima"] is None
    assert humo["serie"] == []


def test_el_estado_de_la_zona_es_el_de_la_ultima_lectura_de_su_peor_sensor(historico):
    datos = historico.consultar_global(JEFE)

    assert _zona(datos, "Z1")["estado"] == "normal"     # el pico de 33 °C ya pasó
    assert _zona(datos, "Z2")["estado"] == "critico"    # el depósito acaba en el 15 %
    assert _zona(datos, "Z3")["estado"] == "normal"     # sin sensores


def test_totales_de_todo_el_campamento(historico):
    datos = historico.consultar_global(JEFE)

    assert datos["total"] == 7
    assert datos["estados"] == {"normal": 3, "aviso": 2, "critico": 2}
    assert (datos["fuera"], datos["criticas"], datos["zonas_con_criticas"]) == (4, 2, 2)
    assert (_zona(datos, "Z2")["total"], _zona(datos, "Z2")["fuera"]) == (3, 2)


def test_filtrar_por_fechas(historico):
    datos = historico.consultar_global(JEFE, "24/11/2026", "25/11/2026")

    assert datos["total"] == 2
    assert _zona(datos, "Z1")["sensores"][0]["total"] == 0
    assert [p["valor"] for p in _zona(datos, "Z2")["sensores"][0]["serie"]] == [45.0, 15.0]


@pytest.mark.parametrize("desde, hasta, error", [
    ("ayer", "", "La fecha «Desde» debe tener el formato dd/mm/aaaa hh:mm"),
    ("", "32/11/2026", "La fecha «Hasta» debe tener el formato dd/mm/aaaa hh:mm"),
    ("25/11/2026", "23/11/2026", "La fecha «Desde» no puede ser posterior a «Hasta»"),
])
def test_errores_del_filtro(historico, desde, hasta, error):
    assert historico.consultar_global(JEFE, desde, hasta) == error


@pytest.mark.parametrize("usuario", [
    ResponsableCarpa("María", "carpa", "hash", "sal"),
    TecnicoLogistica("Luis", "logistica", "hash", "sal"),
    Administrador("Ana", "admin", "hash", "sal"),
])
def test_solo_el_jefe_ve_el_historico_global(historico, usuario):
    assert historico.puede_ver_global(JEFE) and not historico.puede_ver_global(usuario)
    assert historico.consultar_global(usuario) == "Solo el jefe de sanidad puede ver el histórico global"


def test_la_minigrafica_se_reduce_si_hay_muchas_lecturas(tmp_path):
    zonas = RepositorioZonas(tmp_path / "zonas.json")
    zona = Zona("Z1", "Carpa", "carpa")
    zona.anadir_sensor(SensorTemperatura("S1", "Temperatura", 28, 32))
    zonas.anadir(zona)
    lecturas = RepositorioLecturas(tmp_path / "lecturas.json")
    lote = ListaEnlazada()
    for minuto in range(500):
        lote.insertar(Lectura("Z1", "S1", "temperatura", 20 + minuto % 10, "°C",
                              f"2026-11-23T{minuto // 60:02d}:{minuto % 60:02d}:00"))
    lecturas.anadir(lote)

    sensor, = HistoricoController(zonas, lecturas).consultar_global(JEFE)["zonas"][0]["sensores"]

    assert sensor["total"] == 500
    assert len(sensor["serie"]) == PUNTOS_MINIGRAFICA
    assert sensor["serie"][-1] == sensor["ultima"]
