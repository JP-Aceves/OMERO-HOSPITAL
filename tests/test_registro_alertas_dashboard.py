import json

import pytest

from controller.actuadores_controller import ActuadoresController
from controller.dashboard_controller import DashboardController
from controller.historial_alertas_controller import HistorialAlertasController
from model.actuador import Actuador
from model.lectura import Lectura
from model.lista_enlazada import ListaEnlazada
from model.sensor import SensorHumoGas, SensorLuz, SensorNivelDeposito, SensorTemperatura
from model.usuario import JefeSanidad
from model.zona import Zona
from persistence.repositorio_alertas import RepositorioAlertas
from persistence.repositorio_lecturas import RepositorioLecturas
from persistence.repositorio_zonas import RepositorioZonas


def lista_de(*elementos):
    lista = ListaEnlazada()
    for elemento in elementos:
        lista.insertar(elemento)
    return lista


def temperatura(valor, fecha="2026-12-04T18:00:00"):
    return Lectura("Z1", "S1", "temperatura", valor, "°C", fecha)


class SimuladorDeRondas:
    def __init__(self, repo_zonas, ruta_lecturas, rondas):
        self.repo_zonas = repo_zonas
        self.ruta_lecturas = ruta_lecturas
        self.rondas = iter(rondas)
        self.llamadas = 0

    def generar_ronda(self):
        self.llamadas += 1
        lote = lista_de(*next(self.rondas))
        # Como main.py, el simulador persiste fuera del repositorio del dashboard.
        RepositorioLecturas(self.ruta_lecturas).anadir(lote)
        return lote


@pytest.fixture
def entorno(tmp_path):
    zonas = RepositorioZonas(tmp_path / "zonas.json")
    carpa = Zona("Z1", "Hospitalización", "carpa", "carpa")
    carpa.anadir_sensor(SensorTemperatura("S1", "Temperatura", 28, 32))
    carpa.anadir_sensor(SensorHumoGas("S2", "Humo", 20, 50))
    carpa.anadir_actuador(Actuador("A1", "Semáforo", "led_semaforo"))
    carpa.anadir_actuador(Actuador("A2", "Evacuación", "led_evacuacion"))
    zonas.anadir(carpa)
    lecturas = RepositorioLecturas(tmp_path / "datos" / "lecturas.json")
    alertas = RepositorioAlertas(tmp_path / "auditoria" / "incidencias.json")

    def crear(*rondas):
        simulador = SimuladorDeRondas(RepositorioZonas(zonas.ruta), lecturas.ruta, rondas)
        dashboard = DashboardController(zonas, lecturas, simulador, repo_alertas=alertas)
        return dashboard, simulador

    return zonas, lecturas, alertas, crear


def test_actualizar_persiste_las_nuevas_alertas_y_reabrir_conserva_el_historial(entorno):
    zonas, lecturas, alertas, crear = entorno
    dashboard, simulador = crear(
        (temperatura(33),), (temperatura(34, "2026-12-04T18:01:00"),)
    )

    dashboard.actualizar()
    dashboard.actualizar()

    persistidas = list(RepositorioAlertas(alertas.ruta).listar())
    assert simulador.llamadas == 2
    assert [alerta.valor for alerta in persistidas] == [33, 34]
    assert all(alerta.nivel == "critico" for alerta in persistidas)
    assert len(RepositorioLecturas(lecturas.ruta).de_sensor("S1")) == 2
    datos = json.loads(alertas.ruta.read_text(encoding="utf-8"))
    assert datos == [alerta.to_dict() for alerta in persistidas]
    assert set(datos[0]) == {"zona", "sensor", "tipo", "valor", "unidad", "nivel", "fecha_hora"}
    historial = HistorialAlertasController(
        RepositorioZonas(zonas.ruta), RepositorioAlertas(alertas.ruta)
    )
    jefe = JefeSanidad("Jefe", "jefe", "hash-no-usado", "sal-no-usada")
    assert [fila["valor"] for fila in historial.consultar(jefe)] == [34, 33]
    assert not lecturas.ruta.with_name("alertas.json").exists()


def test_si_no_se_inyecta_repositorio_usa_alertas_junto_a_lecturas(entorno):
    zonas, lecturas, _, _ = entorno
    simulador = SimuladorDeRondas(zonas, lecturas.ruta, [(temperatura(33),)])
    dashboard = DashboardController(zonas, lecturas, simulador)

    dashboard.actualizar()

    persistidas = list(RepositorioAlertas(lecturas.ruta.with_name("alertas.json")).listar())
    assert len(persistidas) == 1
    assert persistidas[0].valor == 33


def test_una_ronda_normal_resuelve_la_activa_sin_borrar_su_historial(entorno):
    _, _, alertas, crear = entorno
    dashboard, _ = crear((temperatura(33),), (temperatura(25, "2026-12-04T18:01:00"),))
    dashboard.actualizar()
    guardado = alertas.ruta.read_bytes()

    dashboard.actualizar()

    assert dashboard.alertas() == []
    assert alertas.ruta.read_bytes() == guardado
    assert len(alertas.listar()) == 1


def test_dos_valores_distintos_del_mismo_sensor_y_segundo_son_dos_registros(entorno):
    _, _, alertas, crear = entorno
    dashboard, _ = crear((temperatura(33),), (temperatura(34),))

    dashboard.actualizar()
    dashboard.actualizar()

    persistidas = list(RepositorioAlertas(alertas.ruta).listar())
    assert len(persistidas) == 2
    assert {alerta.valor for alerta in persistidas} == {33, 34}
    assert {alerta.fecha_hora for alerta in persistidas} == {"2026-12-04T18:00:00"}


def test_cambiar_el_umbral_no_reescribe_la_clasificacion_del_pasado(entorno):
    zonas, _, alertas, crear = entorno
    dashboard, _ = crear((temperatura(33),), (temperatura(33, "2026-12-04T18:01:00"),))
    dashboard.actualizar()
    otro_repo = RepositorioZonas(zonas.ruta)
    editada = otro_repo.buscar("Z1")
    editada.buscar_sensor("S1").umbral_aviso = 35
    editada.buscar_sensor("S1").umbral_critico = 40
    otro_repo.actualizar(editada)

    dashboard.actualizar()

    persistidas = list(alertas.listar())
    assert len(persistidas) == 1
    assert (persistidas[0].valor, persistidas[0].nivel) == (33, "critico")
    assert dashboard.alertas() == []


@pytest.mark.parametrize(
    ("clase", "aviso", "valor", "nivel"),
    [(SensorLuz, 40, 40, "aviso"), (SensorLuz, 40, 20, "critico"),
     (SensorLuz, 40, 41, None), (SensorNivelDeposito, 50, 50, "aviso"),
     (SensorNivelDeposito, 50, 20, "critico"), (SensorNivelDeposito, 50, 51, None)],
    ids=("luz-aviso", "luz-critico", "luz-normal", "deposito-aviso", "deposito-critico", "deposito-normal"),
)
def test_el_historial_respeta_los_sensores_inversos(tmp_path, clase, aviso, valor, nivel):
    zonas = RepositorioZonas(tmp_path / "zonas.json")
    zona = Zona("Z1", "Carpa", "carpa")
    sensor = clase("S1", "Sensor inverso", aviso, 20)
    zona.anadir_sensor(sensor)
    zonas.anadir(zona)
    lecturas = RepositorioLecturas(tmp_path / "lecturas.json")
    alertas = RepositorioAlertas(tmp_path / "alertas.json")
    lectura = Lectura("Z1", "S1", sensor.TIPO, valor, sensor.UNIDAD, "2026-12-04T18:00:00")
    simulador = SimuladorDeRondas(zonas, lecturas.ruta, [(lectura,)])
    dashboard = DashboardController(zonas, lecturas, simulador, repo_alertas=alertas)

    dashboard.actualizar()

    persistidas = list(alertas.listar())
    assert len(persistidas) == (0 if nivel is None else 1)
    if nivel is not None:
        assert (persistidas[0].tipo, persistidas[0].valor, persistidas[0].nivel) == (
            sensor.TIPO, valor, nivel
        )


def test_el_login_no_inventa_historial_a_partir_de_lecturas_anteriores(entorno):
    zonas, lecturas, alertas, _ = entorno
    RepositorioLecturas(lecturas.ruta).anadir(lista_de(temperatura(33)))
    # La sesión se abre después de que existiera la lectura, con caché nueva.
    lecturas_nuevas = RepositorioLecturas(lecturas.ruta)
    simulador = SimuladorDeRondas(zonas, lecturas.ruta, [])
    dashboard = DashboardController(zonas, lecturas_nuevas, simulador, repo_alertas=alertas)

    dashboard.inicializar()

    assert simulador.llamadas == 0
    assert list(alertas.listar()) == []
    assert not alertas.ruta.exists()


def test_guarda_el_historial_antes_de_actualizar_semaforo_y_actuadores(entorno, monkeypatch):
    _, _, alertas, crear = entorno
    dashboard, _ = crear((temperatura(33),))
    pasos = []
    anadir_original = alertas.anadir

    def guardar(lote):
        anadir_original(lote)
        pasos.append("historial")

    def semaforo():
        assert len(RepositorioAlertas(alertas.ruta).listar()) == 1
        pasos.append("semaforo")

    def actuadores(self, lote):
        assert len(RepositorioAlertas(alertas.ruta).listar()) == 1
        pasos.append("actuadores")

    monkeypatch.setattr(alertas, "anadir", guardar)
    monkeypatch.setattr(dashboard, "_sincronizar_semaforos", semaforo)
    monkeypatch.setattr(ActuadoresController, "aplicar_alertas", actuadores)

    dashboard.actualizar()

    assert pasos == ["historial", "semaforo", "actuadores"]


def test_un_fallo_de_historial_se_reintenta_al_login_sin_perder_ni_generar_otra_ronda(
    entorno, monkeypatch
):
    zonas, lecturas, alertas, crear = entorno
    humo = Lectura("Z1", "S2", "humo_gas", 55, "%", "2026-12-04T18:00:00")
    dashboard, simulador = crear((temperatura(33), humo))
    anadir_original = alertas.anadir
    intentos = 0

    def fallo_dos_veces(lote):
        nonlocal intentos
        intentos += 1
        if intentos <= 2:
            raise OSError("Sin espacio para el historial")
        anadir_original(lote)

    monkeypatch.setattr(alertas, "anadir", fallo_dos_veces)

    with pytest.raises(OSError, match="Sin espacio"):
        dashboard.actualizar()
    assert simulador.llamadas == 1
    assert len(RepositorioLecturas(lecturas.ruta).de_sensor("S1")) == 1
    assert len(alertas.listar()) == 0
    assert all(not actuador.encendido for actuador in RepositorioZonas(zonas.ruta).buscar("Z1").actuadores)
    with pytest.raises(OSError, match="Sin espacio"):
        dashboard.actualizar()
    assert simulador.llamadas == 1

    dashboard.inicializar()

    assert intentos == 3
    assert simulador.llamadas == 1
    assert {alerta.sensor for alerta in RepositorioAlertas(alertas.ruta).listar()} == {"S1", "S2"}
    actuadores = list(RepositorioZonas(zonas.ruta).buscar("Z1").actuadores)
    assert next(actuador for actuador in actuadores if actuador.tipo == "led_semaforo").estado == "critico"
    assert next(actuador for actuador in actuadores if actuador.tipo == "led_evacuacion").encendido is True


def test_actualizar_recupera_el_lote_pendiente_antes_de_generar_la_siguiente_ronda(entorno, monkeypatch):
    _, _, alertas, crear = entorno
    dashboard, simulador = crear((temperatura(33),), (temperatura(34, "2026-12-04T18:01:00"),))
    anadir_original = alertas.anadir
    rondas_al_guardar = []

    def fallar_primero(lote):
        rondas_al_guardar.append(simulador.llamadas)
        if len(rondas_al_guardar) == 1:
            raise OSError("Fallo temporal")
        anadir_original(lote)

    monkeypatch.setattr(alertas, "anadir", fallar_primero)
    with pytest.raises(OSError, match="Fallo temporal"):
        dashboard.actualizar()

    dashboard.actualizar()

    assert rondas_al_guardar == [1, 1, 2]
    assert simulador.llamadas == 2
    assert [alerta.valor for alerta in RepositorioAlertas(alertas.ruta).listar()] == [33, 34]


def test_un_fallo_del_semaforo_posterior_no_pierde_ni_duplica_el_historial(entorno, monkeypatch):
    _, _, alertas, crear = entorno
    dashboard, simulador = crear((temperatura(33),))
    sincronizar_original = dashboard._sincronizar_semaforos

    def fallo_semaforo():
        raise OSError("No se pudo guardar el semáforo")

    monkeypatch.setattr(dashboard, "_sincronizar_semaforos", fallo_semaforo)
    with pytest.raises(OSError, match="semáforo"):
        dashboard.actualizar()
    assert len(alertas.listar()) == 1
    monkeypatch.setattr(dashboard, "_sincronizar_semaforos", sincronizar_original)

    dashboard.inicializar()

    assert simulador.llamadas == 1
    assert len(RepositorioAlertas(alertas.ruta).listar()) == 1
