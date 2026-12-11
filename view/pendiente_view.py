"""Pantalla "Cuenta pendiente" para quien se acaba de registrar. Responsable: Mariana (OME-61).

Explica que el administrador tiene que asignarle un rol y deja cerrar sesión.
"""

import flet as ft

from model.usuario import Usuario
from view import tema


class PendienteView:

    def __init__(self, usuario: Usuario) -> None:
        self.usuario = usuario

    def construir(self) -> ft.Control:
        tarjeta = ft.Container(
            content=ft.Column(
                [
                    ft.Icon(
                        ft.Icons.HOURGLASS_EMPTY,
                        size=52,
                        color=tema.PRIMARIO,
                    ),
                    ft.Text(
                        "Cuenta pendiente",
                        size=28,
                        weight=ft.FontWeight.BOLD,
                        color=tema.TEXTO,
                        font_family=tema.FUENTE_TITULOS,
                        text_align=ft.TextAlign.CENTER,
                    ),
                    ft.Text(
                        f"Hola, {self.usuario.nombre}.",
                        size=16,
                        color=tema.TEXTO,
                        text_align=ft.TextAlign.CENTER,
                    ),
                    ft.Text(
                        "Tu cuenta se ha creado correctamente. "
                        "El administrador tiene que asignarte un rol "
                        "antes de que puedas acceder a las funciones "
                        "de OMERO.",
                        size=14,
                        color=tema.TEXTO_SUAVE,
                        text_align=ft.TextAlign.CENTER,
                    ),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=16,
                tight=True,
            ),
            padding=32,
            bgcolor=tema.TARJETA,
            border=ft.border.all(1, tema.BORDE),
            border_radius=16,
            width=480,
        )

        return ft.Container(
            content=tarjeta,
            alignment=ft.alignment.center,
            expand=True,
            padding=20,
        )
