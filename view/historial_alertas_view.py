"""Consulta del historial de alertas. Responsable: Medina (OME-75)."""
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

import flet as ft

from model.usuario import Usuario
from service.estado import CRITICO
from view import tema

if TYPE_CHECKING:
    from controller.historial_alertas_controller import HistorialAlertasController


_TODAS = "__todas__"


class HistorialAlertasView:

    def __init__(self, usuario: Usuario, controlador: HistorialAlertasController) -> None:
        self.usuario = usuario
        self.controlador = controlador
        self.contenido: ft.Column | None = None
        self._zonas_firma = None

    def construir(self) -> ft.Control:
        if self.contenido is None:
            self.campo_zona = ft.Dropdown(
                label="Zona", value=_TODAS, expand=True, border_radius=8,
                border_color=tema.BORDE, focused_border_color=tema.PRIMARIO,
                color=tema.TEXTO, label_style=ft.TextStyle(color=tema.TEXTO_SUAVE),
                filled=True, fill_color=tema.TARJETA,
                on_change=self._al_consultar, key="historial_alertas_zona",
            )
            self.error = ft.Text(
                visible=False, size=14, color=tema.CRITICO, key="historial_alertas_error",
            )
            self.cantidad = ft.Text(size=13, color=tema.TEXTO_SUAVE)
            self.vacio = ft.Text(
                size=14, color=tema.TEXTO_SUAVE, visible=False, key="historial_alertas_vacio",
            )
            self.resultado = ft.ResponsiveRow(spacing=14, run_spacing=14)
            self.contenido = ft.Column(
                [
                    ft.Text(
                        "Historial de alertas", size=30, color=tema.TEXTO,
                        weight=ft.FontWeight.BOLD, font_family=tema.FUENTE_TITULOS,
                    ),
                    ft.ResponsiveRow(
                        [
                            ft.Container(self.campo_zona, col={"xs": 12, "md": 8, "xl": 6}),
                            ft.Container(
                                tema.boton_secundario(
                                    "Actualizar consulta", self._al_consultar, icono=ft.Icons.REFRESH,
                                    key="historial_alertas_actualizar",
                                ),
                                col={"xs": 12, "md": 4, "xl": 6},
                                alignment=ft.alignment.center_left,
                            ),
                        ],
                        spacing=12, run_spacing=12,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    self.error,
                    self.cantidad,
                    self.resultado,
                    self.vacio,
                ],
                spacing=14, horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            )
        self.refrescar()
        return self.contenido

    def refrescar(self) -> None:
        """Recarga la consulta con el filtro actual; no genera lecturas."""
        if self.contenido is None:
            return
        seleccion = self.campo_zona.value or _TODAS
        self.campo_zona.value = seleccion
        id_zona = "" if seleccion == _TODAS else seleccion
        try:
            zonas = self.controlador.zonas(self.usuario)
            firma = tuple((zona["id"], zona["nombre"]) for zona in zonas)
            if firma != self._zonas_firma:
                todas = "Todas las zonas" if self.controlador.ve_todas_las_zonas(self.usuario) else "Todas mis zonas"
                self.campo_zona.options = [ft.dropdown.Option(_TODAS, todas)] + [
                    ft.dropdown.Option(zona["id"], zona["nombre"]) for zona in zonas
                ]
                self._zonas_firma = firma
            datos = self.controlador.consultar(self.usuario, id_zona)
        except OSError:
            self._mostrar_error("No se pudo consultar el historial de alertas. Vuelve a intentarlo.")
        else:
            if isinstance(datos, str):
                self._mostrar_error(datos)
                # La zona puede haber dejado de estar asignada a este usuario.
                if id_zona and all(zona["id"] != id_zona for zona in zonas):
                    self.campo_zona.value = _TODAS
            else:
                self.error.visible = False
                self.resultado.controls = [self._tarjeta(alerta) for alerta in datos]
                self.vacio.value = (
                    "No hay alertas registradas para esta zona."
                    if id_zona else "No hay alertas registradas."
                )
                self.vacio.visible = not datos
                self.cantidad.value = "1 alerta" if len(datos) == 1 else f"{len(datos)} alertas"
        if self.contenido.page is not None:
            self.contenido.update()

    def _al_consultar(self, _evento=None) -> None:
        self.refrescar()

    def _mostrar_error(self, mensaje: str) -> None:
        self.error.value = mensaje
        self.error.visible = True
        self.resultado.controls = []
        self.vacio.visible = False
        self.cantidad.value = ""

    def _tarjeta(self, alerta: dict) -> ft.Control:
        nivel = alerta["nivel"]
        color = tema.CRITICO if nivel == CRITICO else tema.AVISO
        valor = f"{alerta['valor']:g}".replace(".", ",")
        try:
            fecha = datetime.fromisoformat(alerta["fecha_hora"]).strftime("%d/%m/%Y %H:%M:%S")
        except ValueError:
            fecha = alerta["fecha_hora"]
        return ft.Container(
            col={"xs": 12, "md": 6, "xl": 4},
            padding=18, border_radius=12, bgcolor=tema.TARJETA,
            border=ft.border.all(1, tema.BORDE),
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Text(
                                alerta["zona_nombre"], expand=True, size=15,
                                color=tema.TEXTO, weight=ft.FontWeight.BOLD,
                            ),
                            tema.etiqueta_estado(nivel, "Crítico" if nivel == CRITICO else "Aviso"),
                        ],
                        spacing=8, vertical_alignment=ft.CrossAxisAlignment.START,
                    ),
                    ft.Text(alerta["sensor_nombre"], size=14, color=tema.TEXTO),
                    ft.Text(
                        f"{valor} {alerta['unidad']}", size=22,
                        color=color, weight=ft.FontWeight.BOLD,
                    ),
                    ft.Text(fecha, size=12, color=tema.TEXTO_SUAVE),
                ],
                spacing=8, horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
        )
