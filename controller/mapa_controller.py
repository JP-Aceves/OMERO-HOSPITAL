"""Datos del mapa del campamento (OME-82). Responsable: JP.

Todos ven dónde está cada zona, pero cada rol solo ve el estado y el detalle
de las suyas: el jefe de sanidad, todas; el responsable de carpa y el técnico
de logística, las que tienen asignadas. Solo el jefe puede recolocarlas.

Se apoya en DashboardController (lecturas y estados) y en ActuadoresController
(permisos y cambios de ventilador y LED): aquí no se repite ninguna regla.
"""
from controller.actuadores_controller import ActuadoresController
from controller.dashboard_controller import DashboardController
from model.lista_enlazada import ListaEnlazada
from model.usuario import JefeSanidad, ResponsableCarpa, TecnicoLogistica, Usuario
from service.estado import AVISO, CRITICO, NORMAL

ROLES_CON_MAPA = (JefeSanidad.ROL, ResponsableCarpa.ROL, TecnicoLogistica.ROL)

# Dónde aparece una zona que el jefe todavía no ha colocado, según su tipo.
# Es configuración fija del plano, no datos de la app: por eso puede ser dict y tuple.
SITIOS_POR_TIPO = {
    "carpa": ((24, 22), (24, 52), (24, 82), (48, 22), (48, 52), (48, 82)),
    "zona_tecnica": ((81, 23), (81, 58)),
    "exterior": ((81, 80), (48, 82)),
}


class MapaController:

    def __init__(self, dashboard: DashboardController, actuadores: ActuadoresController) -> None:
        self.dashboard = dashboard
        self.actuadores = actuadores

    def inicializar(self) -> None:
        """Prepara las lecturas al abrir el mapa (DashboardController.inicializar)."""
        self.dashboard.inicializar()

    def zonas_del_mapa(self, usuario: Usuario) -> list[dict]:
        """Una entrada por zona del campamento, lista para dibujar:

        {"id": "Z1", "nombre": "Carpa de hospitalización", "tipo": "carpa", "x": 24.0, "y": 22.0,
         "es_suya": True, "estado": "aviso", "alertas": 1, "evacuacion": False}
        En las zonas que no son del usuario: "es_suya": False, "estado": None y sin alertas.
        Un rol sin mapa (administrador, cuenta pendiente) recibe una lista vacía.
        """
        if usuario.ROL not in ROLES_CON_MAPA:
            return []
        repositorio = self.dashboard.repo_zonas
        repositorio.recargar()
        zonas = repositorio.listar()
        resumen = self.dashboard.resumen()
        resultado = []
        for zona, (x, y) in self._con_posicion(zonas):
            suya = self._es_suya(usuario, zona)
            datos = next(entrada for entrada in resumen if entrada["id"] == zona.id)
            alertas = sum(1 for sensor in datos["sensores"] if sensor["estado"] != NORMAL)
            evacuacion = zona.actuadores.buscar(
                lambda actuador: actuador.tipo == "led_evacuacion" and actuador.encendido
            ) is not None
            resultado.append({
                "id": zona.id, "nombre": zona.nombre, "tipo": zona.tipo, "x": x, "y": y,
                "es_suya": suya,
                "estado": datos["estado"] if suya else None,
                "alertas": alertas if suya else 0,
                "evacuacion": evacuacion and suya,
            })
        return resultado

    def contadores(self, usuario: Usuario) -> dict[str, int]:
        """{"normal": 2, "aviso": 1, "critico": 0} contando solo las zonas del usuario."""
        contadores = {NORMAL: 0, AVISO: 0, CRITICO: 0}
        for zona in self.zonas_del_mapa(usuario):
            if zona["es_suya"]:
                contadores[zona["estado"]] += 1
        return contadores

    def detalle(self, usuario: Usuario, id_zona: str) -> dict | str:
        """Lo que se ve al pulsar una zona. Devuelve el texto del error, o:

        {"id": "Z1", "nombre": "...", "tipo": "carpa", "responsable": "carpa", "estado": "aviso",
         "x": 24.0, "y": 22.0, "alertas": 1,
         "sensores": [{"nombre": "...", "valor": 31.4, "unidad": "°C", "estado": "aviso"}, ...],
         "actuadores": [{"id": "A1", "nombre": "Ventilador", "tipo": "ventilador",
                         "encendido": False, "puede_controlar": True}, ...]}
        """
        if usuario.ROL not in ROLES_CON_MAPA:
            return "No tienes acceso al mapa"
        repositorio = self.dashboard.repo_zonas
        zona = repositorio.buscar(id_zona)
        if zona is None:
            return "La zona no existe"
        if not self._es_suya(usuario, zona):
            return "No tienes acceso a esa zona"

        datos = next(entrada for entrada in self.dashboard.resumen() if entrada["id"] == zona.id)
        x, y = next(posicion for otra, posicion in self._con_posicion(repositorio.listar()) if otra.id == zona.id)
        controlables = ListaEnlazada()
        for zona_actuador, actuador, puede in self.actuadores.listar(usuario):
            if zona_actuador.id == zona.id and puede:
                controlables.insertar(actuador.id)
        actuadores = []
        for actuador in zona.actuadores:
            if actuador.tipo == "led_semaforo":
                continue    # el semáforo ya es el color de la zona en el mapa
            actuadores.append({
                "id": actuador.id, "nombre": actuador.nombre, "tipo": actuador.tipo,
                "encendido": actuador.encendido,
                "puede_controlar": controlables.buscar(lambda id_: id_ == actuador.id) is not None,
            })
        return {
            "id": zona.id, "nombre": zona.nombre, "tipo": zona.tipo, "responsable": zona.responsable,
            "estado": datos["estado"], "x": x, "y": y,
            "alertas": sum(1 for sensor in datos["sensores"] if sensor["estado"] != NORMAL),
            "sensores": datos["sensores"],
            "actuadores": actuadores,
        }

    def puede_recolocar(self, usuario: Usuario) -> bool:
        """True si ese usuario puede cambiar la distribución del campamento (solo el jefe de sanidad)."""
        return usuario.ROL == JefeSanidad.ROL

    def mover_zona(self, usuario: Usuario, id_zona: str, x: float, y: float) -> str | None:
        """Guarda la posición de una zona en el mapa. None si va bien, o el mensaje de error."""
        if not self.puede_recolocar(usuario):
            return "Solo el jefe de sanidad puede recolocar las zonas"
        repositorio = self.dashboard.repo_zonas
        repositorio.recargar()
        zona = repositorio.buscar(id_zona)
        if zona is None:
            return "La zona no existe"
        try:
            zona.colocar(x, y)
        except ValueError:
            return "La posición debe estar dentro del campamento"
        try:
            repositorio.actualizar(zona, conservar_estados=True)
        except (OSError, ValueError):
            return "No se pudo guardar la posición de la zona"
        return None

    def cambiar_actuador(self, usuario: Usuario, id_zona: str, id_actuador: str,
                         encendido: bool) -> str | None:
        """Enciende o apaga un actuador desde el mapa (ActuadoresController.cambiar decide el permiso)."""
        return self.actuadores.cambiar(id_zona, id_actuador, encendido, usuario)

    # ---------- privados ----------

    @staticmethod
    def _es_suya(usuario: Usuario, zona) -> bool:
        return usuario.ROL == JefeSanidad.ROL or (
            usuario.ROL in ROLES_CON_MAPA and zona.responsable == usuario.usuario
        )

    @staticmethod
    def _con_posicion(zonas: ListaEnlazada):
        """Va entregando (zona, (x, y)). Las que no están colocadas ocupan el siguiente sitio libre de su tipo."""
        usados = {tipo: 0 for tipo in SITIOS_POR_TIPO}
        for zona in zonas:
            if zona.x is not None and zona.y is not None:
                yield zona, (zona.x, zona.y)
                continue
            sitios = SITIOS_POR_TIPO[zona.tipo]
            numero = usados[zona.tipo]
            usados[zona.tipo] += 1
            if numero < len(sitios):
                x, y = sitios[numero]
            else:   # más zonas que sitios previstos: se reparten por el centro
                x, y = 20 + (numero * 23) % 60, 20 + (numero * 37) % 60
            yield zona, (float(x), float(y))
