import pytest

from controller.historial_alertas_controller import HistorialAlertasController
from controller.navegacion import puede_acceder
from model.alerta import Alerta
from model.lista_enlazada import ListaEnlazada
from model.sensor import SensorLuz, SensorNivelDeposito, SensorTemperatura
from model.usuario import Administrador, JefeSanidad, Pendiente, ResponsableCarpa, TecnicoLogistica
from model.zona import Zona
from persistence.repositorio_alertas import RepositorioAlertas
from persistence.repositorio_zonas import RepositorioZonas


def lista_de(*elementos):
    lista = ListaEnlazada()
    for elemento in elementos:
        lista.insertar(elemento)
    return lista


def cuenta(clase, usuario):
    return clase("Persona de prueba", usuario, "hash-no-usado", "sal-no-usada")


@pytest.fixture
def contexto(tmp_path):
    zonas = RepositorioZonas(tmp_path / "zonas.json")
    carpa = Zona("Z1", "Hospitalización", "carpa", "carpa")
    carpa.anadir_sensor(SensorTemperatura("S1", "Temperatura", 28, 32))
    carpa.anadir_sensor(SensorLuz("S2", "Luz", 40, 20))
    tecnica = Zona("Z2", "Suministros", "zona_tecnica", "logistica")
    tecnica.anadir_sensor(SensorNivelDeposito("S3", "Depósito", 50, 20))
    for zona in (carpa, tecnica, Zona("Z3", "Exterior", "exterior")):
        zonas.anadir(zona)
    alertas = RepositorioAlertas(tmp_path / "alertas.json")
    alertas.anadir(lista_de(
        Alerta("Z1", "S1", "temperatura", 33, "°C", "critico", "2026-12-04T18:00:00"),
        Alerta("Z1", "S2", "luz", 35, "%", "aviso", "2026-12-04T18:02:00"),
        Alerta("Z2", "S3", "nivel_deposito", 20, "%", "critico", "2026-12-04T18:01:00"),
        Alerta("Z9", "S99", "humo_gas", 80, "%", "critico", "2026-12-04T18:03:00"),
    ))
    return zonas, alertas, HistorialAlertasController(zonas, alertas)


def test_consultar_devuelve_datos_enriquecidos_ordenados_por_fecha_descendente(contexto):
    _, _, historial = contexto

    resultado = historial.consultar(cuenta(JefeSanidad, "jefe"))

    assert isinstance(resultado, list)
    assert [fila["fecha_hora"] for fila in resultado] == [
        "2026-12-04T18:03:00", "2026-12-04T18:02:00",
        "2026-12-04T18:01:00", "2026-12-04T18:00:00",
    ]
    assert resultado[-1] == {
        "zona": "Z1", "sensor": "S1", "tipo": "temperatura", "valor": 33,
        "unidad": "°C", "nivel": "critico", "fecha_hora": "2026-12-04T18:00:00",
        "zona_nombre": "Hospitalización", "sensor_nombre": "Temperatura",
    }
    assert resultado[0]["zona_nombre"] == "Z9"
    assert resultado[0]["sensor_nombre"] == "S99"


@pytest.mark.parametrize(
    ("clase", "usuario", "ids_zonas", "sensores"),
    [
        (JefeSanidad, "jefe", {"Z1", "Z2", "Z3", "Z9"}, {"S1", "S2", "S3", "S99"}),
        (ResponsableCarpa, "carpa", {"Z1"}, {"S1", "S2"}),
        (TecnicoLogistica, "logistica", {"Z2"}, {"S3"}),
        (ResponsableCarpa, "sin_asignar", set(), set()),
        (Administrador, "admin", set(), set()),
        (Pendiente, "pendiente", set(), set()),
    ],
    ids=("jefe", "carpa", "logistica", "sin-asignacion", "admin", "pendiente"),
)
def test_cada_rol_consulta_solo_las_zonas_permitidas(
    contexto, clase, usuario, ids_zonas, sensores
):
    _, _, historial = contexto
    actual = cuenta(clase, usuario)

    assert {zona["id"] for zona in historial.zonas(actual)} == ids_zonas
    assert {fila["sensor"] for fila in historial.consultar(actual)} == sensores


def test_zonas_del_jefe_incluye_el_nombre_id_de_una_zona_eliminada(contexto):
    _, _, historial = contexto

    por_id = {zona["id"]: zona for zona in historial.zonas(cuenta(JefeSanidad, "jefe"))}

    assert por_id["Z1"] == {"id": "Z1", "nombre": "Hospitalización"}
    assert por_id["Z9"] == {"id": "Z9", "nombre": "Z9"}


@pytest.mark.parametrize(
    ("clase", "usuario", "id_ajeno"),
    [(ResponsableCarpa, "carpa", "Z2"), (TecnicoLogistica, "logistica", "Z1"),
     (ResponsableCarpa, "carpa", "Z9"), (ResponsableCarpa, "carpa", "Z404")],
)
def test_un_filtro_forzado_no_permite_consultar_una_zona_ajena(
    contexto, clase, usuario, id_ajeno
):
    _, _, historial = contexto

    assert historial.consultar(cuenta(clase, usuario), id_ajeno) == "No tienes acceso a esa zona"


def test_el_filtro_selecciona_una_zona_y_el_jefe_puede_ver_una_eliminada(contexto):
    _, _, historial = contexto
    jefe = cuenta(JefeSanidad, "jefe")

    assert {fila["sensor"] for fila in historial.consultar(jefe, "Z1")} == {"S1", "S2"}
    assert {fila["sensor"] for fila in historial.consultar(jefe, "Z9")} == {"S99"}
    assert historial.consultar(jefe, "Z404") == []


def test_consultar_y_listar_zonas_no_escriben_ni_modifican_el_historial(contexto, monkeypatch):
    zonas, alertas, historial = contexto
    antes_zonas = zonas.ruta.read_bytes()
    antes_alertas = alertas.ruta.read_bytes()

    def escritura_no_permitida(*args, **kwargs):
        pytest.fail("Una consulta de historial intentó añadir alertas")

    monkeypatch.setattr(RepositorioAlertas, "anadir", escritura_no_permitida)
    jefe = cuenta(JefeSanidad, "jefe")
    assert len(historial.consultar(jefe)) == 4
    assert len(historial.consultar(jefe)) == 4
    historial.zonas(jefe)

    assert zonas.ruta.read_bytes() == antes_zonas
    assert alertas.ruta.read_bytes() == antes_alertas


def test_consulta_ve_alertas_persistidas_por_otra_instancia_y_al_reabrir(contexto):
    zonas, alertas, historial = contexto
    nueva = Alerta("Z1", "S1", "temperatura", 34, "°C", "critico", "2026-12-04T18:05:00")
    RepositorioAlertas(alertas.ruta).anadir(lista_de(nueva))
    jefe = cuenta(JefeSanidad, "jefe")

    resultado = historial.consultar(jefe)
    reabierto = HistorialAlertasController(
        RepositorioZonas(zonas.ruta), RepositorioAlertas(alertas.ruta)
    )

    assert len(resultado) == 5
    assert resultado[0]["valor"] == 34
    assert reabierto.consultar(jefe) == resultado


def test_la_reasignacion_vigente_retira_el_acceso_al_responsable_anterior(contexto):
    zonas, _, historial = contexto
    anterior = cuenta(ResponsableCarpa, "carpa")
    assert len(historial.consultar(anterior)) == 2
    otro_repo = RepositorioZonas(zonas.ruta)
    editada = otro_repo.buscar("Z1")
    editada.responsable = "nuevo_responsable"
    otro_repo.actualizar(editada)

    assert historial.consultar(anterior) == []
    assert historial.zonas(anterior) == []
    assert historial.consultar(anterior, "Z1") == "No tienes acceso a esa zona"
    assert len(historial.consultar(cuenta(ResponsableCarpa, "nuevo_responsable"))) == 2


def test_eliminar_un_sensor_conserva_la_alerta_y_usa_su_id_como_nombre(contexto):
    zonas, _, historial = contexto
    otro_repo = RepositorioZonas(zonas.ruta)
    editada = otro_repo.buscar("Z1")
    editada.eliminar_sensor("S2")
    otro_repo.actualizar(editada)

    resultado = historial.consultar(cuenta(ResponsableCarpa, "carpa"))

    assert len(resultado) == 2
    borrado = next(fila for fila in resultado if fila["sensor"] == "S2")
    assert (borrado["zona_nombre"], borrado["sensor_nombre"]) == ("Hospitalización", "S2")


def test_eliminar_una_zona_conserva_su_historial_solo_para_el_jefe(contexto):
    zonas, _, historial = contexto
    RepositorioZonas(zonas.ruta).eliminar("Z1")

    resultado = historial.consultar(cuenta(JefeSanidad, "jefe"), "Z1")

    assert len(resultado) == 2
    assert all(fila["zona_nombre"] == "Z1" for fila in resultado)
    assert {fila["sensor_nombre"] for fila in resultado} == {"S1", "S2"}
    assert historial.consultar(cuenta(ResponsableCarpa, "carpa")) == []


def test_cambiar_umbrales_no_reclasifica_la_alerta_historica(contexto):
    zonas, _, historial = contexto
    otro_repo = RepositorioZonas(zonas.ruta)
    editada = otro_repo.buscar("Z1")
    editada.buscar_sensor("S1").umbral_aviso = 35
    editada.buscar_sensor("S1").umbral_critico = 40
    otro_repo.actualizar(editada)

    resultado = historial.consultar(cuenta(JefeSanidad, "jefe"), "Z1")

    temperatura = next(fila for fila in resultado if fila["sensor"] == "S1")
    assert (temperatura["valor"], temperatura["nivel"]) == (33, "critico")


def test_historial_vacio_no_crea_el_archivo_al_consultarlo(tmp_path):
    zonas = RepositorioZonas(tmp_path / "zonas.json")
    alertas = RepositorioAlertas(tmp_path / "alertas.json")
    historial = HistorialAlertasController(zonas, alertas)

    assert historial.consultar(cuenta(JefeSanidad, "jefe")) == []
    assert historial.zonas(cuenta(JefeSanidad, "jefe")) == []
    assert not alertas.ruta.exists()


@pytest.mark.parametrize(
    ("clase", "permitido"),
    [(JefeSanidad, True), (ResponsableCarpa, True), (TecnicoLogistica, True),
     (Administrador, False), (Pendiente, False)],
)
def test_la_ruta_del_historial_solo_admite_roles_operativos(clase, permitido):
    assert puede_acceder(clase.ROL, "/historial-alertas") is permitido


@pytest.mark.parametrize(
    ("clase", "todas"),
    [(JefeSanidad, True), (ResponsableCarpa, False), (TecnicoLogistica, False)],
)
def test_solo_el_jefe_ve_las_alertas_de_todas_las_zonas(contexto, clase, todas):
    _, _, controlador = contexto

    assert controlador.ve_todas_las_zonas(clase("Ana", "ana", "hash", "sal")) is todas
