"""Pruebas de las consultas optimizadas de lecturas (OME-78)."""
from datetime import datetime, timedelta

import pytest

from model.lectura import Lectura
from model.lista_enlazada import ListaEnlazada
from persistence.repositorio_lecturas import (
    RepositorioLecturas,
    primera_posicion_desde,
    primera_posicion_despues,
)
from service import datos_demo, medir_consultas

INICIO = datetime(2026, 12, 11, 10, 0)


def lecturas_cada_10_minutos(sensor, cuantas):
    lecturas = ListaEnlazada()
    for i in range(cuantas):
        momento = INICIO + timedelta(minutes=10 * i)
        lecturas.insertar(Lectura("Z2", sensor, "nivel_deposito", float(100 - i), "%", momento.isoformat()))
    return lecturas


def valores(lecturas):
    return [lectura.valor for lectura in lecturas]


@pytest.fixture
def repositorio(tmp_path):
    repositorio = RepositorioLecturas(tmp_path / "lecturas.json")
    repositorio.anadir(lecturas_cada_10_minutos("S6", 10))  # de 10:00 a 11:30, valores 100 a 91
    repositorio.anadir(lecturas_cada_10_minutos("S5", 3))
    return repositorio


# ---------- búsqueda binaria ----------

@pytest.mark.parametrize(("fecha", "desde", "despues"), [
    ("2026-12-11T09:00:00", 0, 0),   # antes de todas
    ("2026-12-11T10:00:00", 0, 1),   # justo la primera
    ("2026-12-11T10:15:00", 2, 2),   # entre dos lecturas
    ("2026-12-11T11:30:00", 9, 10),  # justo la última
    ("2026-12-11T12:00:00", 10, 10),  # después de todas
])
def test_busqueda_binaria(fecha, desde, despues):
    indice = list(lecturas_cada_10_minutos("S6", 10))

    assert primera_posicion_desde(indice, fecha) == desde
    assert primera_posicion_despues(indice, fecha) == despues


def test_busqueda_binaria_sin_lecturas():
    assert primera_posicion_desde([], "2026-12-11T10:00:00") == 0
    assert primera_posicion_despues([], "2026-12-11T10:00:00") == 0


# ---------- entre ----------

def test_entre_incluye_los_extremos(repositorio):
    resultado = repositorio.entre("S6", INICIO + timedelta(minutes=20), INICIO + timedelta(minutes=50))

    assert isinstance(resultado, ListaEnlazada)
    assert valores(resultado) == [98.0, 97.0, 96.0, 95.0]


def test_entre_sin_limites_devuelve_todo_el_sensor(repositorio):
    assert valores(repositorio.entre("S6")) == valores(repositorio.de_sensor("S6"))
    assert valores(repositorio.entre("S6", desde=INICIO + timedelta(minutes=80))) == [92.0, 91.0]
    assert valores(repositorio.entre("S6", hasta=INICIO + timedelta(minutes=10))) == [100.0, 99.0]


def test_entre_sin_resultados(repositorio):
    assert len(repositorio.entre("S6", INICIO - timedelta(days=1), INICIO - timedelta(hours=1))) == 0
    assert len(repositorio.entre("S6", INICIO + timedelta(minutes=5), INICIO + timedelta(minutes=8))) == 0
    assert len(repositorio.entre("S99", INICIO, INICIO + timedelta(days=1))) == 0


# ---------- última lectura y lecturas por sensor ----------

def test_la_ultima_esta_en_memoria_y_se_actualiza_al_anadir(repositorio, tmp_path):
    assert repositorio.ultima("S6").valor == 91.0
    assert repositorio.ultima("S99") is None

    nueva = INICIO + timedelta(minutes=100)  # el simulador siempre añade lecturas más nuevas
    una = ListaEnlazada()
    una.insertar(Lectura("Z2", "S6", "nivel_deposito", 50.0, "%", nueva.isoformat()))
    repositorio.anadir(una)
    assert repositorio.ultima("S6").valor == 50.0

    recargado = RepositorioLecturas(tmp_path / "lecturas.json")
    assert recargado.ultima("S6").valor == 50.0
    assert len(recargado.de_sensor("S6")) == 11
    assert valores(recargado.entre("S6", nueva, nueva)) == [50.0]


def test_da_lo_mismo_que_recorrer_todas_las_lecturas(tmp_path):
    datos_demo.crear_zonas(tmp_path / "zonas.json")
    fin = datetime(2026, 12, 11, 12, 0)
    datos_demo.crear_lecturas(tmp_path, dias=1, fin=fin)
    repositorio = RepositorioLecturas(tmp_path / "lecturas.json")

    for sensor in ("S1", "S5", "S6", "S7", "S14"):
        assert repositorio.ultima(sensor) is medir_consultas.ultima_antes(repositorio, sensor)
        assert list(repositorio.de_sensor(sensor)) == list(medir_consultas.de_sensor_antes(repositorio, sensor))
        for horas in (1, 6, 30):
            desde, hasta = fin - timedelta(hours=horas), fin - timedelta(minutes=30)
            assert list(repositorio.entre(sensor, desde, hasta)) == list(
                medir_consultas.entre_antes(repositorio, sensor, desde, hasta)
            )


# ---------- medición ----------

def test_la_medicion_compara_antes_y_despues(monkeypatch, capsys):
    monkeypatch.setattr(medir_consultas, "REPETICIONES", 3)

    medir_consultas.main(["--dias", "1"])

    salida = capsys.readouterr().out
    assert "2160 lecturas" in salida
    for consulta in ("ultima(S6)", "de_sensor(S6)", "entre(S6, última hora)"):
        assert consulta in salida
