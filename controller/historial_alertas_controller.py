"""Consulta del historial de alertas por rol y zona. Responsable: Medina (OME-75)."""
from model.lista_enlazada import ListaEnlazada
from model.usuario import Usuario
from persistence.repositorio_alertas import RepositorioAlertas
from persistence.repositorio_zonas import RepositorioZonas


ROLES_OPERATIVOS = ("jefe_sanidad", "responsable_carpa", "tecnico_logistica")


class HistorialAlertasController:

    def __init__(self, repo_zonas: RepositorioZonas, repo_alertas: RepositorioAlertas) -> None:
        self.repo_zonas = repo_zonas
        self.repo_alertas = repo_alertas

    def ve_todas_las_zonas(self, usuario: Usuario) -> bool:
        """El jefe de sanidad consulta las alertas de todo el campamento; el resto, solo las suyas."""
        return usuario.ROL == "jefe_sanidad"

    def zonas(self, usuario: Usuario) -> list[dict]:
        """Zonas actuales autorizadas y, para el jefe, zonas archivadas."""
        if usuario.ROL not in ROLES_OPERATIVOS:
            return []
        zonas = self.repo_zonas.cargar()
        opciones = [
            {"id": zona.id, "nombre": zona.nombre}
            for zona in zonas
            if usuario.ROL == "jefe_sanidad" or zona.responsable == usuario.usuario
        ]
        if usuario.ROL == "jefe_sanidad":
            for alerta in self.repo_alertas.listar():
                if not any(zona["id"] == alerta.zona for zona in opciones):
                    opciones.append({"id": alerta.zona, "nombre": alerta.zona})
        return opciones

    def consultar(self, usuario: Usuario, id_zona: str = "") -> list[dict] | str:
        """Alertas más recientes primero, conservando el nivel detectado originalmente."""
        if usuario.ROL not in ROLES_OPERATIVOS:
            return []
        zonas = self.repo_zonas.cargar()
        ve_todas = usuario.ROL == "jefe_sanidad"
        ids_permitidos = ListaEnlazada()
        for zona in zonas:
            if ve_todas or zona.responsable == usuario.usuario:
                ids_permitidos.insertar(zona.id)
        if id_zona and not ve_todas and ids_permitidos.buscar(lambda dato: dato == id_zona) is None:
            return "No tienes acceso a esa zona"

        resultado = []
        for alerta in self.repo_alertas.listar():
            if id_zona and alerta.zona != id_zona:
                continue
            if not ve_todas and ids_permitidos.buscar(lambda dato: dato == alerta.zona) is None:
                continue
            zona = zonas.buscar(lambda dato: dato.id == alerta.zona)
            sensor = zona.buscar_sensor(alerta.sensor) if zona is not None else None
            resultado.append({
                **alerta.to_dict(),
                "zona_nombre": zona.nombre if zona is not None else alerta.zona,
                "sensor_nombre": sensor.nombre if sensor is not None else alerta.sensor,
            })
        return sorted(resultado, key=lambda alerta: alerta["fecha_hora"], reverse=True)
