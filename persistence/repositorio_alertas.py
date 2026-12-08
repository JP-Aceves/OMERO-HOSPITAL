"""Historial persistente de alertas. Responsable: Medina (OME-75)."""
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import RLock

from model.alerta import Alerta
from model.lista_enlazada import ListaEnlazada


_bloqueo_alertas = RLock()


class RepositorioAlertas:

    def __init__(self, ruta: Path = Path("data/alertas.json")) -> None:
        self.ruta = Path(ruta)

    def listar(self) -> ListaEnlazada:
        """Lee una copia vigente del historial; vacío si el fichero no existe."""
        alertas = ListaEnlazada()
        with _bloqueo_alertas:
            if self.ruta.exists():
                with self.ruta.open(encoding="utf-8") as fichero:
                    for datos in json.load(fichero):
                        alertas.insertar(Alerta.desde_dict(datos))
        return alertas

    def anadir(self, alertas: ListaEnlazada) -> None:
        """Añade cada lectura una sola vez, conservando el nivel detectado originalmente."""
        if not alertas:
            return
        with _bloqueo_alertas:
            historial = self.listar()
            cambios = False
            for alerta in alertas:
                clave = self._clave(alerta)
                if historial.buscar(lambda existente: self._clave(existente) == clave) is None:
                    historial.insertar(alerta)
                    cambios = True
            if cambios:
                self._guardar(historial)

    @staticmethod
    def _clave(alerta: Alerta) -> tuple:
        # El nivel no identifica la lectura: cambiar umbrales no reescribe el pasado.
        return (
            alerta.zona, alerta.sensor, alerta.tipo,
            alerta.fecha_hora, alerta.valor, alerta.unidad,
        )

    def _guardar(self, alertas: ListaEnlazada) -> None:
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        # La lista de Python solo se crea en la frontera de serialización JSON.
        datos = [alerta.to_dict() for alerta in alertas]
        fichero = NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=self.ruta.parent,
            prefix=f".{self.ruta.name}-", suffix=".tmp", delete=False,
        )
        temporal = Path(fichero.name)
        try:
            with fichero:
                json.dump(datos, fichero, ensure_ascii=False, indent=2)
            temporal.replace(self.ruta)
        finally:
            temporal.unlink(missing_ok=True)
