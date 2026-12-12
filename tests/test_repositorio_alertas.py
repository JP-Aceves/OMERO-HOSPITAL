from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from threading import Barrier

import pytest

from model.alerta import Alerta
from model.lista_enlazada import ListaEnlazada
import persistence.repositorio_alertas as modulo_repositorio
from persistence.repositorio_alertas import RepositorioAlertas


def alerta(sensor="S1", valor=33.2, nivel="critico", **cambios):
    datos = {
        "zona": "Z1", "sensor": sensor, "tipo": "temperatura", "valor": valor,
        "unidad": "°C", "nivel": nivel, "fecha_hora": "2026-12-04T10:00:00",
    }
    datos.update(cambios)
    return Alerta.desde_dict(datos)


def lote(*alertas):
    resultado = ListaEnlazada()
    for dato in alertas:
        resultado.insertar(dato)
    return resultado


def test_sin_fichero_devuelve_lista_enlazada_vacia_sin_crearlo(tmp_path):
    ruta = tmp_path / "data" / "alertas.json"

    resultado = RepositorioAlertas(ruta).listar()

    assert isinstance(resultado, ListaEnlazada)
    assert len(resultado) == 0
    assert not ruta.parent.exists()


def test_modelo_se_reconstruye_sin_cambiar_el_esquema_json():
    datos = alerta().to_dict()

    reconstruida = Alerta.desde_dict(json.loads(json.dumps(datos)))

    assert reconstruida.to_dict() == datos
    assert set(datos) == {"zona", "sensor", "tipo", "valor", "unidad", "nivel", "fecha_hora"}


def test_guardar_y_recargar_conserva_datos_y_orden(tmp_path):
    ruta = tmp_path / "data" / "alertas.json"
    primera, segunda = alerta(), alerta("S2", 29, "aviso")

    RepositorioAlertas(ruta).anadir(lote(primera, segunda))

    recargadas = RepositorioAlertas(ruta).listar()
    assert isinstance(recargadas, ListaEnlazada)
    assert [dato.to_dict() for dato in recargadas] == [primera.to_dict(), segunda.to_dict()]
    assert "°C" in ruta.read_text(encoding="utf-8")


def test_listar_relee_los_datos_de_otra_instancia_y_no_expone_cache_mutable(tmp_path):
    ruta = tmp_path / "alertas.json"
    primero, segundo = RepositorioAlertas(ruta), RepositorioAlertas(ruta)
    primero.anadir(lote(alerta()))
    copia = primero.listar()
    next(iter(copia)).nivel = "aviso"
    segundo.anadir(lote(alerta("S2")))

    datos = primero.listar()

    assert [dato.sensor for dato in datos] == ["S1", "S2"]
    assert next(iter(datos)).nivel == "critico"


def test_lote_vacio_no_consulta_ni_escribe_el_sistema_de_archivos(tmp_path, monkeypatch):
    repositorio = RepositorioAlertas(tmp_path / "alertas.json")

    def operacion_prohibida(*args, **kwargs):
        raise AssertionError("Un lote vacío no debe acceder al disco")

    with monkeypatch.context() as parche:
        parche.setattr(Path, "exists", operacion_prohibida)
        parche.setattr(Path, "open", operacion_prohibida)
        parche.setattr(Path, "mkdir", operacion_prohibida)
        repositorio.anadir(ListaEnlazada())

    assert not repositorio.ruta.exists()


def test_repetir_lote_y_cambiar_nivel_no_duplica_ni_reescribe(tmp_path, monkeypatch):
    repositorio = RepositorioAlertas(tmp_path / "alertas.json")
    repositorio.anadir(lote(alerta(), alerta()))
    original = repositorio.ruta.read_bytes()

    def no_crear_temporal(*args, **kwargs):
        raise AssertionError("Una lectura repetida no debe volver a guardarse")

    monkeypatch.setattr(modulo_repositorio, "NamedTemporaryFile", no_crear_temporal)
    repositorio.anadir(lote(alerta(nivel="aviso")))

    assert repositorio.ruta.read_bytes() == original
    guardadas = repositorio.listar()
    assert len(guardadas) == 1
    assert next(iter(guardadas)).nivel == "critico"


@pytest.mark.parametrize(
    "cambio",
    [
        {"zona": "Z2"},
        {"sensor": "S2"},
        {"tipo": "humedad"},
        {"fecha_hora": "2026-12-04T10:00:01"},
        {"valor": 34.0},
        {"unidad": "%"},
    ],
    ids=("zona", "sensor", "tipo", "hora", "valor", "unidad"),
)
def test_identidad_distingue_los_seis_campos_de_la_lectura(tmp_path, cambio):
    repositorio = RepositorioAlertas(tmp_path / "alertas.json")

    repositorio.anadir(lote(alerta(), alerta(**cambio)))

    assert len(repositorio.listar()) == 2


def test_dos_repositorios_concurrentes_no_pierden_lotes_ni_duplican(tmp_path):
    ruta = tmp_path / "alertas.json"
    primero, segundo = RepositorioAlertas(ruta), RepositorioAlertas(ruta)
    empezar = Barrier(2)

    def guardar(repositorio, prefijo):
        empezar.wait(timeout=5)
        for numero in range(10):
            repositorio.anadir(lote(alerta(), alerta(f"{prefijo}{numero}")))

    with ThreadPoolExecutor(max_workers=2) as hilos:
        a = hilos.submit(guardar, primero, "A")
        b = hilos.submit(guardar, segundo, "B")
        a.result(timeout=15)
        b.result(timeout=15)

    guardadas = primero.listar()
    assert len(guardadas) == 21
    assert {dato.sensor for dato in guardadas} == (
        {"S1"} | {f"A{i}" for i in range(10)} | {f"B{i}" for i in range(10)}
    )


@pytest.mark.parametrize("fallo", ["escritura", "sustitucion"])
def test_error_atomico_conserva_original_limpia_temporales_y_permite_reintentar(
    tmp_path, monkeypatch, fallo
):
    ruta = tmp_path / "alertas.json"
    repositorio = RepositorioAlertas(ruta)
    repositorio.anadir(lote(alerta()))
    original = ruta.read_bytes()
    nuevas = lote(alerta("S2"))

    def escritura_parcial(datos, fichero, **kwargs):
        fichero.write('[{"dato":')
        raise OSError("Disco sin espacio")

    def sustitucion_fallida(origen, destino):
        raise OSError("No se puede sustituir el fichero")

    with monkeypatch.context() as parche:
        if fallo == "escritura":
            parche.setattr(modulo_repositorio.json, "dump", escritura_parcial)
        else:
            parche.setattr(Path, "replace", sustitucion_fallida)
        with pytest.raises(OSError):
            repositorio.anadir(nuevas)

    assert ruta.read_bytes() == original
    assert len(repositorio.listar()) == 1
    assert not tuple(tmp_path.glob(".alertas.json-*.tmp"))

    repositorio.anadir(nuevas)
    assert [dato.sensor for dato in repositorio.listar()] == ["S1", "S2"]
    assert not tuple(tmp_path.glob(".alertas.json-*.tmp"))


def test_error_de_primera_escritura_no_deja_archivo_parcial(tmp_path, monkeypatch):
    ruta = tmp_path / "alertas.json"
    repositorio = RepositorioAlertas(ruta)

    def escritura_parcial(datos, fichero, **kwargs):
        fichero.write("[")
        raise OSError("Disco sin espacio")

    with monkeypatch.context() as parche:
        parche.setattr(modulo_repositorio.json, "dump", escritura_parcial)
        with pytest.raises(OSError):
            repositorio.anadir(lote(alerta()))

    assert not ruta.exists()
    assert not tuple(tmp_path.glob(".alertas.json-*.tmp"))
    repositorio.anadir(lote(alerta()))
    assert len(repositorio.listar()) == 1
