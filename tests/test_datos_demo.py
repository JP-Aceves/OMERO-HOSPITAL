"""Pruebas de los datos de demostración (OME-77)."""
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from model.usuario import crear_usuario, hashear
from persistence.repositorio_alertas import RepositorioAlertas
from persistence.repositorio_json import RepositorioJSON
from persistence.repositorio_lecturas import RepositorioLecturas
from persistence.repositorio_zonas import RepositorioZonas
from service import datos_demo
from service.estado import estado_sensor
from service.prediccion import predecir_vaciado, ultimo_tramo

RAIZ = Path(__file__).resolve().parent.parent
FIN = datetime(2026, 12, 11, 12, 0)


@pytest.fixture
def carpeta(tmp_path):
    """Usuarios, zonas y tres días de lecturas que terminan en FIN."""
    datos_demo.crear_usuarios(tmp_path / "usuarios.json")
    datos_demo.crear_zonas(tmp_path / "zonas.json")
    datos_demo.crear_lecturas(tmp_path, fin=FIN)
    return tmp_path


def _estados(carpeta, id_sensor):
    sensor = next(
        s for z in RepositorioZonas(carpeta / "zonas.json").listar() for s in z.sensores if s.id == id_sensor
    )
    return {estado_sensor(sensor, lectura.valor)
            for lectura in RepositorioLecturas(carpeta / "lecturas.json").de_sensor(id_sensor)}


# ---------- usuarios ----------

def test_hay_varios_usuarios_por_rol_y_todos_entran_con_la_contrasena_de_demo(carpeta):
    usuarios = RepositorioJSON(carpeta / "usuarios.json").cargar()

    roles = [usuario.ROL for usuario in usuarios]
    assert roles.count("responsable_carpa") == 3
    assert roles.count("tecnico_logistica") == 2
    assert roles.count("jefe_sanidad") == 1 and roles.count("administrador") == 1
    assert roles.count("pendiente") == 2
    assert all(usuario.verificar_password("omero123") for usuario in usuarios)


def test_no_toca_los_usuarios_que_ya_existen(tmp_path):
    ruta = tmp_path / "usuarios.json"
    repositorio = RepositorioJSON(ruta)
    for nombre, usuario, rol in (("Jefe", "jefe", "jefe_sanidad"), ("Pepe", "pepe", "responsable_carpa")):
        sal, contrasena_hash = hashear("otra")
        repositorio.anadir(crear_usuario(
            {"nombre": nombre, "usuario": usuario, "rol": rol, "sal": sal, "hash": contrasena_hash}
        ))

    datos_demo.crear_usuarios(ruta)

    usuarios = RepositorioJSON(ruta).cargar()
    assert len(usuarios) == len(datos_demo.USUARIOS) + 1
    assert RepositorioJSON(ruta).buscar_por_usuario("jefe").verificar_password("otra")
    assert RepositorioJSON(ruta).buscar_por_usuario("pepe") is not None


# ---------- zonas ----------

def test_tres_carpas_la_zona_tecnica_y_el_exterior_cada_una_con_su_responsable(carpeta):
    zonas = RepositorioZonas(carpeta / "zonas.json").listar()
    usuarios = RepositorioJSON(carpeta / "usuarios.json")

    tipos = [zona.tipo for zona in zonas]
    assert tipos.count("carpa") == 3 and tipos.count("zona_tecnica") == 1 and tipos.count("exterior") == 1
    for zona in zonas:
        rol = usuarios.buscar_por_usuario(zona.responsable).ROL
        # Reglas de asignación de OME-73
        assert rol == ("responsable_carpa" if zona.tipo == "carpa" else "tecnico_logistica")
    sensores = [s.id for z in zonas for s in z.sensores]
    actuadores = [a.id for z in zonas for a in z.actuadores]
    assert len(set(sensores)) == len(sensores) == 15
    assert len(set(actuadores)) == len(actuadores) == 7


# ---------- lecturas ----------

def test_el_historico_dura_tres_dias_y_acaba_en_la_hora_indicada(carpeta):
    lecturas = RepositorioLecturas(carpeta / "lecturas.json")
    del_humo = lecturas.de_sensor("S5")

    fechas = [lectura.fecha_hora for lectura in del_humo]
    assert len(fechas) == 3 * 24 * 6
    assert fechas == sorted(fechas)
    assert datetime.fromisoformat(fechas[-1]) == FIN
    assert FIN - datetime.fromisoformat(fechas[0]) == timedelta(days=3) - timedelta(minutes=10)
    assert len(json.loads((carpeta / "lecturas.json").read_text(encoding="utf-8"))) == 432 * 15


def test_hay_situaciones_normales_de_aviso_y_criticas(carpeta):
    assert _estados(carpeta, "S8") == {"normal", "aviso", "critico"}  # ola de calor en el triaje
    assert "critico" in _estados(carpeta, "S5")                        # humo en la zona técnica
    assert "critico" in _estados(carpeta, "S7")                        # ráfagas de viento
    assert _estados(carpeta, "S6") == {"normal", "aviso", "critico"}   # el depósito se vacía


def test_el_deposito_se_vacia_y_se_rellena(carpeta):
    niveles = [l.valor for l in RepositorioLecturas(carpeta / "lecturas.json").de_sensor("S6")]

    rellenados = sum(1 for antes, despues in zip(niveles, niveles[1:]) if despues - antes > 10)
    assert rellenados >= 3
    assert min(niveles) < 20


def test_al_entrar_cada_zona_esta_en_una_situacion_distinta(carpeta):
    lecturas = RepositorioLecturas(carpeta / "lecturas.json")
    estados = {}
    for zona in RepositorioZonas(carpeta / "zonas.json").listar():
        orden = ("normal", "aviso", "critico")
        estados[zona.id] = max(
            (estado_sensor(s, lecturas.ultima(s.id).valor) for s in zona.sensores), key=orden.index
        )

    assert estados == {"Z1": "normal", "Z2": "critico", "Z3": "aviso", "Z4": "aviso", "Z5": "critico"}
    zonas = RepositorioZonas(carpeta / "zonas.json")
    actuador = lambda zona, ident: zonas.buscar(zona).actuadores.buscar(lambda a: a.id == ident)
    assert actuador("Z2", "A3").encendido is True  # humo crítico: LEDs de evacuación encendidos
    assert actuador("Z5", "A6").encendido is True  # aire crítico: ventilador encendido
    assert [actuador(z, a).estado for z, a in (("Z1", "A2"), ("Z4", "A5"), ("Z5", "A7"))] == [
        "normal", "aviso", "critico",
    ]


def test_la_prediccion_del_deposito_funciona_al_entrar(carpeta):
    deposito = RepositorioLecturas(carpeta / "lecturas.json").de_sensor("S6")

    vaciado = predecir_vaciado(deposito)
    nivel = list(deposito)[-1].valor
    assert vaciado is not None and vaciado > FIN
    assert len(ultimo_tramo(deposito)) >= 40
    assert 20 < nivel < 50  # en aviso


def test_el_historial_de_alertas_sale_de_las_lecturas(carpeta):
    alertas = RepositorioAlertas(carpeta / "alertas.json").listar()

    assert any(a.tipo == "humo_gas" and a.nivel == "critico" for a in alertas)
    assert any(a.tipo == "nivel_deposito" and a.nivel == "aviso" for a in alertas)
    finales = [a for a in alertas if a.fecha_hora == FIN.isoformat(timespec="seconds")]
    assert {(a.zona, a.sensor, a.nivel) for a in finales} == {
        ("Z2", "S5", "critico"), ("Z2", "S6", "aviso"), ("Z3", "S7", "aviso"),
        ("Z4", "S8", "aviso"), ("Z5", "S14", "critico"),
    }


def test_con_la_misma_semilla_salen_los_mismos_datos(tmp_path):
    for nombre in ("a", "b"):
        (tmp_path / nombre).mkdir()
        datos_demo.crear_zonas(tmp_path / nombre / "zonas.json")
        datos_demo.crear_lecturas(tmp_path / nombre, fin=FIN)

    assert (tmp_path / "a" / "lecturas.json").read_text() == (tmp_path / "b" / "lecturas.json").read_text()


# ---------- al arrancar y desde la terminal ----------

def test_preparar_lecturas_solo_las_crea_si_faltan(tmp_path):
    datos_demo.crear_zonas(tmp_path / "zonas.json")

    assert datos_demo.preparar_lecturas(tmp_path) is True
    assert (tmp_path / "lecturas.json").exists() and (tmp_path / "alertas.json").exists()

    (tmp_path / "lecturas.json").write_text("[]", encoding="utf-8")
    assert datos_demo.preparar_lecturas(tmp_path) is False
    assert (tmp_path / "lecturas.json").read_text(encoding="utf-8") == "[]"


def test_desde_la_terminal_crea_todo(tmp_path, capsys):
    datos_demo.main(["--carpeta", str(tmp_path), "--dias", "1"])

    for nombre in ("usuarios.json", "zonas.json", "lecturas.json", "alertas.json"):
        assert (tmp_path / nombre).exists()
    assert "144 rondas" in capsys.readouterr().out


def test_los_datos_del_repositorio_son_los_de_demo():
    zonas = RepositorioZonas(RAIZ / "data" / "zonas.json").listar()
    usuarios = RepositorioJSON(RAIZ / "data" / "usuarios.json")

    assert [(z.id, z.responsable) for z in zonas] == [(d["id"], d["responsable"]) for d in datos_demo.ZONAS]
    for _, nombre_usuario, rol in datos_demo.USUARIOS:
        usuario = usuarios.buscar_por_usuario(nombre_usuario)
        assert usuario is not None and usuario.ROL == rol
        assert usuario.verificar_password("omero123")
