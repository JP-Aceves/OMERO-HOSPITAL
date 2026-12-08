"""Qué pantallas ve cada rol y a dónde va tras el login. Responsable: JP (OME-25).

El "/inicio" de cada rol es su dashboard: jefe (OME-40), responsable de carpa
(OME-62) y técnico de logística (OME-63). Una cuenta pendiente (OME-61) solo
ve "/pendiente" hasta que el administrador le asigna un rol. "/historico"
(OME-70) y "/mapa" (OME-82) los ven los tres roles operativos, cada uno con sus zonas.
MENU_POR_ROL es configuración fija, no datos de la app: por eso puede ser dict y list.
"""

MENU_POR_ROL: dict[str, list[tuple[str, str]]] = {
    "administrador": [("Usuarios", "/usuarios")],
    "jefe_sanidad": [("Estado global", "/inicio"), ("Mapa", "/mapa"), ("Zonas y sensores", "/zonas"),
                     ("Histórico", "/historico"), ("Historial de alertas", "/historial-alertas")],
    "responsable_carpa": [("Mi carpa", "/inicio"), ("Mapa", "/mapa"), ("Histórico", "/historico"),
                          ("Historial de alertas", "/historial-alertas")],
    "tecnico_logistica": [("Recursos", "/inicio"), ("Mapa", "/mapa"), ("Histórico", "/historico"),
                          ("Historial de alertas", "/historial-alertas")],
    "pendiente": [("Cuenta pendiente", "/pendiente")],
}


def ruta_inicial(rol: str) -> str:
    """Primera ruta del menú del rol. Si el rol no existe, vuelve al login."""
    menu = MENU_POR_ROL.get(rol)
    if not menu:
        return "/login"
    _, ruta = menu[0]
    return ruta


def puede_acceder(rol: str, ruta: str) -> bool:
    """True si la ruta está en el menú del rol."""
    for _, ruta_menu in MENU_POR_ROL.get(rol, []):
        if ruta_menu == ruta:
            return True
    return False
