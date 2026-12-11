"""Mide las consultas de lecturas antes y después de OME-78. Responsable: Ivan (OME-78).

Crea los datos de demostración (OME-77) en una carpeta temporal y compara, con las mismas
lecturas, cómo se hacía antes (recorrer todas las lecturas en cada consulta) con lo de ahora
(última lectura en memoria, lecturas por sensor y búsqueda binaria por fecha).

Uso:  python -m service.medir_consultas            (3 días de histórico, como la demo)
      python -m service.medir_consultas --dias 30
"""
import argparse
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

from model.lista_enlazada import ListaEnlazada
from persistence.repositorio_lecturas import RepositorioLecturas
from service import datos_demo

REPETICIONES = 200


# ---------- cómo se hacía antes de OME-78: recorrer todas las lecturas ----------

def ultima_antes(repositorio: RepositorioLecturas, id_sensor: str):
    ultima = None
    for lectura in repositorio._lecturas:
        if lectura.sensor == id_sensor:
            ultima = lectura
    return ultima


def de_sensor_antes(repositorio: RepositorioLecturas, id_sensor: str) -> ListaEnlazada:
    suyas = ListaEnlazada()
    for lectura in repositorio._lecturas:
        if lectura.sensor == id_sensor:
            suyas.insertar(lectura)
    return suyas


def entre_antes(repositorio: RepositorioLecturas, id_sensor: str, desde: datetime, hasta: datetime) -> ListaEnlazada:
    resultado = ListaEnlazada()
    for lectura in de_sensor_antes(repositorio, id_sensor):
        momento = datetime.fromisoformat(lectura.fecha_hora)
        if desde <= momento <= hasta:
            resultado.insertar(lectura)
    return resultado


def _milisegundos(funcion) -> float:
    """Tiempo medio de una llamada, en milisegundos."""
    inicio = time.perf_counter()
    for _ in range(REPETICIONES):
        funcion()
    return (time.perf_counter() - inicio) * 1000 / REPETICIONES


def medir(dias: int = datos_demo.DIAS) -> dict:
    """{"lecturas": n, "consultas": [(nombre, ms antes, ms después), ...]}"""
    with tempfile.TemporaryDirectory() as carpeta:
        carpeta = Path(carpeta)
        datos_demo.crear_zonas(carpeta / "zonas.json")
        fin = datetime(2026, 12, 11, 12, 0)
        datos_demo.crear_lecturas(carpeta, dias=dias, fin=fin)
        repositorio = RepositorioLecturas(carpeta / "lecturas.json")

    # La última hora del depósito: lo que se pide al mirar un periodo corto en el histórico.
    desde, hasta = fin - timedelta(hours=1), fin
    for antes, despues in (
        (ultima_antes(repositorio, "S6"), repositorio.ultima("S6")),
        (len(de_sensor_antes(repositorio, "S6")), len(repositorio.de_sensor("S6"))),
        (len(entre_antes(repositorio, "S6", desde, hasta)), len(repositorio.entre("S6", desde, hasta))),
    ):
        assert antes == despues, "las dos formas tienen que dar lo mismo"

    consultas = [
        ("ultima(S6)", lambda: ultima_antes(repositorio, "S6"), lambda: repositorio.ultima("S6")),
        ("de_sensor(S6)", lambda: de_sensor_antes(repositorio, "S6"), lambda: repositorio.de_sensor("S6")),
        ("entre(S6, última hora)", lambda: entre_antes(repositorio, "S6", desde, hasta),
         lambda: repositorio.entre("S6", desde, hasta)),
    ]
    return {
        "lecturas": len(repositorio._lecturas),
        "consultas": [(nombre, _milisegundos(antes), _milisegundos(despues)) for nombre, antes, despues in consultas],
    }


def main(argumentos: list[str] | None = None) -> None:
    lector = argparse.ArgumentParser(description="Mide las consultas de lecturas antes y después de OME-78.")
    lector.add_argument("--dias", type=int, default=datos_demo.DIAS, help="días de histórico de demo")
    opciones = lector.parse_args(argumentos)
    resultado = medir(opciones.dias)
    print(f"{resultado['lecturas']} lecturas ({opciones.dias} días de demo), media de {REPETICIONES} llamadas")
    print(f"{'Consulta':<26}{'Antes (ms)':>12}{'Después (ms)':>14}{'Veces más rápido':>18}")
    for nombre, antes, despues in resultado["consultas"]:
        veces = antes / despues if despues > 0 else float("inf")
        print(f"{nombre:<26}{antes:>12.3f}{despues:>14.4f}{veces:>18.0f}")


if __name__ == "__main__":
    main()
