"""Datos de demostración: usuarios, zonas y varios días de lecturas. Responsable: Ivan (OME-77).

Lo pidió el profesor el 2/12: la aplicación con los datos en JSON terminada con
datos ficticios de varios usuarios en varias condiciones.

- data/usuarios.json y data/zonas.json van en el repositorio con los datos de demo.
- data/lecturas.json y data/alertas.json no se suben a Git (.gitignore): si faltan,
  main.py las genera al arrancar con este módulo, terminando en la hora actual.
  Así el histórico nunca es de hace días y la predicción del depósito funciona.

Uso desde terminal (vuelve a crear todo en data/; conserva los usuarios que ya haya):
    python -m service.datos_demo
    python -m service.datos_demo --solo-lecturas --dias 3 --semilla 2026
"""
import argparse
import math
from datetime import datetime, timedelta
from pathlib import Path

from model.lectura import Lectura
from model.lista_enlazada import ListaEnlazada
from model.sensor import Sensor
from model.usuario import crear_usuario, hashear
from model.zona import crear_zona
from persistence.repositorio_alertas import RepositorioAlertas
from persistence.repositorio_json import RepositorioJSON
from persistence.repositorio_lecturas import RepositorioLecturas
from persistence.repositorio_zonas import RepositorioZonas
from service.alertas import alertas_de_ronda
from service.simulador import RUIDO, VUELTA_A_LO_NORMAL, Simulador, _es_critico, _valor_normal

CARPETA = Path("data")
CONTRASENA_DEMO = "omero123"  # la misma que los usuarios de prueba de OME-22
DIAS = 3
MINUTOS_ENTRE = 10
SEMILLA = 2026

# (nombre, usuario, rol). Los cuatro primeros son los usuarios de prueba de siempre.
USUARIOS = (
    ("Jefe de prueba", "jefe", "jefe_sanidad"),
    ("Responsable de prueba", "carpa", "responsable_carpa"),
    ("Técnico de prueba", "logistica", "tecnico_logistica"),
    ("Administrador de prueba", "admin", "administrador"),
    ("Laura Ortega", "carpa2", "responsable_carpa"),
    ("Pablo Ruiz", "carpa3", "responsable_carpa"),
    ("Sergio Navarro", "logistica2", "tecnico_logistica"),
    ("Nuria Campos", "pendiente1", "pendiente"),
    ("Diego Martín", "pendiente2", "pendiente"),
)


def _carpa(id_zona: str, nombre: str, responsable: str, sensores: tuple[str, str, str, str],
           actuadores: tuple[str, str], ventilador: bool, estado: str) -> dict:
    temperatura, humedad, aire, luz = sensores
    id_ventilador, id_semaforo = actuadores
    return {
        "id": id_zona, "nombre": nombre, "tipo": "carpa", "responsable": responsable,
        "sensores": [
            {"id": temperatura, "nombre": "DHT22 temperatura", "tipo": "temperatura",
             "umbral_aviso": 28, "umbral_critico": 32},
            {"id": humedad, "nombre": "DHT22 humedad", "tipo": "humedad",
             "umbral_aviso": 60, "umbral_critico": 70},
            {"id": aire, "nombre": "MQ-135 calidad del aire", "tipo": "calidad_aire",
             "umbral_aviso": 20, "umbral_critico": 50},
            {"id": luz, "nombre": "LDR luz", "tipo": "luz", "umbral_aviso": 40, "umbral_critico": 20},
        ],
        "actuadores": [
            {"id": id_ventilador, "nombre": "Ventilador", "tipo": "ventilador", "encendido": ventilador},
            {"id": id_semaforo, "nombre": "Semáforo de la carpa", "tipo": "led_semaforo",
             "encendido": True, "estado": estado},
        ],
    }


# Tres carpas, la zona técnica y el exterior, cada una con su responsable. Los ids de
# Z1 a Z3 son los de siempre; los actuadores quedan como corresponde a la última ronda.
ZONAS = (
    _carpa("Z1", "Carpa de hospitalización", "carpa", ("S1", "S2", "S3", "S4"), ("A1", "A2"),
           ventilador=False, estado="normal"),
    {
        "id": "Z2", "nombre": "Zona técnica", "tipo": "zona_tecnica", "responsable": "logistica",
        "sensores": [
            {"id": "S5", "nombre": "MQ-2 humo y gas", "tipo": "humo_gas",
             "umbral_aviso": 20, "umbral_critico": 50},
            {"id": "S6", "nombre": "HC-SR04 depósito de agua", "tipo": "nivel_deposito",
             "umbral_aviso": 50, "umbral_critico": 20},
        ],
        "actuadores": [
            {"id": "A3", "nombre": "LEDs de evacuación", "tipo": "led_evacuacion", "encendido": True},
        ],
    },
    {
        "id": "Z3", "nombre": "Exterior del campamento", "tipo": "exterior", "responsable": "logistica2",
        "sensores": [
            {"id": "S7", "nombre": "Anemómetro viento", "tipo": "viento",
             "umbral_aviso": 30, "umbral_critico": 50},
        ],
        "actuadores": [],
    },
    _carpa("Z4", "Carpa de triaje", "carpa2", ("S8", "S9", "S10", "S11"), ("A4", "A5"),
           ventilador=False, estado="aviso"),
    _carpa("Z5", "Carpa de aislamiento", "carpa3", ("S12", "S13", "S14", "S15"), ("A6", "A7"),
           ventilador=True, estado="critico"),
)

# Situaciones del histórico: (sensor, desde, hasta, inicio, pico). Entre "desde" y "hasta"
# horas antes del final, el valor va de "inicio" a "pico" y vuelve (forma de campana).
EPISODIOS = (
    ("S8", 30, 26, 27.0, 33.5),   # ola de calor en la carpa de triaje: aviso y crítico
    ("S5", 20, 19, 30.0, 72.0),   # humo en la zona técnica: crítico
    ("S4", 14, 13, 30.0, 12.0),   # corte de luz en la carpa de hospitalización (la luz es INVERSO)
    ("S7", 9, 7.5, 25.0, 58.0),   # ráfagas de viento en el exterior
    ("S14", 4, 3, 22.0, 45.0),    # aire cargado en la carpa de aislamiento: aviso
)
# Cómo acaba cada zona (lo que se ve al entrar): (sensor, inicio, final). Se llega en la última hora.
FINAL = (
    ("S8", 26.0, 29.8),   # carpa de triaje en aviso por temperatura
    ("S14", 18.0, 56.0),  # carpa de aislamiento en crítico por calidad del aire
    ("S5", 8.0, 62.0),    # humo crítico en la zona técnica: LEDs de evacuación encendidos
    ("S7", 18.0, 36.0),   # viento en aviso
)
HORAS_FINAL = 1
# El simulador da un pico al azar en 1 de cada 20 lecturas. En el histórico de demo solo se
# deja pasar 1 de cada 10 de esos picos (1 de cada 200 lecturas), para que las situaciones
# de EPISODIOS se distingan. Con la app abierta, el simulador sigue como siempre.
PICOS_QUE_QUEDAN = 0.1
# El depósito se rellena a esta hora antes del final, así al entrar lleva horas bajando:
# está en aviso y tiene lecturas de sobra para la predicción (OME-65).
RELLENO_DEPOSITO = ("S6", 8, 95.0)


class _LecturasEnMemoria:
    """Lo mínimo que usa el simulador, sin reescribir el fichero en cada ronda."""

    def __init__(self) -> None:
        self.todas = ListaEnlazada()
        self._ultimas = {}

    def anadir(self, lecturas: ListaEnlazada) -> None:
        for lectura in lecturas:
            self.todas.insertar(lectura)
            self._ultimas[lectura.sensor] = lectura

    def ultima(self, id_sensor: str) -> Lectura | None:
        return self._ultimas.get(id_sensor)


class _SimuladorDemo(Simulador):
    """El simulador de OME-33 con las situaciones de EPISODIOS y FINAL encima."""

    def __init__(self, repo_zonas, repo_lecturas, semilla: int, fin: datetime) -> None:
        super().__init__(repo_zonas, repo_lecturas, semilla)
        self.fin = fin
        self.momento = fin
        self._rellenado = False

    def _ronda(self, momento: datetime) -> ListaEnlazada:
        self.momento = momento
        return super()._ronda(momento)

    def _horas_antes(self) -> float:
        return (self.fin - self.momento).total_seconds() / 3600

    def _siguiente_valor(self, sensor: Sensor) -> float:
        valor = super()._siguiente_valor(sensor)
        horas = self._horas_antes()
        id_deposito, horas_relleno, nivel_relleno = RELLENO_DEPOSITO
        if sensor.id == id_deposito and horas <= horas_relleno and not self._rellenado:
            self._rellenado = True
            return nivel_relleno
        for id_sensor, desde, hasta, inicio, pico in EPISODIOS:
            if id_sensor == sensor.id and hasta <= horas <= desde:
                avance = (desde - horas) / (desde - hasta)
                return inicio + (pico - inicio) * math.sin(math.pi * avance)
        for id_sensor, inicio, final in FINAL:
            if id_sensor == sensor.id and horas <= HORAS_FINAL:
                return inicio + (final - inicio) * (HORAS_FINAL - horas) / HORAS_FINAL
        return valor

    def _pico(self, sensor: Sensor) -> float:
        # En la última hora no hay picos al azar: el final lo deciden FINAL y el resto queda normal.
        if self._horas_antes() > HORAS_FINAL and self._azar.random() < PICOS_QUE_QUEDAN:
            return super()._pico(sensor)
        return self._sin_pico(sensor)

    def _sin_pico(self, sensor: Sensor) -> float:
        """El valor que habría dado el simulador sin pico (misma fórmula que OME-33)."""
        anterior = self.repo_lecturas.ultima(sensor.id)
        normal = _valor_normal(sensor)
        actual = normal if anterior is None or _es_critico(sensor, anterior.valor) else anterior.valor
        minimo, maximo = sensor.RANGO
        nuevo = actual + VUELTA_A_LO_NORMAL * (normal - actual) + self._azar.gauss(0, RUIDO * (maximo - minimo))
        return min(max(nuevo, minimo), maximo)


def crear_usuarios(ruta: Path) -> None:
    """Añade los usuarios de USUARIOS que falten; los que ya existen no se tocan."""
    repositorio = RepositorioJSON(ruta)
    for nombre, usuario, rol in USUARIOS:
        if repositorio.buscar_por_usuario(usuario) is None:
            sal, contrasena_hash = hashear(CONTRASENA_DEMO)
            repositorio.anadir(crear_usuario(
                {"nombre": nombre, "usuario": usuario, "rol": rol, "sal": sal, "hash": contrasena_hash}
            ))


def crear_zonas(ruta: Path) -> None:
    """Sustituye las zonas por las de ZONAS."""
    ruta.unlink(missing_ok=True)
    repositorio = RepositorioZonas(ruta)
    for datos in ZONAS:
        repositorio.anadir(crear_zona(datos))


def crear_lecturas(carpeta: Path = CARPETA, dias: int = DIAS, semilla: int = SEMILLA,
                   fin: datetime | None = None) -> int:
    """Histórico de varios días que termina en "fin" (ahora), con sus alertas. Devuelve las rondas."""
    fin = (fin or datetime.now()).replace(second=0, microsecond=0)
    rondas = dias * 24 * 60 // MINUTOS_ENTRE
    zonas = RepositorioZonas(carpeta / "zonas.json")
    memoria = _LecturasEnMemoria()
    simulador = _SimuladorDemo(zonas, memoria, semilla, fin)
    alertas = ListaEnlazada()
    for numero in range(rondas):
        momento = fin - timedelta(minutes=MINUTOS_ENTRE * (rondas - 1 - numero))
        for alerta in alertas_de_ronda(zonas.listar(), simulador._ronda(momento)):
            alertas.insertar(alerta)

    # Se escribe una sola vez al final (el simulador normal reescribe el fichero en cada ronda).
    ruta_lecturas = carpeta / "lecturas.json"
    ruta_alertas = carpeta / "alertas.json"
    ruta_lecturas.unlink(missing_ok=True)
    ruta_alertas.unlink(missing_ok=True)
    RepositorioLecturas(ruta_lecturas).anadir(memoria.todas)
    RepositorioAlertas(ruta_alertas).anadir(alertas)
    return rondas


def preparar_lecturas(carpeta: Path = CARPETA) -> bool:
    """Lo llama main.py al arrancar: crea el histórico si todavía no hay lecturas."""
    if (carpeta / "lecturas.json").exists():
        return False
    crear_lecturas(carpeta)
    return True


def crear_todo(carpeta: Path = CARPETA, dias: int = DIAS, semilla: int = SEMILLA) -> int:
    crear_usuarios(carpeta / "usuarios.json")
    crear_zonas(carpeta / "zonas.json")
    return crear_lecturas(carpeta, dias, semilla)


def main(argumentos: list[str] | None = None) -> None:
    lector = argparse.ArgumentParser(description="Crea los datos de demostración en data/.")
    lector.add_argument("--dias", type=int, default=DIAS, help="días de histórico")
    lector.add_argument("--semilla", type=int, default=SEMILLA, help="para repetir los mismos valores")
    lector.add_argument("--solo-lecturas", action="store_true",
                        help="no toca usuarios ni zonas; solo rehace lecturas y alertas")
    lector.add_argument("--carpeta", type=Path, default=CARPETA, help=argparse.SUPPRESS)
    opciones = lector.parse_args(argumentos)
    if opciones.solo_lecturas:
        rondas = crear_lecturas(opciones.carpeta, opciones.dias, opciones.semilla)
    else:
        rondas = crear_todo(opciones.carpeta, opciones.dias, opciones.semilla)
    print(f"Datos de demo creados en {opciones.carpeta}: {rondas} rondas cada {MINUTOS_ENTRE} minutos")


if __name__ == "__main__":
    main()