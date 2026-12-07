# Identidad visual de HomeGuard AI

Todo lo de esta carpeta se genera con un solo comando (Windows, con Microsoft Edge o Google Chrome y las fuentes
Bahnschrift, Segoe UI y Cascadia Mono, que ya trae Windows 11):

```bash
.venv/Scripts/python scripts/generar_marca.py                    # todo
.venv/Scripts/python scripts/generar_marca.py --solo tarjetas    # o logo, banner o triptico
```

## Archivos

| Ruta | Qué es |
|---|---|
| `datos.json` | Textos y datos del grupo (editable). Lo valida el script y avisa si algo no encaja. |
| `letras.json` | "HomeGuard AI" trazado a curvas desde Bahnschrift SemiCondensed (700 y 300), para que los SVG no dependan de la fuente instalada. |
| `escudo_facultad.png` | Escudo de la facultad (462x600 px), usado en banners y tarjetas. |
| `facultad/` | Logos institucionales: `iicct_investigacion_completo.jpeg` (1600x602, ícono y texto; se usa en banners y tarjetas), `iicct_investigacion_icono.jpeg` (solo el ícono, sin uso por ahora) y `escudo_ficct_250px.png` (250x325, más chico que `escudo_facultad.png`, por eso no se usa). |
| `plantillas/` | HTML (Jinja2) de las tarjetas y los banners. |
| `logo/` | Isotipo, logo horizontal y vertical, cada uno en versión `color`, `negativo`, `tinta` y `blanco`, más `favicon.svg`. En `logo/png/` están los PNG transparentes. |
| `tarjetas/` | `tarjeta_<apellido>.pdf` (frente y reverso, 66x106 mm con sangrado de 3 mm y marcas de corte; el frente lleva el logo con la barra de esa persona, su nombre, carrera, semestre y grupo, el logo FICCT Investigación y el escudo de la facultad, y abajo registro, contactos y el QR; el reverso no lleva logos para no tocar la geometría de la casa), `hoja_impresion_carta.pdf` (2 páginas, doble cara volteando por el lado largo), `vista_conjunto.png` y `png/` (cada cara a corte, 600 ppp). |
| `triptico/` | `triptico_HomeGuard_AI.pdf` (carta horizontal, 2 páginas: exterior e interior, con marcas de plegado), `triptico_exterior.png` y `triptico_interior.png` (cada cara, 3300x2550 px = 300 ppp, sin marcas). Plantilla: `plantillas/triptico.html.j2`. |
| `banner/` | `banner_vertical_80x200cm.pdf` (roll-up, tamaño real; la casa con la geometría exacta del logo y cifras de 108 mm) y `banner_vertical.png`; `banner_horizontal_150x50cm.pdf` (lona 150x50 cm) y `banner_horizontal.png` (3000x1000, portada del README). |

## Tríptico: imprimir y plegar

Hoja carta (215,9 x 279,4 mm) en horizontal, tríptico en C. Los paneles miden 96,47 mm, salvo el de la solapa, que mide
86,47 mm (10 mm menos) para que al cerrar no choque con el panel central; así (279,4 + 10) / 3 = 96,47. Del lado
exterior van, de izquierda a derecha, portada, contraportada (equipo, datos académicos y QR) y el exterior de la
solapa (qué es); del lado interior, la solapa (qué detecta), el panel central (cómo funciona) y el derecho (lo técnico).
Los pliegues exteriores caen en x = 96,47 y 192,93 mm; los interiores, en x = 86,47 y 182,93 mm (el interior es el
exterior espejado).

1. Imprimir `triptico_HomeGuard_AI.pdf` a tamaño real (100 %, sin "ajustar a la página"), a doble cara y volteando
   por el lado corto. La página 1 es el exterior y la 2, el interior. Si al probar el reverso sale de cabeza, cambiar a
   volteo por el lado largo. Conviene una prueba en borrador antes del papel bueno.
2. Hay un marco blanco de 5 mm alrededor del esmalte (las impresoras caseras no imprimen al borde) y todo el texto queda
   a 10 mm del borde de la hoja y a 8 mm de los pliegues. Las marcas de plegado son dos rayitas de 2,5 mm arriba y
   abajo, solo en el PDF (los PNG no las llevan).
3. Plegar primero la solapa (el panel angosto del interior) hacia adentro, sobre el panel central, y después la
   portada por encima: la portada queda al frente, la contraportada atrás, y al abrir la portada se ve el panel
   "qué es" y, a la derecha, "lo técnico".

Cifras del tríptico y su fuente (no hay medición hecha en la feria):

- 80× y 1,5 ms contra 117,1 ms por frame: `docs/benchmark.csv`, medianas de las variantes D (bits vectorizados con
  ROI) y A (bucle Python píxel a píxel), capa 1 de fuego, frame de 640x480, laptop de desarrollo; se calcula al generar.
  Es contra el bucle Python: OpenCV con ROI (B2) es más rápido que D (`docs/BENCHMARK.md`).
- "Menos de 2 s": requisito del proyecto (`CLAUDE.md`, `docs/PRUEBAS.md` sección 4).
- "Entre 4 y 18 ms hasta el panel": `docs/PRUEBAS.md` sección 4, medida en `--demo` con panel y servidor en la misma
  máquina y sin Telegram; el texto dice que falta medirla con eventos reales.
- "2 segundos" de la puerta, "una a tres cámaras", operaciones AND, OR, XOR y desplazamientos: `docs/BITWISE.md` y
  `config.yaml`. No se citan precisión ni exhaustividad (los videos de prueba son de internet o sintéticos; en caídas
  solo salen 11 de 12 repitiendo la última pose), ni la Fase 7 (SIMD en C, sin compilar).

## Cambiar datos

1. Editar `datos.json` (nombres, semestre, registro, correo, teléfono, rol, github, orcid de cada integrante; los
   campos opcionales pueden ir en `null` y la tarjeta solo muestra los que existan; `registro` son 9 dígitos y el
   grupo es `proyecto.grupo`, hoy "Grupo 13").
2. Poner `"enlace": null` quita el código QR de todas las piezas.
3. Regenerar con el comando de arriba.

Cada integrante tiene una barra de la casa (y por eso un bit): se asignó por orden alfabético, no por rol.
**Pendiente:** completar el ORCID de Álvaro Azurduy (`orcid` en `datos.json`, hoy `null`). En el informe aparece con 12 dígitos
y deben ser 16 (`0000-0000-0000-000X`); mientras tanto su tarjeta sale sin esa línea. Las cuatro
anomalías deben repartirse sin repetir. La frase de velocidad del banner sale de `docs/benchmark.csv`
(variantes D y A): al volver a medir el benchmark conviene regenerar el banner.

## La idea del logo

La casa son los cuatro bits bajos del byte de estado (`homeguard/reglas/estado.py`): cuatro barras, de izquierda a
derecha bit 3 puerta, bit 2 caída, bit 1 fuego, bit 0 intrusión (el orden en que se escribe un binario), recortadas por
un techo a dos aguas. Cada barra es una lámpara del anunciador del panel: apagada es oscura y encendida es roja.
Los viewBox de los logos están recortados arriba al punto más alto del dibujo (el redondeo baja el vértice 0,23 u).
El logo principal muestra `0b0001`; en las tarjetas cada persona enciende su barra, y los cuatro reversos puestos en
fila arman la casa a escala real.

## Paleta

Es la misma del panel web (`homeguard/web/static/css/estilo.css`).

| Nombre | Hex | Uso |
|---|---|---|
| Esmalte | `#dfe4dc` | Fondo dominante |
| Esmalte claro | `#f3f6f1` | Superficies |
| Esmalte 2 | `#cfd6cc` | Bordes suaves |
| Tinta | `#1d2321` | Texto y versión monocroma |
| Tinta suave | `#56605b` | Texto secundario |
| Marco | `#2b3330` | Barra apagada sobre esmalte, bandas oscuras |
| Rojo | `#e5281c` | Solo la barra encendida |
| Blanco | `#ffffff` | Texto sobre rojo |

## Tipografías

- Señal (nombre, títulos, lemas): Bahnschrift. Nombre del logo en SemiCondensed; nombres de anomalía en Condensed.
- Texto: Segoe UI.
- Datos (binarios, ORCID, contacto): Cascadia Mono.

## Reglas de uso

1. El rojo es solo de la barra encendida; no se usa en ningún otro elemento.
2. Aire mínimo alrededor del logo: el ancho de una barra.
3. No estirar, girar ni recolorear el logo; para fondos oscuros usar la versión `negativo` (o `blanco` en monocromo).
4. Sobre una sola tinta (sellos, fotocopias) usar `tinta` o `blanco`: la barra encendida se reconoce por su contorno.
5. Los logos institucionales van siempre debajo de HomeGuard AI en jerarquía (franja o pie, con aire) y solo sobre
   esmalte o esmalte claro: el JPEG de FICCT Investigación trae fondo blanco y se funde con `mix-blend-mode: multiply`
   (clase `sobre-esmalte`); sobre la banda oscura se vería una caja blanca. No se recolorean ni se estiran.
6. Resolución de los logos: el escudo (462x600 px) llega a 150 ppp con 78x101 mm y a 300 ppp con 39x51 mm; el
   FICCT Investigación (1600x602 px), a 150 ppp con 271 mm de ancho. En el banner vertical el escudo mide unos
   85x110 mm (≈ 138 ppp) y el logo completo 292 mm (≈ 139 ppp); en el horizontal, 69x90 mm (≈ 167 ppp) y 279 mm de ancho (≈ 146 ppp). Para un banner más grande hay que pedir los
   originales de mayor resolución a la facultad.

## Notas

- `letras.json` se generó una sola vez con fontTools (instancia de Bahnschrift con wdth 87,5, kerning del GPOS, mayúscula
  normalizada a 1 y bordes ópticos alineados); fontTools no está en `requirements.txt` y ese paso no está en el repo.
- El favicon usa barras de 3 px en columnas enteras, así que queda pegado a la izquierda del cuadrado de 16 px.
