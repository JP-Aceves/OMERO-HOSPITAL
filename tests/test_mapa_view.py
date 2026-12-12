"""Pantalla "Mapa del campamento". Responsable: JP (OME-82)."""
from pathlib import Path
from shutil import copyfile
from types import SimpleNamespace

import flet as ft
import flet.canvas as cv
import pytest

import main as aplicacion

from controller.actuadores_controller import ActuadoresController
from controller.dashboard_controller import DashboardController
from controller.mapa_controller import MapaController
from model.usuario import JefeSanidad, ResponsableCarpa, TecnicoLogistica
from model.usuario import hashear
from persistence.repositorio_json import RepositorioJSON
from persistence.repositorio_lecturas import RepositorioLecturas
from persistence.repositorio_zonas import RepositorioZonas
from service.simulador import Simulador
from view.mapa_isometrico import Poligono
from view.mapa_view import MapaView, numero, trazos

JEFE = JefeSanidad("Elena", "jefe", "", "")
CARPA = ResponsableCarpa("Marta", "carpa", "", "")
TECNICO = TecnicoLogistica("Luis", "logistica", "", "")


def _controles(control):
    yield control
    for hijo in getattr(control, "controls", None) or []:
        yield from _controles(hijo)
    contenido = getattr(control, "content", None)
    if isinstance(contenido, ft.Control):
        yield from _controles(contenido)


def _por_clave(control, clave):
    return next(elemento for elemento in _controles(control) if getattr(elemento, "key", None) == clave)


def _claves(control):
    return {elemento.key for elemento in _controles(control) if getattr(elemento, "key", None)}


def _textos(control):
    return [e.value for e in _controles(control) if isinstance(e, ft.Text)]


@pytest.fixture
def controlador(tmp_path, monkeypatch):
    """Z1 (carpa) en aviso, Z2 (zona técnica) crítica por humo y Z3 (exterior) normal."""
    ruta = tmp_path / "zonas.json"
    copyfile(Path(__file__).resolve().parent / "datos" / "zonas.json", ruta)
    zonas = RepositorioZonas(ruta)
    lecturas = RepositorioLecturas(tmp_path / "lecturas.json")
    simulador = Simulador(zonas, lecturas, semilla=7)
    valores = {"temperatura": 30, "humedad": 50, "calidad_aire": 10, "luz": 80,
               "humo_gas": 90, "nivel_deposito": 70, "viento": 10}
    monkeypatch.setattr(simulador, "_siguiente_valor", lambda sensor: valores[sensor.TIPO])
    mapa = MapaController(DashboardController(zonas, lecturas, simulador), ActuadoresController(zonas))
    mapa.valores = valores      # para que una prueba pueda cambiar las lecturas
    return mapa


def _en(vista, id_zona, altura=1.0):
    """Evento de ratón encima de esa zona."""
    zona = vista._zona(id_zona)
    x, y = vista.camara.proyectar(zona["x"], zona["y"], altura)
    return SimpleNamespace(local_x=x, local_y=y)


def test_el_jefe_ve_el_campamento_entero_dibujado(controlador):
    vista = MapaView(JEFE, controlador)
    contenido = vista.construir()

    assert "Mapa del campamento" in _textos(contenido)
    assert len(vista.lienzo.shapes) > 150 and all(isinstance(t, cv.Path) for t in vista.lienzo.shapes)
    assert {"mapa_etiqueta_Z1", "mapa_etiqueta_Z2", "mapa_etiqueta_Z3"} <= _claves(contenido)
    assert _por_clave(contenido, "mapa_detalle_titulo").value == "Elige una zona"
    assert _por_clave(contenido, "mapa_editar").visible is True
    for texto in ("1 normal", "1 aviso", "1 crítico"):
        assert texto in _textos(contenido)


def test_al_pulsar_una_zona_sale_su_informacion(controlador):
    vista = MapaView(JEFE, controlador)
    contenido = vista.construir()

    vista._al_pulsar(_en(vista, "Z1"))

    assert vista.seleccion == "Z1"
    assert _por_clave(contenido, "mapa_detalle_titulo").value == "Carpa de hospitalización"
    assert _por_clave(contenido, "mapa_detalle_responsable").value == "Responsable: carpa"
    assert _por_clave(contenido, "mapa_detalle_alertas").value == "1 sensor fuera de rango"
    textos = _textos(contenido)
    for texto in ("DHT22 temperatura", "30 °C", "Aviso", "Ventilador", "Apagado"):
        assert texto in textos
    assert "mapa_actuador_A1" in _claves(contenido)


def test_pulsar_fuera_de_las_zonas_cierra_el_detalle(controlador):
    vista = MapaView(JEFE, controlador)
    contenido = vista.construir()
    vista._al_pulsar(_en(vista, "Z1"))

    vista._al_pulsar(SimpleNamespace(local_x=3, local_y=3))

    assert vista.seleccion is None
    assert _por_clave(contenido, "mapa_detalle_titulo").value == "Elige una zona"


def test_el_responsable_de_carpa_entra_con_su_carpa_abierta_y_no_puede_editar(controlador):
    vista = MapaView(CARPA, controlador)
    contenido = vista.construir()

    assert vista.seleccion == "Z1"
    assert _por_clave(contenido, "mapa_detalle_titulo").value == "Carpa de hospitalización"
    assert _por_clave(contenido, "mapa_editar").visible is False
    assert "1 aviso" in _textos(contenido) and "1 crítico" not in _textos(contenido)


def test_una_zona_ajena_se_ve_en_el_plano_pero_no_ensena_sus_datos(controlador):
    vista = MapaView(CARPA, controlador)
    contenido = vista.construir()

    vista._al_pulsar(_en(vista, "Z2"))

    assert _por_clave(contenido, "mapa_detalle_titulo").value == "Zona técnica"
    assert _por_clave(contenido, "mapa_detalle_error").value == "No tienes acceso a esa zona"
    assert "MQ-2 humo y gas" not in _textos(contenido)
    assert not any(clave.startswith("mapa_actuador_") for clave in _claves(contenido))


def test_el_tecnico_ve_la_evacuacion_y_apaga_el_led_desde_el_mapa(controlador):
    vista = MapaView(TECNICO, controlador)
    contenido = vista.construir()
    controlador.dashboard.actualizar()      # el humo crítico enciende el LED de evacuación
    vista.refrescar()

    vista._al_pulsar(_en(vista, "Z2"))
    assert "Encendido" in _textos(contenido)
    _por_clave(contenido, "mapa_actuador_A3").on_click(None)

    assert controlador.detalle(TECNICO, "Z2")["actuadores"][0]["encendido"] is False
    assert "Apagado" in _textos(contenido)


def test_el_mapa_se_refresca_con_las_lecturas_nuevas(controlador):
    vista = MapaView(JEFE, controlador)
    contenido = vista.construir()
    vista._al_pulsar(_en(vista, "Z1"))
    dibujo = vista.lienzo.shapes

    controlador.valores["temperatura"] = 35
    controlador.dashboard.actualizar()
    vista.refrescar()

    assert "35 °C" in _textos(contenido) and "Crítico" in _textos(contenido)
    assert vista._zona("Z1")["estado"] == "critico"
    assert vista.lienzo.shapes is not dibujo

    dibujo = vista.lienzo.shapes
    vista.refrescar()                       # sin cambios no se repinta el dibujo
    assert vista.lienzo.shapes is dibujo


def test_girar_el_mapa_cambia_el_dibujo_y_las_zonas_siguen_pulsandose(controlador):
    vista = MapaView(JEFE, controlador)
    contenido = vista.construir()
    antes = vista.etiquetas["Z1"].left

    control = _por_clave(contenido, "mapa_giro")
    control.value = 120
    control.on_change(SimpleNamespace(control=control))

    assert vista.giro == 120 and vista.camara.giro == 120
    assert vista.etiquetas["Z1"].left != antes
    vista._al_pulsar(_en(vista, "Z3"))
    assert vista.seleccion == "Z3"


def test_el_dibujo_se_adapta_al_tamano_de_la_ventana(controlador):
    vista = MapaView(JEFE, controlador)
    vista.construir()

    vista._al_cambiar_tamano(SimpleNamespace(width=520.0, height=580.0))

    assert vista.camara.ancho == 520
    for etiqueta in vista.etiquetas.values():
        assert -40 <= etiqueta.left <= 520


def test_el_jefe_arrastra_una_zona_y_queda_guardada(controlador):
    vista = MapaView(JEFE, controlador)
    contenido = vista.construir()
    vista._cambiar_edicion()
    assert vista.edicion and vista.visor.pan_enabled is False
    assert _por_clave(contenido, "mapa_editar").text == "Terminar edición"

    inicio = _en(vista, "Z1", altura=0.0)
    destino_x, destino_y = vista.camara.proyectar(50, 60)
    vista._al_empezar_arrastre(inicio)
    assert vista.lienzo_arrastre.shapes         # la zona pasa a su propia capa
    vista._al_arrastrar(SimpleNamespace(local_x=destino_x, local_y=destino_y))
    vista.refrescar()                           # una ronda de lecturas en mitad del arrastre no molesta
    vista._al_soltar()

    guardada = RepositorioZonas(controlador.dashboard.repo_zonas.ruta).buscar("Z1")
    assert (guardada.x, guardada.y) == pytest.approx((50, 60), abs=0.1)
    assert vista.lienzo_arrastre.shapes == []
    assert _por_clave(contenido, "mapa_detalle_posicion").value == "Posición en el plano: 50 · 60"

    vista._cambiar_edicion()
    assert not vista.edicion and vista.visor.pan_enabled is True


def test_una_zona_no_se_puede_arrastrar_fuera_del_campamento(controlador):
    vista = MapaView(JEFE, controlador)
    vista.construir()
    vista._cambiar_edicion()

    vista._al_empezar_arrastre(_en(vista, "Z3", altura=0.0))
    vista._al_arrastrar(SimpleNamespace(local_x=5000.0, local_y=5000.0))
    vista._al_soltar()

    zona = vista._zona("Z3")
    assert 13 <= zona["x"] <= 87 and 13 <= zona["y"] <= 87
    assert vista.aviso.visible is False


def test_sin_modo_edicion_no_se_arrastra_nada(controlador):
    vista = MapaView(CARPA, controlador)
    vista.construir()

    vista._cambiar_edicion()        # el botón está oculto, pero por si acaso
    assert vista.edicion is False
    vista._al_empezar_arrastre(_en(vista, "Z1"))
    vista._al_soltar()

    assert RepositorioZonas(controlador.dashboard.repo_zonas.ruta).buscar("Z1").x is None


def test_al_pasar_el_raton_la_etiqueta_de_la_zona_crece(controlador):
    vista = MapaView(JEFE, controlador)
    vista.construir()

    vista._al_pasar(_en(vista, "Z2"))
    assert vista.etiquetas["Z2"].scale > 1 and vista.gestos.mouse_cursor == ft.MouseCursor.CLICK

    vista._al_pasar(SimpleNamespace(local_x=3, local_y=3))
    assert vista.etiquetas["Z2"].scale == 1 and vista.gestos.mouse_cursor == ft.MouseCursor.BASIC


def test_un_poligono_se_convierte_en_relleno_y_borde():
    relleno, borde = trazos(Poligono([(0, 0), (10, 0), (10, 10)], relleno="#112233", opacidad=0.5,
                                     borde="#445566", grosor=2, guiones=True))

    assert relleno.paint.style == ft.PaintingStyle.FILL and relleno.paint.color == "#112233,0.5"
    assert borde.paint.style == ft.PaintingStyle.STROKE and borde.paint.stroke_dash_pattern == [7, 5]
    assert len(relleno.elements) == 4       # tres puntos y el cierre
    linea, = trazos(Poligono([(0, 0), (10, 0)], borde="#445566", grosor=1, cerrado=False))
    assert len(linea.elements) == 2


def test_los_numeros_llevan_coma_decimal():
    assert numero(31.4) == "31,4" and numero(30.0) == "30"


# ---------- dentro de la app (main.py) ----------

class _Pagina:
    """Página falsa, como la de las pruebas de OME-71."""

    def __init__(self):
        self.window = SimpleNamespace()
        self.fonts = {}
        self.views = []
        self.tarea = None

    def go(self, ruta):
        self.route = ruta
        self.on_route_change()

    def update(self):
        pass

    def run_task(self, funcion):
        self.tarea = funcion


def _entrar(nombre):
    pagina = _Pagina()
    aplicacion.main(pagina)
    campos = {c.key: c for c in _controles(pagina.views[0]) if getattr(c, "key", None)}
    campos["test:login_usuario"].value = nombre
    campos["test:login_contrasena"].value = "prueba-ome-82"
    campos["test:login_enviar"].on_click(None)
    return pagina


@pytest.fixture
def campamento(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data").mkdir()
    copyfile(Path(__file__).resolve().parent / "datos" / "zonas.json", tmp_path / "data" / "zonas.json")
    cuentas = RepositorioJSON()
    for rol, nombre in ((JefeSanidad, "jefe"), (ResponsableCarpa, "carpa")):
        sal, codigo = hashear("prueba-ome-82")
        cuentas.anadir(rol(nombre, nombre, codigo, sal))


@pytest.mark.parametrize("nombre", ["jefe", "carpa"])
def test_el_mapa_esta_en_el_menu_y_se_abre(campamento, nombre):
    pagina = _entrar(nombre)
    assert "Mapa" in _textos(pagina.views[0])

    pagina.go("/mapa")

    assert pagina.route == "/mapa"
    assert "Mapa del campamento" in _textos(pagina.views[0])
    assert aplicacion.MENSAJE_ERROR_PANTALLA not in _textos(pagina.views[0])
    assert {"mapa_etiqueta_Z1", "mapa_etiqueta_Z2", "mapa_etiqueta_Z3"} <= _claves(pagina.views[0])


def test_el_mapa_abierto_se_refresca_con_cada_ronda_de_lecturas(campamento, monkeypatch):
    import asyncio

    pagina = _entrar("jefe")
    pagina.go("/mapa")
    rondas = {"n": 0}

    class _Para(Exception):
        pass

    async def sin_esperar(_segundos):
        rondas["n"] += 1
        if rondas["n"] > 2:
            raise _Para

    refrescos = []
    vista_real = MapaView.refrescar
    monkeypatch.setattr(MapaView, "refrescar", lambda vista: (refrescos.append(1), vista_real(vista)))
    monkeypatch.setattr(aplicacion.asyncio, "sleep", sin_esperar)
    with pytest.raises(_Para):
        asyncio.run(pagina.tarea())

    assert len(refrescos) == 2


def test_si_una_pantalla_falla_se_avisa_y_el_menu_sigue_funcionando(campamento, monkeypatch):
    """OME-85: un error al construir una pantalla no rompe la aplicación."""
    def falla(_vista):
        raise RuntimeError("fallo de prueba")

    pagina = _entrar("jefe")
    monkeypatch.setattr(MapaView, "construir", falla)

    pagina.go("/mapa")

    assert aplicacion.MENSAJE_ERROR_PANTALLA in _textos(pagina.views[0])
    assert "Mapa" in _textos(pagina.views[0])  # el panel lateral sigue ahí

    pagina.go("/historico")

    assert aplicacion.MENSAJE_ERROR_PANTALLA not in _textos(pagina.views[0])
