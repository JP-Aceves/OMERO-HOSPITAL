"""Lectura y escritura de usuarios en JSON. Responsable: Ivan (OME-22)."""
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import RLock

from model.lista_enlazada import ListaEnlazada
from model.usuario import Usuario, crear_usuario


class RepositorioJSON:

    # Las asignaciones y los cambios de cuenta comparten este bloqueo.
    bloqueo = RLock()

    def __init__(self, ruta: Path = Path("data/usuarios.json")) -> None:
        self.ruta = Path(ruta)
        self._contenido = self._leer()
        self._usuarios = self._deserializar(self._contenido)

    def cargar(self) -> ListaEnlazada:
        """Lee el JSON y devuelve una ListaEnlazada de Usuario."""
        return self._deserializar(self._leer())

    def _leer(self) -> bytes:
        with self.bloqueo:
            try:
                return self.ruta.read_bytes()
            except FileNotFoundError:
                return b"[]"

    @staticmethod
    def _deserializar(contenido: bytes) -> ListaEnlazada:
        usuarios = ListaEnlazada()
        for datos in json.loads(contenido):
            usuarios.insertar(crear_usuario(datos))
        return usuarios

    def _usuarios_vigentes(self) -> ListaEnlazada:
        # Mantiene la identidad de las cuentas mientras otra sesión no cambie el fichero.
        contenido = self._leer()
        if contenido != self._contenido:
            self._usuarios = self._deserializar(contenido)
            self._contenido = contenido
        return self._usuarios

    def guardar(self, usuarios: ListaEnlazada) -> None:
        """Escribe todos los usuarios en el JSON, sustituyendo lo que hubiera."""
        with self.bloqueo:
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
            datos = [usuario.to_dict() for usuario in usuarios]
            contenido = json.dumps(datos, ensure_ascii=False, indent=2).encode("utf-8")
            fichero = NamedTemporaryFile(
                mode="wb", dir=self.ruta.parent,
                prefix=f".{self.ruta.name}-", suffix=".tmp", delete=False,
            )
            temporal = Path(fichero.name)
            try:
                with fichero:
                    fichero.write(contenido)
                temporal.replace(self.ruta)
            finally:
                temporal.unlink(missing_ok=True)
            self._contenido = contenido
            self._usuarios = usuarios

    def buscar_por_usuario(self, nombre_usuario: str) -> Usuario | None:
        """Devuelve el usuario con ese nombre de usuario, o None si no existe."""
        with self.bloqueo:
            return self._usuarios_vigentes().buscar(lambda u: u.usuario == nombre_usuario)

    def anadir(self, usuario: Usuario) -> None:
        """Guarda un usuario nuevo. Lanza ValueError si el nombre de usuario ya existe."""
        with self.bloqueo:
            actuales = self._usuarios_vigentes()
            if actuales.buscar(lambda u: u.usuario == usuario.usuario) is not None:
                raise ValueError(f"El usuario '{usuario.usuario}' ya existe")
            usuarios = ListaEnlazada()
            for existente in actuales:
                usuarios.insertar(existente)
            usuarios.insertar(usuario)
            self.guardar(usuarios)

    def actualizar(self, usuario: Usuario) -> None:
        """Sustituye el usuario con ese nombre y conserva el orden."""
        with self.bloqueo:
            actuales = self._usuarios_vigentes()
            if actuales.buscar(lambda u: u.usuario == usuario.usuario) is None:
                raise ValueError(f"El usuario '{usuario.usuario}' no existe")
            usuarios = ListaEnlazada()
            for existente in actuales:
                usuarios.insertar(
                    usuario if existente.usuario == usuario.usuario else existente
                )
            self.guardar(usuarios)

    def eliminar(self, nombre_usuario: str) -> bool:
        """Elimina la cuenta por nombre. Devuelve False si no existe."""
        with self.bloqueo:
            actuales = self._usuarios_vigentes()
            if actuales.buscar(lambda u: u.usuario == nombre_usuario) is None:
                return False
            usuarios = ListaEnlazada()
            for existente in actuales:
                if existente.usuario != nombre_usuario:
                    usuarios.insertar(existente)
            self.guardar(usuarios)
            return True
