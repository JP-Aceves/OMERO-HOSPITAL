"""Pantalla "Mapa del campamento" (OME-82). Responsable: JP.

    ┌ Mapa del campamento ───────────── [contadores] [Editar distribución] ┐
    │ mapa en 3D (girar, zoom, arrastrar)        │ detalle de la zona      │
    │   leyenda · herramientas · giro            │   sensores y actuadores │
    └────────────────────────────────────────────┴─────────────────────────┘

El dibujo lo calcula view/mapa_isometrico.py (geometría, sin Flet) y aquí solo
se pinta en un Canvas. MVC: los datos y los permisos los decide MapaController;
la vista no lee JSON ni comprueba roles, solo enseña lo que el controlador devuelve.
"""
import flet as ft
import flet.canvas as cv

from controller.mapa_controller import MapaController
from model.usuario import Usuario
from service.estado import AVISO, CRITICO, NORMAL
from view import tema
from view.mapa_isometrico import Camara, Poligono, construir_escena, construir_zona, limitar

ALTO_MAPA = 580
ANCHO_INICIAL = 820     # hasta que el Canvas dice cuánto mide de verdad
PASO_GIRO = 15          # grados que gira el mapa con cada paso del control

NOMBRE_TIPO = {"carpa": "Carpa", "zona_tecnica": "Zona técnica", "exterior": "Exterior"}
NOMBRE_ESTADO = {NORMAL: "Normal", AVISO: "Aviso", CRITICO: "Crítico"}
ICONO_ACTUADOR = {"ventilador": ft.Icons.AIR, "led_evacuacion": ft.Icons.CAMPAIGN_OUTLINED}
ERROR_DATOS = "No se pudieron cargar los datos del mapa. Vuelve a intentarlo."


def numero(valor: float) -> str:
    """31.4 -> "31,4" (coma decimal, sin ceros de sobra)."""
    return f"{valor:g}".replace(".", ",")


def color_estado(estado: str | None) -> str:
    return {NORMAL: tema.NORMAL, AVISO: tema.AVISO, CRITICO: tema.CRITICO}.get(estado, tema.TEXTO_SUAVE)


def trazos(poligono: Poligono) -> list:
    """Convierte un polígono del motor en los trazos del Canvas (relleno y borde)."""
    puntos = poligono.puntos
    camino = [cv.Path.MoveTo(round(puntos[0][0], 1), round(puntos[0][1], 1))]
    camino += [cv.Path.LineTo(round(x, 1), round(y, 1)) for x, y in puntos[1:]]
    if poligono.cerrado:
        camino.append(cv.Path.Close())
    formas = []
    if poligono.relleno is not None and poligono.cerrado:
        color = poligono.relleno
        if poligono.opacidad < 1:
            color = ft.Colors.with_opacity(poligono.opacidad, color)
        formas.append(cv.Path(camino, paint=ft.Paint(color=color, style=ft.PaintingStyle.FILL)))
    if poligono.borde is not None and poligono.grosor > 0:
        color = poligono.borde
        if poligono.opacidad_borde < 1:
            color = ft.Colors.with_opacity(poligono.opacidad_borde, color)
        formas.append(cv.Path(camino, paint=ft.Paint(
            color=color, style=ft.PaintingStyle.STROKE, stroke_width=poligono.grosor,
            stroke_join=ft.StrokeJoin.ROUND,
            stroke_dash_pattern=[7, 5] if poligono.guiones else None,
        )))
    return formas


class MapaView:

    def __init__(self, usuario: Usuario, controlador: MapaController) -> None:
        self.usuario = usuario
        self.controlador = controlador
        self.zonas: list[dict] = []
        self.seleccion: str | None = None
        self.edicion = False
        self.giro = 0.0
        self.ancho = ANCHO_INICIAL
        self.alto = ALTO_MAPA
        self.camara = Camara(self.ancho, self.alto, self.giro)
        self.escena = None
        self.etiquetas: dict[str, ft.Container] = {}
        self._arrastre: dict | None = None
        self._resaltada: str | None = None

    # ---------- montaje ----------

    def construir(self) -> ft.Control:
        """Devuelve el contenido; main.py lo mete dentro de ShellView."""
        self.puede_editar = False
        self.aviso = ft.Text(color=tema.CRITICO, visible=False, key="mapa_aviso")
        self.lienzo = cv.Canvas([], on_resize=self._al_cambiar_tamano, resize_interval=60,
                                left=0, top=0, right=0, bottom=0)
        self.lienzo_arrastre = cv.Canvas([], left=0, top=0, right=0, bottom=0)
        self.capa = ft.Stack([self.lienzo, self.lienzo_arrastre])
        self.gestos = ft.GestureDetector(
            content=self.capa, on_tap_up=self._al_pulsar, on_hover=self._al_pasar,
            hover_interval=70, drag_interval=40, mouse_cursor=ft.MouseCursor.BASIC,
        )
        self.visor = ft.InteractiveViewer(
            content=self.gestos, min_scale=0.8, max_scale=3.0, boundary_margin=ft.margin.all(120),
            left=0, top=0, right=0, bottom=0,
        )
        self.control_giro = ft.Slider(
            min=0, max=360, divisions=360 // PASO_GIRO, value=0, width=170, label="{value}°",
            active_color=tema.PRIMARIO, on_change=self._al_girar, key="mapa_giro",
        )
        self.pista_edicion = ft.Container(
            visible=False, right=14, bottom=14, bgcolor=tema.PRIMARIO, border_radius=20,
            padding=ft.padding.symmetric(horizontal=14, vertical=8),
            content=ft.Row([
                ft.Icon(ft.Icons.OPEN_WITH, color=tema.TARJETA, size=16),
                ft.Text("Arrastra una zona para colocarla. Se guarda al soltar.", color=tema.TARJETA, size=13),
            ], spacing=8, tight=True),
        )
        marco = ft.Container(
            height=ALTO_MAPA, border_radius=16, clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            border=ft.border.all(1, tema.BORDE),
            gradient=ft.LinearGradient(begin=ft.alignment.top_center, end=ft.alignment.bottom_center,
                                       colors=["#EAF2FB", tema.FONDO]),
            content=ft.Stack([self.visor, self._leyenda(), self._herramientas(), self._giro(), self.pista_edicion]),
            col={"xs": 12, "lg": 8},
        )
        self.panel = ft.Column(spacing=14, scroll=ft.ScrollMode.AUTO,
                               horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        tarjeta_panel = ft.Container(
            content=self.panel, height=ALTO_MAPA, bgcolor=tema.TARJETA, border_radius=16, padding=20,
            border=ft.border.all(1, tema.BORDE), col={"xs": 12, "lg": 4},
        )
        self.contadores = ft.Row(spacing=8, tight=True)
        self.boton_edicion = tema.boton_secundario(
            "Editar distribución", self._cambiar_edicion, icono=ft.Icons.EDIT_LOCATION_ALT_OUTLINED,
            visible=False, key="mapa_editar",
        )
        cabecera = ft.Row(
            [
                ft.Column([
                    ft.Text("Mapa del campamento", size=30, color=tema.TEXTO, font_family=tema.FUENTE_TITULOS),
                    ft.Text("Pulsa una zona para ver sus sensores. Gira el mapa o acércalo con la rueda.",
                            color=tema.TEXTO_SUAVE, size=14),
                ], spacing=2),
                ft.Row([self.contadores, self.boton_edicion], spacing=14, wrap=True,
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ],
            wrap=True, alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        self.raiz = ft.Column(
            [cabecera, self.aviso, ft.ResponsiveRow([marco, tarjeta_panel], spacing=16, run_spacing=16)],
            spacing=16, horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        try:
            self.controlador.inicializar()
            self._cargar()
        except (OSError, ValueError):
            self._error(ERROR_DATOS)
        # Quien solo tiene una zona la ve abierta nada más entrar
        propias = [zona for zona in self.zonas if zona["es_suya"]]
        if len(propias) == 1:
            self.seleccion = propias[0]["id"]
        self._dibujar()
        self._mostrar_panel()
        return self.raiz

    def _leyenda(self) -> ft.Control:
        def punto(color: str, texto: str) -> ft.Control:
            return ft.Row([
                ft.Container(width=10, height=10, border_radius=5, bgcolor=color),
                ft.Text(texto, size=12, color=tema.TEXTO),
            ], spacing=6, tight=True)

        return ft.Container(
            left=14, top=14, bgcolor=ft.Colors.with_opacity(0.92, tema.TARJETA), border_radius=20,
            border=ft.border.all(1, tema.BORDE), padding=ft.padding.symmetric(horizontal=14, vertical=8),
            content=ft.Row([
                punto(tema.NORMAL, "Normal"), punto(tema.AVISO, "Aviso"), punto(tema.CRITICO, "Crítico"),
                punto(tema.BORDE, "Sin acceso"),
            ], spacing=14, tight=True),
        )

    def _herramientas(self) -> ft.Control:
        def boton(icono: str, ayuda: str, accion) -> ft.Control:
            return ft.IconButton(icon=icono, icon_color=tema.TEXTO, icon_size=20, tooltip=ayuda, on_click=accion)

        return ft.Container(
            right=14, top=14, bgcolor=ft.Colors.with_opacity(0.92, tema.TARJETA), border_radius=14,
            border=ft.border.all(1, tema.BORDE), padding=4,
            content=ft.Column([
                boton(ft.Icons.ADD, "Acercar", lambda _evento: self.visor.zoom(1.25)),
                boton(ft.Icons.REMOVE, "Alejar", lambda _evento: self.visor.zoom(0.8)),
                boton(ft.Icons.CENTER_FOCUS_STRONG_OUTLINED, "Volver a la vista inicial", self._centrar),
            ], spacing=0, tight=True),
        )

    def _giro(self) -> ft.Control:
        def boton(icono: str, ayuda: str, grados: int) -> ft.Control:
            return ft.IconButton(icon=icono, icon_color=tema.TEXTO, icon_size=20, tooltip=ayuda,
                                 on_click=lambda _evento: self._girar_a(self.giro + grados))

        return ft.Container(
            left=14, bottom=14, bgcolor=ft.Colors.with_opacity(0.92, tema.TARJETA), border_radius=24,
            border=ft.border.all(1, tema.BORDE), padding=ft.padding.symmetric(horizontal=6, vertical=0),
            content=ft.Row([
                boton(ft.Icons.ROTATE_LEFT, "Girar a la izquierda", -PASO_GIRO * 3),
                self.control_giro,
                boton(ft.Icons.ROTATE_RIGHT, "Girar a la derecha", PASO_GIRO * 3),
            ], spacing=0, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        )

    # ---------- datos ----------

    def _cargar(self) -> None:
        self.zonas = self.controlador.zonas_del_mapa(self.usuario)
        self.puede_editar = self.controlador.puede_recolocar(self.usuario) and bool(self.zonas)
        if self.seleccion is not None and self._zona(self.seleccion) is None:
            self.seleccion = None
        self.boton_edicion.visible = self.puede_editar
        self._mostrar_contadores()

    def _zona(self, id_zona: str | None) -> dict | None:
        return next((zona for zona in self.zonas if zona["id"] == id_zona), None)

    def _error(self, mensaje: str | None) -> None:
        self.aviso.value = mensaje or ""
        self.aviso.visible = bool(mensaje)

    def _actualizar(self) -> None:
        if self.raiz.page is not None:
            self.raiz.update()

    def refrescar(self) -> None:
        """OME-71: main.py la llama tras cada ronda de lecturas automática."""
        if self._arrastre is not None:
            return      # no se repinta debajo de una zona que se está moviendo
        anteriores = self.zonas
        try:
            self._cargar()
        except (OSError, ValueError):
            self._error(ERROR_DATOS)
        else:
            self._error(None)
        if self.zonas != anteriores:    # si nada ha cambiado, el dibujo vale tal cual
            self._dibujar()
        self._mostrar_panel()
        self._actualizar()

    # ---------- dibujo ----------

    def _colores(self) -> dict:
        return {NORMAL: tema.NORMAL, AVISO: tema.AVISO, CRITICO: tema.CRITICO,
                "primario": tema.PRIMARIO, "sin_acceso": tema.TEXTO_SUAVE}

    def _dibujar(self, sin: str | None = None) -> None:
        self.camara = Camara(self.ancho, self.alto, self.giro)
        self.escena = construir_escena(self.zonas, self.camara, self._colores(), self.seleccion,
                                       self.edicion, sin)
        self.lienzo.shapes = [trazo for poligono in self.escena.poligonos for trazo in trazos(poligono)]
        self._colocar_etiquetas()

    def _dibujar_arrastre(self) -> None:
        zona = self._zona(self._arrastre["id"])
        escena = construir_zona(zona, self.camara, self._colores())
        self.lienzo_arrastre.shapes = [trazo for poligono in escena.poligonos for trazo in trazos(poligono)]
        self._situar(self.etiquetas[zona["id"]], escena.anclas[zona["id"]])

    def _colocar_etiquetas(self) -> None:
        self.etiquetas = {zona["id"]: self._etiqueta(zona) for zona in self.zonas}
        # Las de más cerca, encima
        orden = sorted(self.zonas, key=lambda zona: self.camara.profundidad(zona["x"], zona["y"]))
        self.capa.controls = [self.lienzo, self.lienzo_arrastre] + [self.etiquetas[zona["id"]] for zona in orden]

    def _etiqueta(self, zona: dict) -> ft.Container:
        """El cartel que flota encima de cada zona: estado, nombre y avisos."""
        nombre = zona["nombre"] if len(zona["nombre"]) <= 26 else zona["nombre"][:25] + "…"
        ancho = 34 + 7.4 * len(nombre)
        if not zona["es_suya"]:
            piezas = [ft.Icon(ft.Icons.LOCK_OUTLINE, size=13, color=tema.TEXTO_SUAVE),
                      ft.Text(nombre, size=12, color=tema.TEXTO_SUAVE, no_wrap=True)]
            borde = tema.BORDE
        else:
            color = color_estado(zona["estado"])
            piezas = [ft.Container(width=10, height=10, border_radius=5, bgcolor=color),
                      ft.Text(nombre, size=12, color=tema.TEXTO, weight=ft.FontWeight.W_600, no_wrap=True)]
            if zona["alertas"]:
                ancho += 24
                piezas.append(ft.Container(
                    width=18, height=18, border_radius=9, bgcolor=color, alignment=ft.alignment.center,
                    content=ft.Text(str(zona["alertas"]), size=11, color=tema.TARJETA, weight=ft.FontWeight.BOLD),
                ))
            if zona["evacuacion"]:
                ancho += 22
                piezas.append(ft.Icon(ft.Icons.CAMPAIGN, size=16, color=tema.CRITICO))
            borde = tema.PRIMARIO if zona["id"] == self.seleccion else color
        etiqueta = ft.Container(
            content=ft.Row(piezas, spacing=6, tight=True, alignment=ft.MainAxisAlignment.CENTER),
            width=ancho, height=28, bgcolor=tema.TARJETA, border_radius=14,
            border=ft.border.all(2 if zona["id"] == self.seleccion else 1, borde),
            shadow=ft.BoxShadow(blur_radius=10, color=ft.Colors.with_opacity(0.18, tema.TEXTO),
                                offset=ft.Offset(0, 3)),
            opacity=1.0 if zona["es_suya"] else 0.85,
            scale=1.0, animate_scale=ft.Animation(140, ft.AnimationCurve.EASE_OUT),
            key=f"mapa_etiqueta_{zona['id']}",
        )
        self._situar(etiqueta, self.escena.anclas[zona["id"]])
        return etiqueta

    @staticmethod
    def _situar(etiqueta: ft.Container, ancla: tuple[float, float]) -> None:
        etiqueta.left = round(ancla[0] - etiqueta.width / 2, 1)
        etiqueta.top = round(ancla[1] - etiqueta.height, 1)

    def _mostrar_contadores(self) -> None:
        try:
            contadores = self.controlador.contadores(self.usuario)
        except (OSError, ValueError):
            contadores = {}
        self.contadores.controls = [
            tema.etiqueta_estado(estado, f"{contadores[estado]} {NOMBRE_ESTADO[estado].lower()}")
            for estado in (NORMAL, AVISO, CRITICO) if estado in contadores
        ]

    # ---------- panel de detalle ----------

    def _mostrar_panel(self) -> None:
        if self.seleccion is None:
            self.panel.controls = self._panel_vacio()
            return
        try:
            detalle = self.controlador.detalle(self.usuario, self.seleccion)
        except (OSError, ValueError):
            detalle = ERROR_DATOS
        if isinstance(detalle, str):
            zona = self._zona(self.seleccion)
            self.panel.controls = [
                ft.Icon(ft.Icons.LOCK_OUTLINE, color=tema.TEXTO_SUAVE, size=36),
                ft.Text(zona["nombre"] if zona else "", size=20, color=tema.TEXTO,
                        font_family=tema.FUENTE_TITULOS, key="mapa_detalle_titulo"),
                ft.Text(detalle, color=tema.TEXTO_SUAVE, key="mapa_detalle_error"),
            ]
            return
        self.panel.controls = self._panel_zona(detalle)

    def _panel_vacio(self) -> list:
        propias = sum(1 for zona in self.zonas if zona["es_suya"])
        if not self.zonas:
            texto = "Todavía no hay zonas en el campamento."
        elif propias == 0:
            texto = "No tienes ninguna zona asignada. Puedes ver el plano del campamento."
        else:
            texto = "Pulsa una zona del mapa para ver sus sensores y actuadores."
        return [
            ft.Icon(ft.Icons.TOUCH_APP_OUTLINED, color=tema.PRIMARIO, size=36),
            ft.Text("Elige una zona", size=20, color=tema.TEXTO, font_family=tema.FUENTE_TITULOS,
                    key="mapa_detalle_titulo"),
            ft.Text(texto, color=tema.TEXTO_SUAVE, key="mapa_detalle_ayuda"),
        ]

    def _panel_zona(self, detalle: dict) -> list:
        estado = detalle["estado"]
        controles = [
            ft.Text(detalle["nombre"], size=22, color=tema.TEXTO, font_family=tema.FUENTE_TITULOS,
                    key="mapa_detalle_titulo"),
            ft.Row([
                tema.etiqueta_estado(estado, NOMBRE_ESTADO[estado]),
                ft.Text(NOMBRE_TIPO.get(detalle["tipo"], detalle["tipo"]), color=tema.TEXTO_SUAVE, size=13),
            ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Text(f"Responsable: {detalle['responsable'] or 'sin asignar'}", color=tema.TEXTO_SUAVE, size=13,
                    key="mapa_detalle_responsable"),
        ]
        if detalle["alertas"]:
            color = color_estado(estado)
            plural = "sensor fuera" if detalle["alertas"] == 1 else "sensores fuera"
            controles.append(ft.Container(
                bgcolor=ft.Colors.with_opacity(0.08, color), border_radius=10, padding=10,
                content=ft.Row([
                    ft.Icon(ft.Icons.WARNING_AMBER_ROUNDED, color=color, size=18),
                    ft.Text(f"{detalle['alertas']} {plural} de rango", color=color, size=13,
                            weight=ft.FontWeight.W_600, key="mapa_detalle_alertas"),
                ], spacing=8),
            ))
        if self.edicion:
            controles.append(ft.Text(
                f"Posición en el plano: {numero(detalle['x'])} · {numero(detalle['y'])}",
                color=tema.TEXTO_SUAVE, size=13, key="mapa_detalle_posicion",
            ))

        controles.append(ft.Text("Sensores", size=15, color=tema.TEXTO, weight=ft.FontWeight.W_600))
        if detalle["sensores"]:
            controles += [self._sensor(sensor) for sensor in detalle["sensores"]]
        else:
            controles.append(ft.Text("Sin sensores configurados.", color=tema.TEXTO_SUAVE, size=13))

        if detalle["actuadores"]:
            controles.append(ft.Text("Actuadores", size=15, color=tema.TEXTO, weight=ft.FontWeight.W_600))
            controles += [self._actuador(detalle["id"], actuador) for actuador in detalle["actuadores"]]
        return controles

    @staticmethod
    def _sensor(sensor: dict) -> ft.Control:
        valor = sensor["valor"]
        texto = "Sin lectura" if valor is None else f"{numero(valor)} {sensor['unidad']}"
        fila = [ft.Column([
            ft.Text(sensor["nombre"], size=13, color=tema.TEXTO_SUAVE),
            ft.Text(texto, size=20, weight=ft.FontWeight.BOLD, color=tema.TEXTO),
        ], spacing=2, expand=True)]
        if valor is not None:
            fila.append(tema.etiqueta_estado(sensor["estado"], NOMBRE_ESTADO[sensor["estado"]]))
        return ft.Container(
            border=ft.border.all(1, tema.BORDE), border_radius=12, padding=12,
            content=ft.Row(fila, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        )

    def _actuador(self, id_zona: str, actuador: dict) -> ft.Control:
        encendido = actuador["encendido"]
        fila = [
            ft.Icon(ICONO_ACTUADOR.get(actuador["tipo"], ft.Icons.POWER_SETTINGS_NEW),
                    color=tema.PRIMARIO if encendido else tema.TEXTO_SUAVE, size=22),
            ft.Column([
                ft.Text(actuador["nombre"], size=14, color=tema.TEXTO),
                ft.Text("Encendido" if encendido else "Apagado", size=12,
                        color=tema.PRIMARIO if encendido else tema.TEXTO_SUAVE),
            ], spacing=0, expand=True),
        ]
        if actuador["puede_controlar"]:
            fila.append(tema.boton_secundario(
                "Apagar" if encendido else "Encender",
                lambda _evento: self._cambiar_actuador(id_zona, actuador["id"], not encendido),
                key=f"mapa_actuador_{actuador['id']}",
            ))
        return ft.Container(
            border=ft.border.all(1, tema.BORDE), border_radius=12, padding=12,
            content=ft.Row(fila, spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        )

    # ---------- lo que hace el usuario ----------

    def _elegir(self, id_zona: str | None) -> None:
        self.seleccion = id_zona
        self._dibujar()
        self._mostrar_panel()
        self._actualizar()

    def _al_pulsar(self, evento) -> None:
        self._elegir(self.escena.zona_en(evento.local_x, evento.local_y))

    def _al_pasar(self, evento) -> None:
        """Al pasar el ratón por una zona, su cartel crece y el cursor avisa de que se puede pulsar."""
        if self._arrastre is not None or self.escena is None:
            return
        id_zona = self.escena.zona_en(evento.local_x, evento.local_y)
        if id_zona == self._resaltada:
            return
        for id_etiqueta, escala in ((self._resaltada, 1.0), (id_zona, 1.12)):
            etiqueta = self.etiquetas.get(id_etiqueta)
            if etiqueta is not None:
                etiqueta.scale = escala
                if etiqueta.page is not None:
                    etiqueta.update()
        self._resaltada = id_zona
        if id_zona is None:
            cursor = ft.MouseCursor.BASIC
        else:
            cursor = ft.MouseCursor.MOVE if self.edicion else ft.MouseCursor.CLICK
        self.gestos.mouse_cursor = cursor
        if self.gestos.page is not None:
            self.gestos.update()

    def _al_cambiar_tamano(self, evento) -> None:
        if abs(evento.width - self.ancho) < 1 and abs(evento.height - self.alto) < 1:
            return
        self.ancho, self.alto = evento.width, evento.height
        self._dibujar(self._arrastre["id"] if self._arrastre else None)
        if self.capa.page is not None:
            self.capa.update()

    def _al_girar(self, evento) -> None:
        self._girar_a(float(evento.control.value))

    def _girar_a(self, grados: float) -> None:
        self.giro = grados % 360
        self.control_giro.value = self.giro
        self._dibujar()
        self._actualizar()

    def _centrar(self, _evento=None) -> None:
        self.visor.reset(400)
        self._girar_a(0)

    def _cambiar_actuador(self, id_zona: str, id_actuador: str, encendido: bool) -> None:
        try:
            error = self.controlador.cambiar_actuador(self.usuario, id_zona, id_actuador, encendido)
            self._cargar()
        except (OSError, ValueError):
            error = "No se pudo cambiar el actuador. Vuelve a intentarlo."
        self._error(error)
        self._dibujar()
        self._mostrar_panel()
        self._actualizar()

    # ---------- edición de la distribución (solo quien el controlador deja) ----------

    def _cambiar_edicion(self, _evento=None) -> None:
        self.edicion = not self.edicion and self.puede_editar
        self.boton_edicion.text = "Terminar edición" if self.edicion else "Editar distribución"
        self.boton_edicion.icon = ft.Icons.CHECK if self.edicion else ft.Icons.EDIT_LOCATION_ALT_OUTLINED
        self.pista_edicion.visible = self.edicion
        # Con la edición activa, arrastrar mueve una zona en vez de desplazar el mapa
        self.visor.pan_enabled = not self.edicion
        self.visor.scale_enabled = not self.edicion
        self.gestos.on_pan_start = self._al_empezar_arrastre if self.edicion else None
        self.gestos.on_pan_update = self._al_arrastrar if self.edicion else None
        self.gestos.on_pan_end = self._al_soltar if self.edicion else None
        self._dibujar()
        self._mostrar_panel()
        self._actualizar()

    def _al_empezar_arrastre(self, evento) -> None:
        id_zona = self.escena.zona_en(evento.local_x, evento.local_y) if self.edicion else None
        if id_zona is None:
            self._arrastre = None
            return
        zona = self._zona(id_zona)
        suelo_x, suelo_y = self.camara.a_suelo(evento.local_x, evento.local_y)
        self._arrastre = {"id": id_zona, "dx": zona["x"] - suelo_x, "dy": zona["y"] - suelo_y}
        self.seleccion = id_zona
        self._dibujar(sin=id_zona)
        self._dibujar_arrastre()
        self._mostrar_panel()
        self._actualizar()

    def _al_arrastrar(self, evento) -> None:
        if self._arrastre is None:
            return
        zona = self._zona(self._arrastre["id"])
        suelo_x, suelo_y = self.camara.a_suelo(evento.local_x, evento.local_y)
        zona["x"] = limitar(suelo_x + self._arrastre["dx"])
        zona["y"] = limitar(suelo_y + self._arrastre["dy"])
        self._dibujar_arrastre()
        if self.capa.page is not None:
            self.lienzo_arrastre.update()
            self.etiquetas[zona["id"]].update()

    def _al_soltar(self, _evento=None) -> None:
        if self._arrastre is None:
            return
        zona = self._zona(self._arrastre["id"])
        self._arrastre = None
        self.lienzo_arrastre.shapes = []
        try:
            error = self.controlador.mover_zona(self.usuario, zona["id"], zona["x"], zona["y"])
            self._cargar()
        except (OSError, ValueError):
            error = "No se pudo guardar la posición de la zona"
        self._error(error)
        self._dibujar()
        self._mostrar_panel()
        self._actualizar()
