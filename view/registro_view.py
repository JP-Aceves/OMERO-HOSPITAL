"""Pantalla de registro. Responsable: Medina (OME-24)."""
from typing import Callable

import flet as ft

from view import tema


class RegistroView:
    RUTA = "/registro"

    def __init__(self, al_registrar: Callable[[str, str, str, str], str | None], al_volver: Callable[[], None]) -> None:
        """al_registrar(nombre, usuario, contrasena, repetir) devuelve None si va bien, o el error."""
        self.al_registrar = al_registrar
        self.al_volver = al_volver

    def construir(self) -> ft.View:
        nombre = tema.campo_texto(
            "Nombre",
             key="test:registro_nombre",
            autofocus=True,
        )

        usuario = tema.campo_texto(
            "Usuario",
            key="test:registro_usuario",
            autocorrect=False,
            enable_suggestions=False,
        )

        contrasena = tema.campo_texto(
            "Contraseña",
            key="test:registro_contrasena",
            password=True,
            can_reveal_password=True,
            autocorrect=False,
            enable_suggestions=False,
            col={"xs": 12, "sm": 6},
        )

        repetir = tema.campo_texto(
            "Repetir contraseña",
            key="test:registro_repetir",
            password=True,
            can_reveal_password=True,
            autocorrect=False,
            enable_suggestions=False,
            col={"xs": 12, "sm": 6},
        )

        mensaje_error = ft.Text(
            "", key="test:registro_error", color=tema.CRITICO, size=13, visible=False
        )

        def registrar(_):
            error = self.al_registrar(
                nombre.value or "",
                usuario.value or "",
                contrasena.value or "",
                repetir.value or "",
            )
            if error is not None:
                mensaje_error.value = error
                mensaje_error.visible = True
                mensaje_error.update()

        repetir.on_submit = registrar
        botones = ft.ResponsiveRow(
            [
                tema.boton_secundario(
                    "Volver al login",
                    lambda _: self.al_volver(),
                    key="test:registro_volver",
                    height=48,
                    expand=True,
                    col={"xs": 12, "sm": 6},
                ),
                tema.boton_primario(
                    "Registrarme",
                    registrar,
                    key="test:registro_enviar",
                    expand=True,
                    col={"xs": 12, "sm": 6},
                ),
            ],
            spacing=12,
            run_spacing=12,
        )
        
        tarjeta = ft.Container(
            padding=20, bgcolor=tema.TARJETA,
            border=ft.border.all(1, "#DFE6EE"), border_radius=16,
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Icon(ft.Icons.DONUT_LARGE, color=tema.PRIMARIO, size=26),
                            ft.Text(
                                "OMERO", size=18, weight=ft.FontWeight.BOLD,
                                font_family=tema.FUENTE_TITULOS,
                                color=tema.TEXTO,
                            ),
                        ],
                        spacing=8,
                    ),
                    ft.Column(
                        [
                            ft.Text(
                                "Crear cuenta", size=26, weight=ft.FontWeight.BOLD,
                                color=tema.TEXTO, font_family=tema.FUENTE_TITULOS,
                            ),
                            ft.Text(
                                "El jefe de sanidad asignará tus zonas después del registro.",
                                size=13, color=tema.TEXTO_SUAVE,
                            ),
                        ],
                        spacing=6,
                    ),
                    nombre,
                    usuario,
                    ft.ResponsiveRow(
                        [contrasena, repetir], spacing=12, run_spacing=16
                    ),
                    ft.Text(
                        "Todos los campos son obligatorios.", size=12, color=tema.TEXTO_SUAVE
                    ),
                    mensaje_error,
                    botones,
                ],
                spacing=16, tight=True,
            ),
        )
        responsive = ft.ResponsiveRow(
            [ft.Container(content=tarjeta, col={"xs": 12, "sm": 10, "md": 8, "lg": 6, "xl": 5})],
            alignment=ft.MainAxisAlignment.CENTER,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            expand=True,
            spacing=0,
            run_spacing=0,
        )
        return ft.View(
            self.RUTA, [ft.Container(content=responsive, expand=True, padding=16)], bgcolor=tema.FONDO,
            scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            vertical_alignment=ft.MainAxisAlignment.CENTER,
        )
