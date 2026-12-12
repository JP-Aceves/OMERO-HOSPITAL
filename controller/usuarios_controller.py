"""Gestión de usuarios para el administrador. Responsable: Medina (OME-57)."""

from model.lista_enlazada import ListaEnlazada
from model.usuario import Administrador, Usuario, crear_usuario
from persistence.repositorio_json import RepositorioJSON
from persistence.repositorio_zonas import RepositorioZonas


class UsuariosController:

    def __init__(
        self, repositorio: RepositorioJSON, repo_zonas: RepositorioZonas | None = None,
    ) -> None:
        self.repositorio = repositorio
        self.repo_zonas = (
            repo_zonas if repo_zonas is not None
            else RepositorioZonas(repositorio.ruta.with_name("zonas.json"))
        )
        self._operaciones = repositorio.bloqueo

    def listar(self) -> ListaEnlazada:
        with self._operaciones:
            return self.repositorio.cargar()

    def cuentas_para(self, actual: Usuario) -> tuple:
        """(cuentas, administrador) si quien consulta es un administrador que sigue existiendo; si no, ((), None)."""
        if actual.ROL != Administrador.ROL:
            return (), None
        cuentas = self.listar()
        for cuenta in cuentas:
            if cuenta.usuario == actual.usuario and cuenta.ROL == Administrador.ROL:
                return cuentas, cuenta
        return (), None

    def cambiar_rol(self, usuario: str, rol: str) -> str | None:
        """None si va bien, o el mensaje de error."""
        with self._operaciones:
            return self._cambiar_rol(usuario, rol)

    def _cambiar_rol(self, usuario: str, rol: str) -> str | None:
        cuenta = self.repositorio.buscar_por_usuario(usuario)
        if cuenta is None:
            return "El usuario no existe"
        if cuenta.ROL == rol:
            return None

        datos = cuenta.to_dict()
        datos["rol"] = rol
        try:
            nueva_cuenta = crear_usuario(datos)
        except ValueError:
            return "Selecciona un rol válido"

        if cuenta.ROL == Administrador.ROL and not self._hay_otro_administrador(usuario):
            return "Debe quedar al menos un administrador"

        try:
            with self.repo_zonas.liberar_responsable(usuario):
                self.repositorio.actualizar(nueva_cuenta)
        except ValueError:
            return "El usuario no existe"
        except OSError:
            return "No se pudo guardar el cambio de rol"
        return None

    def eliminar(self, usuario: str, actual: Usuario) -> str | None:
        """No deja borrarse a sí mismo ni dejar la app sin ningún administrador."""
        with self._operaciones:
            return self._eliminar(usuario, actual)

    def _eliminar(self, usuario: str, actual: Usuario) -> str | None:
        cuenta_actual = self.repositorio.buscar_por_usuario(actual.usuario)
        if (
            actual.ROL != Administrador.ROL
            or cuenta_actual is None
            or cuenta_actual.ROL != Administrador.ROL
        ):
            return "Solo un administrador puede eliminar usuarios"
        if usuario == actual.usuario:
            return "No puedes eliminar tu propia cuenta"

        cuenta = self.repositorio.buscar_por_usuario(usuario)
        if cuenta is None:
            return "El usuario no existe"
        if cuenta.ROL == Administrador.ROL and not self._hay_otro_administrador(usuario):
            return "Debe quedar al menos un administrador"
        try:
            with self.repo_zonas.liberar_responsable(usuario):
                if not self.repositorio.eliminar(usuario):
                    raise ValueError("El usuario no existe")
        except ValueError:
            return "El usuario no existe"
        except OSError:
            return "No se pudo eliminar el usuario"
        return None

    # ---------- Sprint 3 · cuentas pendientes (OME-61, Mariana) ----------

    def pendientes(self) -> ListaEnlazada:
        """Cuentas con rol "pendiente", para enseñarlas arriba en la tabla del admin."""
        with self._operaciones:
            cuentas = self.repositorio.cargar()
            pendientes = ListaEnlazada()

            for cuenta in cuentas:
                if cuenta.ROL == "pendiente":
                    pendientes.insertar(cuenta)

            return pendientes
                

    def aprobar(self, usuario: str, rol: str) -> str | None:
        """Asigna un rol a una cuenta pendiente. None si va bien, o el mensaje de error.

        Errores: el usuario no existe, la cuenta no está pendiente o el rol no es válido.
        """
        with self._operaciones:
            cuenta = self.repositorio.buscar_por_usuario(usuario)

            if cuenta is None:
                return "El usuario no existe"

            if cuenta.ROL != "pendiente":
                return "La cuenta no está pendiente"

            if rol not in(
                "jefe_sanidad",
                "responsable_carpa",
                "tecnico_logistica"
            ):
                return "Selecciona un rol válido"

            datos = cuenta.to_dict()
            datos["rol"] = rol

            try:
                nueva_cuenta = crear_usuario(datos)
            except ValueError:
                return "Selecciona un rol válido"

            try:
                self.repositorio.actualizar(nueva_cuenta)
            except ValueError:
                return "El usuario no existe"

            return None


    def crear_cuenta(self, nombre: str, usuario: str, contrasena: str, repetir: str, rol: str) -> str | None:
        """Alta directa desde Gestión de usuarios, ya con rol. Reutiliza RegistroController.

        None si se creó, o el mensaje de error (los mismos que el registro).
        """
        from controller.registro_controller import RegistroController

        registro = RegistroController(self.repositorio)

        return registro.registrar(nombre, usuario, contrasena, repetir, rol)
        

    def _hay_otro_administrador(self, usuario: str) -> bool:
        return any(
            cuenta.ROL == Administrador.ROL and cuenta.usuario != usuario
            for cuenta in self.listar()
        )
