"""Motor del mapa en 3D: proyección, giro y qué zona hay bajo el ratón. Responsable: JP (OME-82)."""
import pytest

from view.mapa_isometrico import (MARGEN_ZONA, TAMANO, Camara, apagar, construir_escena,
                                  construir_zona, limitar, sombrear)

COLORES = {"normal": "#2E7D32", "aviso": "#B26A00", "critico": "#B42318",
           "primario": "#0A6CD6", "sin_acceso": "#60748A"}


def _zona(id_zona="Z1", tipo="carpa", x=24.0, y=22.0, **extra):
    return {"id": id_zona, "nombre": id_zona, "tipo": tipo, "x": x, "y": y,
            "es_suya": True, "estado": "normal", "alertas": 0, "evacuacion": False, **extra}


CAMPAMENTO = [_zona("Z1"), _zona("Z2", "zona_tecnica", 81.0, 23.0, estado="critico", evacuacion=True),
              _zona("Z3", "exterior", 81.0, 80.0)]


@pytest.mark.parametrize("giro", [0, 15, 90, 200, 345])
def test_proyectar_y_volver_al_suelo_da_el_mismo_punto(giro):
    camara = Camara(900, 580, giro)

    for x, y in ((0, 0), (24, 52), (100, 37.5)):
        vuelta = camara.a_suelo(*camara.proyectar(x, y))
        assert vuelta == pytest.approx((x, y), abs=1e-6)


@pytest.mark.parametrize("ancho, alto", [(900, 580), (420, 580), (1500, 580), (700, 300)])
@pytest.mark.parametrize("giro", [0, 45, 135, 250])
def test_el_campamento_cabe_en_pantalla_con_cualquier_giro_y_tamano(ancho, alto, giro):
    camara = Camara(ancho, alto, giro)

    escena = construir_escena(CAMPAMENTO, camara, COLORES)

    for poligono in escena.poligonos:
        for x, y in poligono.puntos:
            assert 0 <= x <= ancho and 0 <= y <= alto


def test_el_centro_del_campamento_no_se_mueve_al_girar():
    centro = Camara(900, 580, 0).proyectar(TAMANO / 2, TAMANO / 2)

    assert Camara(900, 580, 130).proyectar(TAMANO / 2, TAMANO / 2) == pytest.approx(centro)


def test_lo_alto_se_dibuja_mas_arriba_y_lo_cercano_despues():
    camara = Camara(900, 580)

    assert camara.proyectar(50, 50, 10)[1] < camara.proyectar(50, 50, 0)[1]
    assert camara.profundidad(90, 90) > camara.profundidad(10, 10)
    assert camara.profundidad(50, 50, 5) > camara.profundidad(50, 50, 0)


@pytest.mark.parametrize("giro", [0, 60, 180, 300])
def test_al_pulsar_encima_de_una_zona_se_sabe_cual_es(giro):
    camara = Camara(900, 580, giro)
    escena = construir_escena(CAMPAMENTO, camara, COLORES)

    for zona in CAMPAMENTO:
        assert escena.zona_en(*camara.proyectar(zona["x"], zona["y"], 1.0)) == zona["id"]
    assert escena.zona_en(*camara.proyectar(50, 50)) is None     # en mitad del campamento no hay nada
    assert escena.zona_en(2, 2) is None                          # ni fuera del suelo


def test_cada_zona_tiene_su_ancla_para_la_etiqueta_encima_del_objeto():
    camara = Camara(900, 580)

    escena = construir_escena(CAMPAMENTO, camara, COLORES)

    assert set(escena.anclas) == {"Z1", "Z2", "Z3"}
    for zona in CAMPAMENTO:
        suelo = camara.proyectar(zona["x"], zona["y"])
        assert escena.anclas[zona["id"]][0] == pytest.approx(suelo[0])
        assert escena.anclas[zona["id"]][1] < suelo[1]


def test_la_parcela_lleva_el_color_del_estado_de_la_zona():
    escena = construir_escena(CAMPAMENTO, Camara(900, 580), COLORES)

    def parcela(id_zona):
        return next(p for p in escena.poligonos if p.zona == id_zona and p.opacidad < 1)

    assert parcela("Z1").relleno == COLORES["normal"]
    assert parcela("Z2").relleno == COLORES["critico"]


def test_una_zona_ajena_se_dibuja_en_gris_y_sin_color_de_estado():
    ajena = _zona("Z2", "zona_tecnica", 81.0, 23.0, es_suya=False, estado=None)
    escena = construir_escena([_zona("Z1"), ajena], Camara(900, 580), COLORES)

    de_la_ajena = [p for p in escena.poligonos if p.zona == "Z2" and p.relleno]
    assert de_la_ajena
    for poligono in de_la_ajena:
        rojo, verde, azul = (int(poligono.relleno[i:i + 2], 16) for i in (1, 3, 5))
        assert max(rojo, verde, azul) - min(rojo, verde, azul) <= 60     # ningún color vivo
    assert escena.zona_en(*Camara(900, 580).proyectar(81, 23, 1)) == "Z2"  # pero se puede pulsar


def test_la_zona_elegida_y_la_evacuacion_anaden_marcas():
    camara = Camara(900, 580)
    tranquila = [_zona("Z2", "zona_tecnica", 81.0, 23.0)]
    normal = len(construir_escena(tranquila, camara, COLORES).poligonos)

    elegida = construir_escena(tranquila, camara, COLORES, seleccion="Z2").poligonos
    evacuando = construir_escena([_zona("Z2", "zona_tecnica", 81.0, 23.0, evacuacion=True)], camara, COLORES)

    assert len(elegida) == normal + 1
    assert any(p.borde == COLORES["primario"] for p in elegida)
    assert len(evacuando.poligonos) == normal + 1


def test_mientras_se_arrastra_una_zona_va_en_su_propia_capa():
    camara = Camara(900, 580)

    fondo = construir_escena(CAMPAMENTO, camara, COLORES, sin="Z1")
    capa = construir_zona(CAMPAMENTO[0], camara, COLORES)

    assert not any(p.zona == "Z1" for p in fondo.poligonos)
    assert "Z1" in fondo.anclas                      # su etiqueta sigue teniendo sitio
    assert capa.poligonos and all(p.zona in ("Z1", None) for p in capa.poligonos)
    assert capa.zona_en(*camara.proyectar(24, 22, 1)) == "Z1"


def test_las_zonas_no_se_pueden_sacar_del_campamento():
    assert limitar(-20) == MARGEN_ZONA
    assert limitar(140) == TAMANO - MARGEN_ZONA
    assert limitar(42.3456) == 42.3


def test_los_colores_se_sombrean_y_se_apagan():
    assert sombrear("#808080", 0.5) == "#404040"
    assert sombrear("#F0F0F0", 2) == "#FFFFFF"
    gris = apagar("#D92D20")
    assert gris[1:3] == gris[3:5] and int(gris[1:3], 16) > 150
