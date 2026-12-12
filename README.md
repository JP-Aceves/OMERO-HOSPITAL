# OMERO · Monitor de Hospital de Campaña

Aplicación de escritorio para supervisar las **condiciones ambientales, los riesgos y los recursos críticos de un hospital de campaña** desplegado en una zona crítica. Cada tipo de usuario ve la información y las acciones que le corresponden, recibe alertas en tiempo real y consulta predicciones sobre el agotamiento de recursos.

Proyecto integrador de **Proyecto de Informática I y II**, Grado en Ingeniería Informática, Universidad Europea de Madrid, curso 2026-27.

---

> - **Landing Page:** [jp-aceves.github.io/OMERO-HOSPITAL](https://jp-aceves.github.io/OMERO-HOSPITAL/)
> - **Notion Workspace:** [Proyecto de Informática · OMERO](https://learningresourcess.notion.site/Proyecto-de-Inform-tica-OMERO-Hospital-de-campa-a-3ed09b9060ac8164be89d91fb4c22605)
> - **GitHub Projects:** [Tablero del proyecto](https://github.com/users/JP-Aceves/projects/3/views/1)

---

## Funcionalidades

- Login único para todos los roles y vista de registro.
- Dashboard diferente para cada rol.
- Lecturas de sensores por zona (carpa, zona técnica, exterior).
- Alertas por umbrales con semáforo verde / amarillo / rojo.
- Histórico de lecturas y gráficas de evolución.
- Mapa del campamento en 3D: cada zona con el color de su estado y su información al pulsarla.
- Predicción por regresión lineal (tiempo restante hasta vaciar el depósito).
- Control del ventilador y de los indicadores LED.
- Interfaz responsive.

## Roles

| Rol | Qué ve |
|---|---|
| **Administrador** | Gestión de las cuentas de usuario |
| **Jefe de sanidad** | Todas las zonas, gestión de zonas y sensores, asignación de responsables, alertas, histórico y predicciones |
| **Responsable de carpa** | Temperatura, humedad, calidad del aire, luz y ventilación de su carpa |
| **Técnico de logística** | Nivel de depósitos, humo/gas, viento, control de actuadores |

## Sensores y actuadores

| Componente | Mide / hace |
|---|---|
| DHT22 | Temperatura y humedad de la carpa |
| MQ-135 | Calidad del aire |
| MQ-2 | Humo y gases inflamables |
| HC-SR04 | Nivel del depósito |
| Anemómetro | Velocidad del viento |
| LDR | Luz (detección de corte de luz) |
| Ventilador 5V | Ventilación automática o manual |
| LEDs | Semáforo de estado, evacuación y luz de emergencia |

En la primera iteración (S1) las lecturas se **simulan** y se guardan en JSON. En la segunda (S2) llegan desde un **ESP32** a una base de datos en red.

---

## Tecnologías

- Python 3.12
- Flet para la interfaz gráfica
- Matplotlib para las gráficas
- `json` de la librería estándar para la persistencia
- pytest para las pruebas
- S2: ESP32 (MicroPython), MQTT (`paho-mqtt`), base de datos SQL

## Requisitos

- Python 3.12 o superior
- IDE recomendado: PyCharm o VS Code

## Instalación y arranque

```bash
git clone https://github.com/JP-Aceves/OMERO-HOSPITAL.git
cd OMERO-HOSPITAL
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

La primera vez que se ejecuta, Flet descarga su aplicación de escritorio y tarda un poco.

Tests: `pytest`. Las pruebas usan sus propios datos fijos en `tests/datos/`, no los de `data/`.

### Datos de demostración (OME-77)

La app trae datos ficticios de varios usuarios en varias situaciones. La contraseña de todos es `omero123`.

| Usuario | Rol | Qué ve al entrar |
|---|---|---|
| `jefe` | Jefe de sanidad | Las cinco zonas |
| `carpa` | Responsable de carpa | Z1 Carpa de hospitalización, todo normal |
| `carpa2` | Responsable de carpa | Z4 Carpa de triaje, temperatura en aviso |
| `carpa3` | Responsable de carpa | Z5 Carpa de aislamiento, calidad del aire en crítico y ventilador encendido |
| `logistica` | Técnico de logística | Z2 Zona técnica, humo en crítico con los LEDs de evacuación encendidos y depósito en aviso con su predicción |
| `logistica2` | Técnico de logística | Z3 Exterior del campamento, viento en aviso |
| `admin` | Administrador | Gestión de usuarios y las dos cuentas pendientes |
| `pendiente1`, `pendiente2` | Cuenta pendiente | La pantalla "Cuenta pendiente" |

`data/usuarios.json` y `data/zonas.json` están en el repositorio. Las lecturas y el historial de alertas no se suben a Git: si falta `data/lecturas.json`, `python main.py` crea tres días de histórico (una ronda cada 10 minutos) que terminan en ese momento. Así la predicción del depósito funciona desde el primer momento. El histórico incluye una ola de calor en el triaje, humo en la zona técnica, un corte de luz en la carpa de hospitalización, ráfagas de viento y aire cargado en la carpa de aislamiento, y el depósito se vacía y se rellena varias veces.

Para volver a empezar: `python -m service.datos_demo` rehace zonas, lecturas y alertas y añade los usuarios de demo que falten (los que ya existen no se tocan). Con `--solo-lecturas` solo rehace lecturas y alertas; `--dias` y `--semilla` cambian el histórico. Lo genera `service/datos_demo.py` con el simulador de OME-33 y las situaciones de `EPISODIOS` y `FINAL`.

## Estructura

| Carpeta | Qué va dentro |
|---|---|
| `model/` | Clases del dominio (Usuario, Zona, Sensor, Actuador, Lectura, Nodo, ListaEnlazada) |
| `view/` | Pantallas de Flet. Nunca leen el JSON directamente |
| `controller/` | Reciben eventos de las vistas y coordinan |
| `service/` | Lógica reutilizable (simulador, alertas, estadística) |
| `persistence/` | Lectura y escritura de los JSON |
| `data/` | Ficheros JSON |
| `tests/` | Pruebas con pytest |

Normas de trabajo con Git: ver [CONTRIBUTING.md](CONTRIBUTING.md).

### Contratos del Sprint 3 (OME-59)

Clases y funciones vacías con sus firmas y `raise NotImplementedError("OME-XX")`. Cada uno rellena las suyas sin cambiar las firmas sin avisar.

| Archivo | Qué es | Quién |
|---|---|---|
| `model/usuario.py` · `Pendiente` | Cuenta registrada sin rol | Mariana (OME-61) |
| `controller/registro_controller.py` · `registrar_pendiente()` | Registro sin rol | Mariana (OME-61) |
| `controller/usuarios_controller.py` · `pendientes()`, `aprobar()`, `crear_cuenta()` | El admin aprueba y crea cuentas | Mariana (OME-61) |
| `view/pendiente_view.py` | Pantalla "Cuenta pendiente" | Mariana (OME-61) |
| `model/alerta.py`, `service/alertas.py` | Alertas de aviso y crítico | Medina (OME-60) |
| `controller/dashboard_controller.py` · `alertas()` | Alertas activas, todas o de un usuario | Medina (OME-60) |
| `service/prediccion.py` | Regresión lineal del vaciado del depósito | Ivan (OME-65) |
| `controller/actuadores_controller.py` | Encender y apagar ventilador y LED | Rodas (OME-66) |
| `controller/carpa_controller.py`, `view/dashboard_carpa_view.py` | Dashboard "Mi carpa" | Rodas (OME-62) |
| `controller/tecnico_controller.py`, `view/dashboard_tecnico_view.py` | Dashboard "Recursos" | Ivan (OME-63) |

Si una pantalla falla al construirse, `main.py` enseña el aviso "No se ha podido abrir esta pantalla" dentro del panel lateral y escribe el error en la consola, así la app no se rompe y se puede seguir usando el menú (OME-85).

## Formato de los datos (A-03)

`data/zonas.json`: cada zona con sus sensores y actuadores. `responsable` es el nombre de usuario asignado (o `null`).

```json
[
  {
    "id": "Z1",
    "nombre": "Carpa de hospitalización",
    "tipo": "carpa",
    "responsable": "carpa",
    "sensores": [
      {"id": "S1", "nombre": "DHT22 temperatura", "tipo": "temperatura", "umbral_aviso": 28, "umbral_critico": 32}
    ],
    "actuadores": [
      {"id": "A1", "nombre": "Ventilador", "tipo": "ventilador", "encendido": false}
    ]
  }
]
```

`data/lecturas.json`: lo genera el simulador (`python -m service.simulador --rondas 50`) y no se sube a Git. Cada lectura tiene el mismo formato que enviará el ESP32 en el segundo semestre.

```json
[
  {"zona": "Z1", "sensor": "S1", "tipo": "temperatura", "valor": 31.4, "unidad": "°C", "fecha_hora": "2026-11-10T18:30:00"}
]
```

**Cómo simula (OME-33).** Cada ronda crea una lectura por sensor: el valor parte de la última lectura guardada, se acerca un 20 % a su valor normal (el centro de la zona verde) y suma una variación aleatoria pequeña; un 5 % de las veces da un pico más allá del umbral crítico (hacia abajo en los sensores INVERSO) y en la ronda siguiente vuelve a lo normal. El depósito no tiene picos: solo baja entre 0,5 y 2 puntos por ronda y se rellena al 90-100 % cuando baja del 10 %. Opciones: `--rondas`, `--minutos` (separación entre rondas, 5 por defecto) y `--semilla` (mismos valores en cada ejecución); si ya hay lecturas se añaden detrás, así que para empezar de cero borra `data/lecturas.json`.

**Histórico global (OME-76).** En «Histórico», el jefe de sanidad tiene un selector «Por sensor» / «Vista global». La vista global enseña todas las zonas y todos sus sensores a la vez para el periodo elegido: lecturas totales, cuántas han estado fuera de rango y en crítico, el reparto entre normal, aviso y crítico, y por cada sensor su último valor con su estado, media, máximo, mínimo y una gráfica pequeña con la línea de aviso. El botón de cada sensor lo abre en la vista de detalle con las mismas fechas. Los datos salen de `HistoricoController.consultar_global()`; el resto de roles no ven el selector.

**Lecturas en directo (OME-71).** Con la app abierta y una sesión de jefe, carpa o técnico, `main.py` pide una ronda nueva cada 5 segundos (`INTERVALO_LECTURAS`) y refresca la pantalla abierta: dashboards, alertas, semáforos, actuadores e histórico se actualizan solos. Todas las pantallas comparten el mismo lector y las mismas lecturas en memoria, así ninguna pisa el `lecturas.json` de otra. El LED de evacuación lo sigue apagando a mano el técnico.

**Cómo predice el vaciado del depósito (OME-65).** `service/prediccion.py` ajusta una recta `nivel = a + b · t` por mínimos cuadrados, sin librerías, con `t` en minutos desde la primera lectura y `n` lecturas:

```
b = (n · Σt·y − Σt · Σy) / (n · Σt² − (Σt)²)    pendiente, en % por minuto (negativa si baja)
a = (Σy − b · Σt) / n                            nivel que marca la recta en t = 0
```

El depósito llega a 0 % cuando `a + b · t = 0`, es decir, a los `t = −a / b` minutos de la primera lectura. Ejemplo: 100, 98, 96, 94 y 92 % cada 10 minutos dan `a = 100` y `b = −0,2`, así que se vacía a los 500 minutos. Solo se usan las lecturas desde el último rellenado (una subida de más de 10 puntos entre dos lecturas seguidas): con el histórico entero la gráfica es un diente de sierra y la pendiente sale mucho más pequeña de lo real (con 200 rondas y `--semilla 1`, 0,034 % por minuto con todo el histórico frente a 0,251 % por minuto en el último tramo). Devuelve `None` si en ese tramo hay menos de 5 lecturas o si el nivel no baja (`b ≥ 0`).

**Mapa del campamento (OME-82).** La pantalla «Mapa» dibuja el campamento en perspectiva isométrica: carpas, zona técnica y exterior, cada zona con el color de su estado. Se puede girar, acercar y desplazar, y al pulsar una zona salen sus sensores y actuadores. Cada rol ve el plano entero pero solo el estado y el detalle de sus zonas; el resto sale en gris. El jefe de sanidad puede pulsar «Editar distribución» y arrastrar las zonas: la posición se guarda en `zonas.json` como `"x"` e `"y"` (de 0 a 100). Una zona sin posición ocupa el sitio previsto para su tipo. El dibujo lo calcula `view/mapa_isometrico.py` (geometría sin Flet, con sus pruebas) y `view/mapa_view.py` lo pinta en un `Canvas`; los datos y los permisos salen de `controller/mapa_controller.py`.

**Consultas de lecturas (OME-78).** Antes, `ultima()` y `de_sensor()` recorrían todas las lecturas en cada llamada, y el histórico filtraba las fechas una a una. Ahora `RepositorioLecturas` guarda en memoria, al cargar y al añadir, la última lectura de cada sensor y las lecturas de cada sensor por separado. Además, `entre(sensor, desde, hasta)` busca el periodo con búsqueda binaria sobre las lecturas del sensor, que van ordenadas por fecha (el simulador siempre añade las más nuevas al final). Para la búsqueda binaria hace falta ir directo a la posición del medio, así que cada sensor tiene un índice ordenado; los datos siguen en `ListaEnlazada`. El histórico (OME-70) usa `entre()` y las alertas (OME-60) usan `ultima()`.

Medición con `python -m service.medir_consultas` (media de 200 llamadas, en el entorno de pruebas; en otro ordenador cambian los milisegundos, no la proporción):

| Consulta | 6.480 lecturas (3 días), antes | Después | 64.800 lecturas (30 días), antes | Después |
|---|---|---|---|---|
| `ultima(S6)` | 0,334 ms | 0,0001 ms | 3,299 ms | 0,0001 ms |
| `de_sensor(S6)` | 0,410 ms | 0,0002 ms | 4,415 ms | 0,0002 ms |
| `entre(S6, última hora)` | 0,492 ms | 0,0046 ms | 5,236 ms | 0,0053 ms |

Antes el tiempo crecía con el número de lecturas (10 veces más lecturas, 10 veces más lento); ahora `ultima()` y `de_sensor()` tardan lo mismo con cualquier cantidad y `entre()` solo depende de cuántas lecturas caen en el periodo. Lo que sigue costando es que `anadir()` reescribe el fichero entero en cada ronda.

## Umbrales (fuente: tabla "Umbrales iniciales por sensor" del documento del proyecto)

| `tipo` | Sensor | Unidad | Aviso | Crítico | Malo si | Rango simulado |
|---|---|---|---|---|---|---|
| `temperatura` | DHT22 | °C | 28 | 32 | sube | 15 a 45 |
| `humedad` | DHT22 | % | 60 | 70 | sube | 20 a 95 |
| `calidad_aire` | MQ-135 | % sobre la base | 20 | 50 | sube | 0 a 100 |
| `humo_gas` | MQ-2 | % sobre la base | 20 | 50 | sube | 0 a 100 |
| `viento` | Anemómetro | km/h | 30 | 50 | sube | 0 a 90 |
| `luz` | LDR | % | 40 | 20 | **baja** (`INVERSO`) | 0 a 100 |
| `nivel_deposito` | HC-SR04 | % | 50 | 20 | **baja** (`INVERSO`) | 0 a 100 |

- Los MQ, sin calibrar, no dan ppm exactos: se mide el % por encima del valor base en aire limpio.
- La humedad también es mala por debajo de 30 % (aviso) y 20 % (crítico); ese lado se añade en el Sprint 3 (HU-09).
- Estado de un sensor: si no es inverso, a partir del crítico es crítico y a partir del aviso es aviso; si es inverso, igual hacia abajo. El estado de una zona es el peor de sus sensores.
- Si cambia un umbral, se cambia en el documento del proyecto y aquí, en ningún otro sitio.

Tipos de zona: `carpa`, `zona_tecnica`, `exterior`. Tipos de actuador: `ventilador`, `led_semaforo`, `led_evacuacion`.

## Roadmap S1

- [x] Sprint 0 · Anteproyecto, Product Backlog y mockups
- [x] Sprint 1 · Estructura base y autenticación (`v0.1-sprint1`)
- [x] Sprint 2 · Gestión de datos (CRUD) y simulador de sensores (`v0.2-sprint2`)
- [ ] Sprint 3 · Dashboards, alertas y estadística
- [ ] Sprint 4 · Optimización y entrega final

## Equipo OMERO

| Nombre | GitHub |
|---|---|
| Alejandro Medina | @roca200300 |
| Jose Aceves | @JP-Aceves |
| Alejandro Rodas | @AlejandroRodasSamblasUniversidadEuropea |
| Ivan Sanz | @ivansnzlpz |
| Mariana Mora | |

Docente: Jorge García González

## Licencia

Proyecto académico. Uso educativo.