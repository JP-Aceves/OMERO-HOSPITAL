from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from controller.usuarios_controller import UsuariosController
from controller.zonas_controller import ZonasController
from model.lista_enlazada import ListaEnlazada
from model.usuario import Administrador, JefeSanidad, TecnicoLogistica, crear_usuario, hashear
from model.zona import Zona
from persistence.repositorio_json import RepositorioJSON
from persistence.repositorio_zonas import RepositorioZonas


CONTRASENA = "contraseña de prueba"


def _anadir_cuenta(repositorio, usuario, rol):
    sal, hash_contrasena = hashear(CONTRASENA)
    cuenta = crear_usuario({
        "nombre": usuario.capitalize(),
        "usuario": usuario,
        "rol": rol,
        "sal": sal,
        "hash": hash_contrasena,
    })
    repositorio.anadir(cuenta)
    return cuenta


@pytest.fixture
def usuarios(tmp_path):
    repositorio = RepositorioJSON(tmp_path / "usuarios.json")
    admin = _anadir_cuenta(repositorio, "admin", "administrador")
    tecnico = _anadir_cuenta(repositorio, "tecnico", "tecnico_logistica")
    return UsuariosController(repositorio), repositorio, admin, tecnico


def test_listar_devuelve_las_cuentas_en_una_lista_enlazada(usuarios):
    controlador, _, _, _ = usuarios

    cuentas = controlador.listar()

    assert isinstance(cuentas, ListaEnlazada)
    assert {cuenta.usuario for cuenta in cuentas} == {"admin", "tecnico"}


def test_cambiar_rol_persiste_la_subclase_sin_modificar_credenciales(usuarios):
    controlador, repositorio, _, tecnico = usuarios
    datos_originales = tecnico.to_dict()

    assert controlador.cambiar_rol("tecnico", "administrador") is None

    recargado = RepositorioJSON(repositorio.ruta).buscar_por_usuario("tecnico")
    assert isinstance(recargado, Administrador)
    assert recargado.to_dict() == {**datos_originales, "rol": "administrador"}
    assert recargado.verificar_password(CONTRASENA)


def test_cambiar_rol_permite_degradar_a_un_admin_si_queda_otro(usuarios):
    controlador, repositorio, _, _ = usuarios
    _anadir_cuenta(repositorio, "otro_admin", "administrador")

    assert controlador.cambiar_rol("admin", "tecnico_logistica") is None

    recargado = RepositorioJSON(repositorio.ruta)
    assert isinstance(recargado.buscar_por_usuario("admin"), TecnicoLogistica)
    assert isinstance(recargado.buscar_por_usuario("otro_admin"), Administrador)


def test_dos_cambios_simultaneos_conservan_un_administrador(usuarios):
    controlador, repositorio, _, _ = usuarios
    _anadir_cuenta(repositorio, "otro_admin", "administrador")
    inicio = Barrier(2, timeout=5)

    def degradar(nombre_usuario):
        inicio.wait()
        return controlador.cambiar_rol(nombre_usuario, "tecnico_logistica")

    with ThreadPoolExecutor(max_workers=2) as hilos:
        resultados = tuple(hilos.map(degradar, ("admin", "otro_admin")))

    assert resultados.count(None) == 1
    assert "Debe quedar al menos un administrador" in resultados
    recargado = RepositorioJSON(repositorio.ruta)
    assert sum(cuenta.ROL == Administrador.ROL for cuenta in recargado.cargar()) == 1


@pytest.mark.parametrize(
    ("usuario", "rol", "error"),
    [
        ("tecnico", "desconocido", "Selecciona un rol válido"),
        ("no_existe", "administrador", "El usuario no existe"),
        ("admin", "tecnico_logistica", "Debe quedar al menos un administrador"),
    ],
)
def test_cambiar_rol_rechaza_la_operacion_sin_modificar_json(usuarios, usuario, rol, error):
    controlador, repositorio, _, _ = usuarios
    contenido_original = repositorio.ruta.read_bytes()

    assert controlador.cambiar_rol(usuario, rol) == error
    assert repositorio.ruta.read_bytes() == contenido_original


@pytest.mark.parametrize("usuario", ["tecnico", "otro_admin"])
def test_eliminar_persiste_la_baja_si_queda_un_admin(usuarios, usuario):
    controlador, repositorio, admin, _ = usuarios
    if usuario == "otro_admin":
        _anadir_cuenta(repositorio, usuario, "administrador")

    assert controlador.eliminar(usuario, admin) is None

    recargado = RepositorioJSON(repositorio.ruta)
    assert recargado.buscar_por_usuario(usuario) is None
    assert isinstance(recargado.buscar_por_usuario("admin"), Administrador)


def test_eliminar_rechaza_borrarse_a_si_mismo_aunque_haya_otro_admin(usuarios):
    controlador, repositorio, admin, _ = usuarios
    _anadir_cuenta(repositorio, "otro_admin", "administrador")
    contenido_original = repositorio.ruta.read_bytes()

    assert controlador.eliminar("admin", admin) == "No puedes eliminar tu propia cuenta"
    assert repositorio.ruta.read_bytes() == contenido_original


def test_eliminar_rechaza_una_cuenta_inexistente(usuarios):
    controlador, repositorio, admin, _ = usuarios
    contenido_original = repositorio.ruta.read_bytes()

    assert controlador.eliminar("no_existe", admin) == "El usuario no existe"
    assert repositorio.ruta.read_bytes() == contenido_original


def test_eliminar_rechaza_a_un_usuario_sin_rol_de_administrador(usuarios):
    controlador, repositorio, _, tecnico = usuarios
    _anadir_cuenta(repositorio, "otra_cuenta", "responsable_carpa")
    contenido_original = repositorio.ruta.read_bytes()

    assert controlador.eliminar("otra_cuenta", tecnico) == "Solo un administrador puede eliminar usuarios"
    assert repositorio.ruta.read_bytes() == contenido_original


def test_eliminar_rechaza_a_un_admin_degradado_aunque_la_sesion_sea_anterior(usuarios):
    controlador, repositorio, admin, _ = usuarios
    _anadir_cuenta(repositorio, "otro_admin", "administrador")
    assert controlador.cambiar_rol("admin", "tecnico_logistica") is None
    contenido_original = repositorio.ruta.read_bytes()

    assert controlador.eliminar("tecnico", admin) == "Solo un administrador puede eliminar usuarios"
    assert repositorio.ruta.read_bytes() == contenido_original


@pytest.fixture
def zonas_asignadas(usuarios):
    controlador, repositorio, *_ = usuarios
    _anadir_cuenta(repositorio, "carpa", "responsable_carpa")
    zonas = RepositorioZonas(controlador.repo_zonas.ruta)
    zonas.anadir(Zona("Z1", "Enfermería", "carpa", "carpa"))
    zonas.anadir(Zona("Z2", "Generador", "zona_tecnica", "tecnico"))
    zonas.anadir(Zona("Z3", "Exterior", "exterior", "tecnico"))
    return ZonasController(zonas, repositorio)


@pytest.mark.parametrize("operacion", ["eliminar", "cambiar_rol"])
def test_baja_o_cambio_de_rol_libera_todas_sus_zonas(usuarios, zonas_asignadas, operacion):
    controlador, repositorio, admin, tecnico = usuarios
    assert {zona.id for zona in zonas_asignadas.listar(tecnico)} == {"Z2", "Z3"}

    if operacion == "eliminar":
        assert controlador.eliminar("tecnico", admin) is None
        assert repositorio.buscar_por_usuario("tecnico") is None
    else:
        assert controlador.cambiar_rol("tecnico", "responsable_carpa") is None
        assert repositorio.buscar_por_usuario("tecnico").ROL == "responsable_carpa"

    datos = RepositorioZonas(controlador.repo_zonas.ruta)
    assert {zona.id: zona.responsable for zona in datos.listar()} == {
        "Z1": "carpa", "Z2": None, "Z3": None,
    }
    assert list(zonas_asignadas.listar(tecnico)) == []
    jefe = JefeSanidad("Jefe", "jefe", "hash", "sal")
    assert {zona.id for zona in zonas_asignadas.listar(jefe)} == {"Z1", "Z2", "Z3"}


def test_mismo_rol_no_libera_zonas(usuarios, zonas_asignadas):
    controlador, _, _, tecnico = usuarios
    original = controlador.repo_zonas.ruta.read_bytes()

    assert controlador.cambiar_rol("tecnico", tecnico.ROL) is None
    assert controlador.repo_zonas.ruta.read_bytes() == original


@pytest.mark.parametrize("operacion", ["eliminar", "cambiar_rol"])
def test_fallo_al_guardar_cuenta_restaura_zonas(usuarios, zonas_asignadas, monkeypatch, operacion):
    controlador, repositorio, admin, _ = usuarios
    archivos = (repositorio.ruta, controlador.repo_zonas.ruta)
    originales = [ruta.read_bytes() for ruta in archivos]

    def fallo(_usuarios):
        raise OSError("Disco no disponible")

    monkeypatch.setattr(repositorio, "guardar", fallo)
    if operacion == "eliminar":
        assert controlador.eliminar("tecnico", admin) == "No se pudo eliminar el usuario"
    else:
        error = controlador.cambiar_rol("tecnico", "responsable_carpa")
        assert error == "No se pudo guardar el cambio de rol"

    assert [ruta.read_bytes() for ruta in archivos] == originales


def test_editar_dispositivo_con_una_vista_anterior_no_reasigna_zona(usuarios, zonas_asignadas):
    controlador, _, admin, _ = usuarios
    assert controlador.eliminar("tecnico", admin) is None

    assert zonas_asignadas.anadir_actuador("Z3", "LED", "led_evacuacion") is None
    zona = RepositorioZonas(controlador.repo_zonas.ruta).buscar("Z3")
    assert zona.responsable is None
    assert [actuador.nombre for actuador in zona.actuadores] == ["LED"]


def test_asignacion_y_cambio_de_rol_simultaneos_no_dejan_zona_incompatible(usuarios, zonas_asignadas):
    controlador, repositorio, _, _ = usuarios
    zonas = zonas_asignadas.repo_zonas
    zonas.anadir(Zona("Z4", "Almacén", "exterior"))
    inicio = Barrier(2, timeout=5)

    def asignar():
        inicio.wait()
        return zonas_asignadas.asignar_responsable("Z4", "tecnico")

    def cambiar():
        inicio.wait()
        otro_admin = UsuariosController(RepositorioJSON(repositorio.ruta))
        return otro_admin.cambiar_rol("tecnico", "responsable_carpa")

    with ThreadPoolExecutor(max_workers=2) as hilos:
        asignacion = hilos.submit(asignar)
        cambio = hilos.submit(cambiar)
        assert cambio.result() is None
        assert asignacion.result() in (None, "Un responsable de carpa solo puede tener carpas")

    assert RepositorioZonas(zonas.ruta).buscar("Z4").responsable is None


def test_cuentas_para_un_administrador_devuelve_las_cuentas_y_su_cuenta(usuarios):
    controlador, _, admin, _ = usuarios

    cuentas, administrador = controlador.cuentas_para(admin)

    assert {cuenta.usuario for cuenta in cuentas} == {"admin", "tecnico"}
    assert administrador.usuario == "admin"


def test_cuentas_para_otro_rol_no_devuelve_nada(usuarios):
    controlador, _, _, tecnico = usuarios

    assert controlador.cuentas_para(tecnico) == ((), None)
