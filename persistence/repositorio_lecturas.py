"""Lecturas de los sensores en data/lecturas.json. Responsable: Ivan (OME-34, optimizado en OME-78).

El fichero lo genera el simulador (OME-33) y no se sube a Git.

Para que las consultas no recorran todas las lecturas (OME-78), al cargar y al añadir se
mantienen tres cosas en memoria:
- _por_sensor: las lecturas de cada sensor, en su propia ListaEnlazada.
- _ultimas: la última lectura de cada sensor.
- _indice: las lecturas de cada sensor en orden, para buscar por fecha con búsqueda binaria.
Las lecturas van en orden de fecha porque el simulador siempre añade al final.
"""
import json
from datetime import datetime
from pathlib import Path

from model.lectura import Lectura
from model.lista_enlazada import ListaEnlazada


def primera_posicion_desde(lecturas: list[Lectura], fecha: str) -> int:
    """Búsqueda binaria: la primera posición con fecha >= fecha (len(lecturas) si no hay ninguna).

    Las fechas ISO ("2026-12-11T15:20:00") se ordenan igual como texto que como fecha.
    En cada paso se descarta la mitad, así que con n lecturas hacen falta unos log2(n) pasos.
    """
    izquierda, derecha = 0, len(lecturas)
    while izquierda < derecha:
        mitad = (izquierda + derecha) // 2
        if lecturas[mitad].fecha_hora < fecha:
            izquierda = mitad + 1
        else:
            derecha = mitad
    return izquierda


def primera_posicion_despues(lecturas: list[Lectura], fecha: str) -> int:
    """Búsqueda binaria: la primera posición con fecha > fecha."""
    izquierda, derecha = 0, len(lecturas)
    while izquierda < derecha:
        mitad = (izquierda + derecha) // 2
        if lecturas[mitad].fecha_hora <= fecha:
            izquierda = mitad + 1
        else:
            derecha = mitad
    return izquierda


class RepositorioLecturas:

    def __init__(self, ruta: Path = Path("data/lecturas.json")) -> None:
        self.ruta = Path(ruta)
        self._lecturas = ListaEnlazada()
        self._por_sensor = {}
        self._ultimas = {}
        # Índice para la búsqueda binaria: necesita ir directo a la posición del medio, y
        # eso una lista enlazada no lo permite. Los datos siguen en las ListaEnlazada.
        self._indice = {}
        if self.ruta.exists():
            with self.ruta.open(encoding="utf-8") as fichero:
                for datos in json.load(fichero):
                    self._guardar_en_memoria(Lectura.desde_dict(datos))

    def _guardar_en_memoria(self, lectura: Lectura) -> None:
        self._lecturas.insertar(lectura)
        if lectura.sensor not in self._por_sensor:
            self._por_sensor[lectura.sensor] = ListaEnlazada()
            self._indice[lectura.sensor] = []
        self._por_sensor[lectura.sensor].insertar(lectura)
        self._indice[lectura.sensor].append(lectura)
        self._ultimas[lectura.sensor] = lectura

    def anadir(self, lecturas: ListaEnlazada) -> None:
        """Añade las lecturas al final del fichero."""
        for lectura in lecturas:
            self._guardar_en_memoria(lectura)
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        # json solo sabe escribir un array a partir de una list: la creamos
        # aquí, justo al escribir, y no la usamos para guardar datos.
        datos = [lectura.to_dict() for lectura in self._lecturas]
        with self.ruta.open("w", encoding="utf-8") as fichero:
            json.dump(datos, fichero, ensure_ascii=False, indent=2)

    def de_sensor(self, id_sensor: str) -> ListaEnlazada:
        """Todas las lecturas de ese sensor, de la más antigua a la más reciente.

        Es la lista que guarda el repositorio: solo para leerla, no la modifiques.
        """
        return self._por_sensor.get(id_sensor, ListaEnlazada())

    def ultima(self, id_sensor: str) -> Lectura | None:
        """La lectura más reciente de ese sensor, o None si todavía no tiene."""
        return self._ultimas.get(id_sensor)

    def entre(self, id_sensor: str, desde: datetime | None = None, hasta: datetime | None = None) -> ListaEnlazada:
        """Las lecturas de ese sensor con desde <= fecha <= hasta (None = sin límite), en orden.

        Con búsqueda binaria se salta directamente a la primera lectura del periodo.
        """
        resultado = ListaEnlazada()
        indice = self._indice.get(id_sensor)
        if not indice:
            return resultado
        inicio = 0 if desde is None else primera_posicion_desde(indice, desde.isoformat(timespec="seconds"))
        fin = len(indice) if hasta is None else primera_posicion_despues(indice, hasta.isoformat(timespec="seconds"))
        for posicion in range(inicio, fin):
            resultado.insertar(indice[posicion])
        return resultado
