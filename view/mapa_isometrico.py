"""Motor del mapa del campamento en 3D (OME-82). Responsable: JP.

Aquí no hay Flet: solo geometría. Cada zona es un pequeño modelo hecho de
caras en 3D (una carpa, un depósito, una estación meteorológica). La Camara
gira el campamento, lo proyecta en perspectiva isométrica y devuelve polígonos
2D ya ordenados de lejos a cerca, listos para que MapaView los pinte en un
Canvas. Así se puede probar sin abrir la app.

Coordenadas del campamento: x e y de 0 a 100 (el suelo) y z hacia arriba.
Las list son datos de dibujo que se entregan a la vista, no datos de la app.
"""
import math
from dataclasses import dataclass, field

TAMANO = 100.0          # lado del campamento
MARGEN_ZONA = 13.0      # una zona no se puede colocar más cerca del borde
ALTURA_MAXIMA = 16.0    # del objeto más alto, para que quepa en pantalla
GROSOR_SUELO = 3.0

_COS30 = math.cos(math.radians(30))
_SEN30 = 0.5
_ALZADO = 0.9           # cuánto sube en pantalla una unidad de altura
_HACIA_CAMARA = (1.0, 1.0, 2 * _SEN30 / _ALZADO)
_LUZ = (0.30, 0.50, 0.81)

# Materiales de la maqueta (los colores de estado llegan desde view/tema.py)
SUELO = "#DCE7D3"
SUELO_LATERAL = "#B8A88A"
CAMINO = "#F1ECDD"
LONA = "#F6F8FA"
LONA_PARED = "#E4E9EF"
CRUZ = "#D92D20"
PUERTA = "#5D6B7A"
VENTANA = "#A9C7E8"
DEPOSITO = "#5B8DB8"
DEPOSITO_TAPA = "#7FA9CC"
GENERADOR = "#6E8060"
ACERO = "#8A99A8"
NARANJA = "#F79009"
PANEL_SOLAR = "#274C77"
ARMARIO = "#EEF2F6"
BIDON = "#C4553B"
TRONCO = "#8B6B4A"
HOJA = "#5E9C6B"
HOJA_CLARA = "#74B281"
LAMPARA_APAGADA = "#9AA7B4"

TAMANO_PARCELA = {"carpa": (11.0, 7.5), "zona_tecnica": (11.0, 8.5), "exterior": (9.0, 7.5)}
ALTURA_ZONA = {"carpa": 7.8, "zona_tecnica": 9.6, "exterior": 13.0}


# ---------- colores ----------

def _rgb(color: str) -> tuple[int, int, int]:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def _hex(rojo: float, verde: float, azul: float) -> str:
    return "#{:02X}{:02X}{:02X}".format(*(max(0, min(255, round(c))) for c in (rojo, verde, azul)))


def sombrear(color: str, factor: float) -> str:
    """El mismo color más oscuro (factor < 1) o más claro (factor > 1)."""
    rojo, verde, azul = _rgb(color)
    return _hex(rojo * factor, verde * factor, azul * factor)


def apagar(color: str) -> str:
    """Versión gris y clara del color: así se ven las zonas que no son del usuario."""
    rojo, verde, azul = _rgb(color)
    gris = 0.30 * rojo + 0.59 * verde + 0.11 * azul
    claro = gris * 0.45 + 255 * 0.55
    return _hex(claro, claro, claro + 4)


# ---------- piezas ----------

@dataclass
class Cara:
    """Un polígono plano en 3D. calcos: dibujos pegados encima (puerta, cruz, ventanas)."""
    puntos: list
    color: str
    calcos: list = field(default_factory=list)
    doble: bool = False     # se ve por los dos lados (una bandera, un panel)


@dataclass
class Cuerpo:
    """Un sólido convexo: sus caras se ordenan y se sombrean juntas."""
    caras: list
    zona: str | None = None


@dataclass
class Poligono:
    """Lo que pinta la vista: puntos de pantalla, relleno y borde."""
    puntos: list
    relleno: str | None = None
    opacidad: float = 1.0
    borde: str | None = None
    grosor: float = 0.0
    opacidad_borde: float = 1.0
    guiones: bool = False
    cerrado: bool = True
    zona: str | None = None


@dataclass
class Escena:
    poligonos: list
    anclas: dict            # id de zona -> punto de pantalla donde va su etiqueta

    def zona_en(self, x: float, y: float) -> str | None:
        """Id de la zona dibujada en ese punto de la pantalla (la de más cerca), o None."""
        for poligono in reversed(self.poligonos):
            if poligono.zona is not None and poligono.cerrado and _dentro(poligono.puntos, x, y):
                return poligono.zona
        return None


def _dentro(puntos: list, x: float, y: float) -> bool:
    dentro = False
    anterior = puntos[-1]
    for actual in puntos:
        (x1, y1), (x2, y2) = anterior, actual
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            dentro = not dentro
        anterior = actual
    return dentro


# ---------- cámara ----------

class Camara:
    """Proyección isométrica del campamento, girado `giro` grados sobre su centro."""

    def __init__(self, ancho: float, alto: float, giro: float = 0.0, margen: float = 28.0) -> None:
        self.ancho = max(float(ancho), 240.0)
        self.alto = max(float(alto), 200.0)
        self.giro = giro % 360
        angulo = math.radians(self.giro)
        self._cos = math.cos(angulo)
        self._sen = math.sin(angulo)
        # La escala no depende del giro: así el campamento no "respira" al girarlo
        por_ancho = (self.ancho - 2 * margen) / (2 * TAMANO * _COS30)
        por_alto = (self.alto - 2 * margen) / (2 * TAMANO * _SEN30 + (ALTURA_MAXIMA + GROSOR_SUELO) * _ALZADO)
        self.escala = max(0.5, min(por_ancho, por_alto))
        self.centro_x = self.ancho / 2
        self.centro_y = self.alto / 2 + (ALTURA_MAXIMA - GROSOR_SUELO) * _ALZADO * self.escala / 2

    def _girar(self, x: float, y: float) -> tuple[float, float]:
        return x * self._cos - y * self._sen, x * self._sen + y * self._cos

    def proyectar(self, x: float, y: float, z: float = 0.0) -> tuple[float, float]:
        """Punto del campamento -> punto de la pantalla."""
        gx, gy = self._girar(x - TAMANO / 2, y - TAMANO / 2)
        return (
            self.centro_x + (gx - gy) * _COS30 * self.escala,
            self.centro_y + (gx + gy) * _SEN30 * self.escala - z * _ALZADO * self.escala,
        )

    def profundidad(self, x: float, y: float, z: float = 0.0) -> float:
        """Cuanto mayor, más cerca de la cámara (se pinta más tarde)."""
        gx, gy = self._girar(x - TAMANO / 2, y - TAMANO / 2)
        return gx + gy + z * _HACIA_CAMARA[2]

    def a_suelo(self, pantalla_x: float, pantalla_y: float) -> tuple[float, float]:
        """Lo contrario de proyectar, para un punto del suelo (z = 0)."""
        u = (pantalla_x - self.centro_x) / (_COS30 * self.escala)
        v = (pantalla_y - self.centro_y) / (_SEN30 * self.escala)
        gx, gy = (u + v) / 2, (v - u) / 2
        return (gx * self._cos + gy * self._sen + TAMANO / 2,
                -gx * self._sen + gy * self._cos + TAMANO / 2)

    def se_ve(self, normal: tuple) -> bool:
        gx, gy = self._girar(normal[0], normal[1])
        return gx * _HACIA_CAMARA[0] + gy * _HACIA_CAMARA[1] + normal[2] * _HACIA_CAMARA[2] > 1e-6


def limitar(valor: float) -> float:
    """Deja una coordenada dentro de la parte del campamento donde cabe una zona."""
    return round(max(MARGEN_ZONA, min(TAMANO - MARGEN_ZONA, valor)), 1)


# ---------- geometría ----------

def _centro(puntos: list) -> tuple:
    total = len(puntos)
    return (sum(p[0] for p in puntos) / total, sum(p[1] for p in puntos) / total,
            sum(p[2] for p in puntos) / total)


def _normal(puntos: list) -> tuple:
    """Normal de un polígono (método de Newell), de longitud 1."""
    nx = ny = nz = 0.0
    anterior = puntos[-1]
    for actual in puntos:
        nx += (anterior[1] - actual[1]) * (anterior[2] + actual[2])
        ny += (anterior[2] - actual[2]) * (anterior[0] + actual[0])
        nz += (anterior[0] - actual[0]) * (anterior[1] + actual[1])
        anterior = actual
    largo = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    return nx / largo, ny / largo, nz / largo


def _area(puntos: list) -> float:
    """Área de un polígono de pantalla."""
    suma = 0.0
    anterior = puntos[-1]
    for actual in puntos:
        suma += anterior[0] * actual[1] - actual[0] * anterior[1]
        anterior = actual
    return abs(suma) / 2


def _luz(normal: tuple) -> float:
    return 0.72 + 0.28 * (normal[0] * _LUZ[0] + normal[1] * _LUZ[1] + normal[2] * _LUZ[2])


def _caja(x0, y0, z0, x1, y1, z1, color: str, tapa: str | None = None) -> Cuerpo:
    return Cuerpo([
        Cara([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], tapa or color),
        Cara([(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], color),
        Cara([(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)], color),
        Cara([(x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1)], color),
        Cara([(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], color),
    ])


def _anillo(cx: float, cy: float, radio: float, lados: int, z: float) -> list:
    return [(cx + radio * math.cos(2 * math.pi * i / lados),
             cy + radio * math.sin(2 * math.pi * i / lados), z) for i in range(lados)]


def _cilindro(cx, cy, radio, z0, z1, color: str, tapa: str, lados: int = 12,
              punta: float | None = None) -> Cuerpo:
    """Prisma de muchos lados. Con `punta`, acaba en un tejado cónico en vez de en una tapa plana."""
    abajo, arriba = _anillo(cx, cy, radio, lados, z0), _anillo(cx, cy, radio, lados, z1)
    caras = []
    for i in range(lados):
        j = (i + 1) % lados
        caras.append(Cara([abajo[i], abajo[j], arriba[j], arriba[i]], color))
        if punta is not None:
            caras.append(Cara([arriba[i], arriba[j], (cx, cy, punta)], tapa))
    if punta is None:
        caras.append(Cara(arriba, tapa))
    return Cuerpo(caras)


def _piramide(base: list, punta: tuple, color: str) -> Cuerpo:
    caras = [Cara([base[i], base[(i + 1) % len(base)], punta], color) for i in range(len(base))]
    caras.append(Cara(list(base), color))
    return Cuerpo(caras)


def _mover(cuerpos: list, dx: float, dy: float, zona: str | None = None) -> list:
    def mover(puntos: list) -> list:
        return [(x + dx, y + dy, z) for x, y, z in puntos]

    movidos = []
    for cuerpo in cuerpos:
        caras = [Cara(mover(cara.puntos), cara.color,
                      [(mover(puntos), color) for puntos, color in cara.calcos], cara.doble)
                 for cara in cuerpo.caras]
        movidos.append(Cuerpo(caras, zona if zona is not None else cuerpo.zona))
    return movidos


# ---------- modelos de cada tipo de zona (centrados en 0, 0) ----------

def _carpa() -> list:
    """Carpa de hospital: paredes de lona, tejado a dos aguas y cruz roja."""
    mx, my, pared, cumbrera = 8.5, 5.0, 4.2, 7.8
    largo_faldon = math.hypot(my, cumbrera - pared)

    def en_faldon(lado: int, u: float, d: float) -> tuple:
        """Punto del faldón: u a lo largo de la carpa, d = distancia subiendo desde el alero."""
        t = d / largo_faldon
        return u, lado * my * (1 - t), pared + (cumbrera - pared) * t

    def cruz(lado: int) -> list:
        centro, brazo, ancho = largo_faldon / 2, 2.1, 0.7
        contorno = [(-ancho, -brazo), (ancho, -brazo), (ancho, -ancho), (brazo, -ancho), (brazo, ancho),
                    (ancho, ancho), (ancho, brazo), (-ancho, brazo), (-ancho, ancho), (-brazo, ancho),
                    (-brazo, -ancho), (-ancho, -ancho)]
        return [en_faldon(lado, u, centro + d) for u, d in contorno]

    def ventanas(lado: int) -> list:
        y = lado * my
        return [([(c - 1.1, y, 1.7), (c + 1.1, y, 1.7), (c + 1.1, y, 3.2), (c - 1.1, y, 3.2)], VENTANA)
                for c in (-5.2, 0.0, 5.2)]

    def puerta(lado: int) -> list:
        x = lado * mx
        return [([(x, -1.5, 0), (x, 1.5, 0), (x, 1.5, 3.4), (x, -1.5, 3.4)], PUERTA)]

    def hastial(lado: int) -> Cara:
        x = lado * mx
        return Cara([(x, -my, 0), (x, my, 0), (x, my, pared), (x, 0, cumbrera), (x, -my, pared)],
                    LONA_PARED, puerta(lado))

    def pared_larga(lado: int) -> Cara:
        y = lado * my
        return Cara([(-mx, y, 0), (mx, y, 0), (mx, y, pared), (-mx, y, pared)], LONA_PARED, ventanas(lado))

    def faldon(lado: int) -> Cara:
        y = lado * my
        return Cara([(-mx, y, pared), (mx, y, pared), (mx, 0, cumbrera), (-mx, 0, cumbrera)],
                    LONA, [(cruz(lado), CRUZ)])

    return [Cuerpo([pared_larga(1), pared_larga(-1), hastial(1), hastial(-1), faldon(1), faldon(-1)])]


def _zona_tecnica(evacuacion: bool) -> list:
    """Depósito de agua, generador, bidones y la baliza de evacuación."""
    lampara = CRUZ if evacuacion else LAMPARA_APAGADA
    generador = _caja(2.6, -3.4, 0, 8.8, 1.4, 3.6, GENERADOR, sombrear(GENERADOR, 1.12))
    franja = sombrear(NARANJA, 1.05)
    for cara, (xa, ya, xb, yb) in zip(generador.caras[1:], (
            (2.6, -3.4, 8.8, -3.4), (2.6, 1.4, 8.8, 1.4), (2.6, -3.4, 2.6, 1.4), (8.8, -3.4, 8.8, 1.4))):
        cara.calcos.append(([(xa, ya, 2.2), (xb, yb, 2.2), (xb, yb, 2.9), (xa, ya, 2.9)], franja))
    return [
        _cilindro(-4.4, -0.6, 4.4, 0, 8.0, DEPOSITO, DEPOSITO_TAPA, punta=9.6),
        generador,
        _caja(3.4, -2.6, 3.6, 4.6, -1.4, 5.2, ACERO),
        _cilindro(4.2, 5.0, 1.15, 0, 2.6, BIDON, sombrear(BIDON, 1.2), lados=8),
        _cilindro(7.0, 5.4, 1.15, 0, 2.6, sombrear(DEPOSITO, 0.9), DEPOSITO_TAPA, lados=8),
        _caja(-9.3, 5.6, 0, -8.9, 6.0, 5.2, ACERO),
        _piramide(_anillo(-9.1, 5.8, 0.95, 6, 5.2), (-9.1, 5.8, 7.0), lampara),
    ]


def _exterior() -> list:
    """Estación meteorológica: mástil con anemómetro, manga de viento, armario y panel solar."""
    cuerpos = [
        _caja(-3.3, -0.3, 0, -2.7, 0.3, 12.4, ACERO),
        _caja(-5.6, -0.2, 12.4, -0.4, 0.2, 12.8, ACERO),
        _caja(-3.2, -2.6, 12.4, -2.8, 2.6, 12.8, ACERO),
    ]
    for x, y in ((-5.9, 0.0), (-0.1, 0.0), (-3.0, -2.9), (-3.0, 2.9)):
        cuerpos.append(_caja(x - 0.5, y - 0.5, 12.1, x + 0.5, y + 0.5, 13.1, sombrear(ACERO, 0.75)))
    boca = [(-3.7, 0.4, 9.2), (-2.3, 0.4, 9.2), (-2.3, 0.4, 10.6), (-3.7, 0.4, 10.6)]
    cuerpos.append(_piramide(boca, (-3.0, 5.4, 9.5), NARANJA))
    cuerpos.append(_caja(2.2, -3.0, 0, 6.2, 0.6, 3.2, ARMARIO, sombrear(ARMARIO, 1.03)))
    cuerpos.append(_caja(2.3, 4.0, 0, 2.7, 4.4, 3.0, ACERO))
    cuerpos.append(_caja(5.9, 4.0, 0, 6.3, 4.4, 3.0, ACERO))
    cuerpos.append(Cuerpo([Cara([(1.6, 2.6, 2.2), (7.0, 2.6, 2.2), (7.0, 5.6, 4.4), (1.6, 5.6, 4.4)],
                                PANEL_SOLAR, doble=True)]))
    for x, y in ((-7.6, -6.0), (7.6, -6.0), (-7.6, 6.0), (7.6, 6.0)):
        cuerpos.append(_piramide(_anillo(x, y, 0.75, 4, 0), (x, y, 1.9), NARANJA))
    return cuerpos


def _arbol(x: float, y: float) -> list:
    return [
        _caja(x - 0.35, y - 0.35, 0, x + 0.35, y + 0.35, 1.6, TRONCO),
        _piramide(_anillo(x, y, 2.5, 6, 1.3), (x, y, 5.2), HOJA),
        _piramide(_anillo(x, y, 1.9, 6, 3.4), (x, y, 7.0), HOJA_CLARA),
    ]


def _decorado() -> list:
    """Lo que no es una zona: valla, árboles y la bandera de la entrada."""
    cuerpos = []
    borde = 1.6
    for paso in range(0, 101, 10):
        posicion = borde + paso * (TAMANO - 2 * borde) / 100
        for x, y in ((posicion, borde), (posicion, TAMANO - borde), (borde, posicion), (TAMANO - borde, posicion)):
            if 59 < x < 69 and y > 90:
                continue    # hueco de la entrada
            cuerpos.append(_caja(x - 0.3, y - 0.3, 0, x + 0.3, y + 0.3, 1.9, ACERO))
    for x, y in ((6.0, 6.5), (93.5, 6.0), (6.5, 93.5), (94.0, 51.0), (5.5, 46.0), (40.0, 5.0)):
        cuerpos.extend(_arbol(x, y))
    cuerpos.append(_caja(70.2, 94.6, 0, 70.6, 95.0, 9.0, ACERO))
    bandera = [(70.6, 94.8, 6.2), (75.2, 94.8, 6.2), (75.2, 94.8, 8.8), (70.6, 94.8, 8.8)]
    cruz = [(72.5, 94.8, 6.6), (73.3, 94.8, 6.6), (73.3, 94.8, 7.1), (74.0, 94.8, 7.1), (74.0, 94.8, 7.9),
            (73.3, 94.8, 7.9), (73.3, 94.8, 8.4), (72.5, 94.8, 8.4), (72.5, 94.8, 7.9), (71.8, 94.8, 7.9),
            (71.8, 94.8, 7.1), (72.5, 94.8, 7.1)]
    cuerpos.append(Cuerpo([Cara(bandera, LONA, [(cruz, CRUZ)], doble=True)]))
    return cuerpos


def _modelo(zona: dict) -> list:
    if zona["tipo"] == "carpa":
        return _carpa()
    if zona["tipo"] == "zona_tecnica":
        return _zona_tecnica(bool(zona.get("evacuacion")))
    return _exterior()


# ---------- la escena ----------

def construir_escena(zonas: list, camara: Camara, colores: dict, seleccion: str | None = None,
                     edicion: bool = False, sin: str | None = None) -> Escena:
    """Dibuja el campamento entero.

    zonas: lo que devuelve MapaController.zonas_del_mapa().
    colores: {"normal", "aviso", "critico", "primario", "sin_acceso"} en "#RRGGBB" (salen de view/tema.py).
    sin: id de una zona que no se dibuja (la que el jefe está arrastrando va en otra capa).
    """
    poligonos: list = []
    anclas = {zona["id"]: _ancla(camara, zona) for zona in zonas}
    zonas = [zona for zona in zonas if zona["id"] != sin]

    def plano(puntos: list, **estilo) -> None:
        poligonos.append(Poligono([camara.proyectar(*punto) for punto in puntos], **estilo))

    def rectangulo(x0, y0, x1, y1) -> list:
        return [(x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0)]

    # 1. El suelo: una losa con grosor, caminos y cuadrícula
    _pintar_cuerpo(poligonos, camara, _caja(0, 0, -GROSOR_SUELO, TAMANO, TAMANO, 0, SUELO_LATERAL, SUELO), False)
    plano(rectangulo(62, 2, 66, 100), relleno=CAMINO)
    plano(rectangulo(4, 36, 62, 40), relleno=CAMINO)
    plano(rectangulo(4, 64, 62, 68), relleno=CAMINO)
    plano(rectangulo(66, 40, 96, 44), relleno=CAMINO)
    for linea in range(10, 100, 10):
        estilo = {"borde": "#FFFFFF" if not edicion else colores["primario"],
                  "grosor": 1.0, "opacidad_borde": 0.55 if not edicion else 0.35, "cerrado": False}
        plano([(linea, 0, 0), (linea, TAMANO, 0)], **estilo)
        plano([(0, linea, 0), (TAMANO, linea, 0)], **estilo)
    plano(rectangulo(1.6, 1.6, TAMANO - 1.6, TAMANO - 1.6), borde=ACERO, grosor=1.2, opacidad_borde=0.7)
    # Flecha del norte, para no perderse al girar el mapa
    plano([(8, 84, 0), (10.2, 90, 0), (8, 88.6, 0), (5.8, 90, 0)], relleno=CRUZ, opacidad=0.85)

    # 2. La parcela de cada zona, con el color de su estado
    ordenadas = sorted(zonas, key=lambda zona: camara.profundidad(zona["x"], zona["y"]))
    for zona in ordenadas:
        _pintar_parcela(plano, zona, colores, seleccion == zona["id"], edicion)

    # 3. Los objetos, de lejos a cerca
    cuerpos = _decorado()
    apagados = set()
    for zona in ordenadas:
        modelo = _mover(_modelo(zona), zona["x"], zona["y"], zona["id"])
        if not zona.get("es_suya"):
            apagados.update(id(cuerpo) for cuerpo in modelo)
        cuerpos.extend(modelo)
    cuerpos.sort(key=lambda cuerpo: _orden(camara, cuerpo))
    for cuerpo in cuerpos:
        _pintar_cuerpo(poligonos, camara, cuerpo, id(cuerpo) in apagados)

    return Escena(poligonos, anclas)


def construir_zona(zona: dict, camara: Camara, colores: dict, edicion: bool = True) -> Escena:
    """Solo una zona, elegida: la capa que se repinta mientras el jefe la arrastra."""
    poligonos: list = []

    def plano(puntos: list, **estilo) -> None:
        poligonos.append(Poligono([camara.proyectar(*punto) for punto in puntos], **estilo))

    _pintar_parcela(plano, zona, colores, True, edicion)
    cuerpos = _mover(_modelo(zona), zona["x"], zona["y"], zona["id"])
    cuerpos.sort(key=lambda cuerpo: _orden(camara, cuerpo))
    for cuerpo in cuerpos:
        _pintar_cuerpo(poligonos, camara, cuerpo, not zona.get("es_suya"))
    return Escena(poligonos, {zona["id"]: _ancla(camara, zona)})


def _ancla(camara: Camara, zona: dict) -> tuple[float, float]:
    return camara.proyectar(zona["x"], zona["y"], ALTURA_ZONA[zona["tipo"]] + 2.5)


def _orden(camara: Camara, cuerpo: Cuerpo) -> float:
    """Orden de pintado de un cuerpo: manda su sitio en el suelo y, a igualdad, lo de arriba va después."""
    x, y, z = _centro([punto for cara in cuerpo.caras for punto in cara.puntos])
    return camara.profundidad(x, y) + 0.25 * z


def _pintar_parcela(plano, zona: dict, colores: dict, elegida: bool, edicion: bool) -> None:
    mitad_x, mitad_y = TAMANO_PARCELA[zona["tipo"]]
    x, y = zona["x"], zona["y"]

    def parcela(factor: float = 1.0) -> list:
        return [(x - mitad_x * factor, y - mitad_y * factor, 0), (x + mitad_x * factor, y - mitad_y * factor, 0),
                (x + mitad_x * factor, y + mitad_y * factor, 0), (x - mitad_x * factor, y + mitad_y * factor, 0)]

    if not zona.get("es_suya"):
        gris = colores["sin_acceso"]
        plano(parcela(), relleno=gris, opacidad=0.12, borde=gris, grosor=1.2, opacidad_borde=0.7,
              guiones=True, zona=zona["id"])
        return

    color = colores[zona.get("estado") or "normal"]
    if zona.get("evacuacion"):
        circulo = [(px, py, 0) for px, py, _ in _anillo(x, y, 15.5, 28, 0)]
        plano(circulo, relleno=colores["critico"], opacidad=0.14, borde=colores["critico"],
              grosor=1.5, opacidad_borde=0.5, guiones=True)
    if zona.get("estado") == "critico":
        plano(parcela(1.34), borde=color, grosor=2.0, opacidad_borde=0.22)
        plano(parcela(1.17), borde=color, grosor=2.0, opacidad_borde=0.45)
    plano(parcela(), relleno=color, opacidad=0.36 if elegida else 0.22, borde=color,
          grosor=3.0 if elegida else 2.0, guiones=edicion, zona=zona["id"])
    if elegida:
        plano(parcela(1.09), borde=colores["primario"], grosor=2.5)


def _pintar_cuerpo(poligonos: list, camara: Camara, cuerpo: Cuerpo, apagado: bool) -> None:
    centro_cuerpo = _centro([punto for cara in cuerpo.caras for punto in cara.puntos])
    visibles = []
    for cara in cuerpo.caras:
        normal = _normal(cara.puntos)
        centro = _centro(cara.puntos)
        hacia_fuera = sum(normal[i] * (centro[i] - centro_cuerpo[i]) for i in range(3))
        if hacia_fuera < 0 and not cara.doble:
            normal = (-normal[0], -normal[1], -normal[2])
        if not camara.se_ve(normal):
            if not cara.doble:
                continue
            normal = (-normal[0], -normal[1], -normal[2])
        # La luz gira con la cámara: lo que se ve siempre queda bien iluminado
        girada = (*camara._girar(normal[0], normal[1]), normal[2])
        visibles.append((camara.profundidad(*centro), cara, _luz(girada)))
    visibles.sort(key=lambda dato: dato[0])
    for _, cara, luz in visibles:
        color = sombrear(apagar(cara.color) if apagado else cara.color, luz)
        puntos = [camara.proyectar(*punto) for punto in cara.puntos]
        # A las caras diminutas (postes, conos) no les hace falta borde: menos trazos que pintar
        con_borde = _area(puntos) > 70
        poligonos.append(Poligono(
            puntos, relleno=color, borde=sombrear(color, 0.86) if con_borde else None,
            grosor=0.8 if con_borde else 0.0, zona=cuerpo.zona,
        ))
        for puntos, color_calco in cara.calcos:
            calco = sombrear(apagar(color_calco) if apagado else color_calco, luz)
            poligonos.append(Poligono([camara.proyectar(*punto) for punto in puntos], relleno=calco,
                                      zona=cuerpo.zona))
