# Identidad visual de HomeGuard AI

Todo lo de esta carpeta se genera con un solo comando (Windows, con Microsoft Edge o Google Chrome y las fuentes
Bahnschrift, Segoe UI y Cascadia Mono, que ya trae Windows 11):

```bash
.venv/Scripts/python scripts/generar_marca.py                    # todo
.venv/Scripts/python scripts/generar_marca.py --solo tarjetas    # o logo, o banner
```

## Archivos

| Ruta | Qué es |
|---|---|
| `datos.json` | Textos y datos del grupo (editable). Lo valida el script y avisa si algo no encaja. |
| `letras.json` | "HomeGuard AI" trazado a curvas desde Bahnschrift SemiCondensed (700 y 300), para que los SVG no dependan de la fuente instalada. |
| `escudo_facultad.png` | Escudo de la facultad, usado en el banner vertical. |
| `plantillas/` | HTML (Jinja2) de las tarjetas y los banners. |
| `logo/` | Isotipo, logo horizontal y vertical, cada uno en versión `color`, `negativo`, `tinta` y `blanco`, más `favicon.svg`. En `logo/png/` están los PNG transparentes. |
| `tarjetas/` | `tarjeta_<apellido>.pdf` (frente y reverso, 66x106 mm con sangrado de 3 mm y marcas de corte; el frente lleva el logo con la barra de esa persona, su nombre, carrera y grupo, y abajo contactos y el QR), `hoja_impresion_carta.pdf` (2 páginas, doble cara volteando por el lado largo), `vista_conjunto.png` y `png/` (cada cara a corte, 600 ppp). |
| `banner/` | `banner_vertical_80x200cm.pdf` (roll-up, tamaño real; la casa con la geometría exacta del logo y cifras de 108 mm) y `banner_vertical.png`; `banner_horizontal_150x50cm.pdf` (lona 150x50 cm) y `banner_horizontal.png` (3000x1000, portada del README). |

## Cambiar datos

1. Editar `datos.json` (nombres, correo, teléfono, rol, github, orcid de cada integrante; todos los campos opcionales
   están en `null` y la tarjeta solo muestra los que existan).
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

## Notas

- `letras.json` se generó una sola vez con fontTools (instancia de Bahnschrift con wdth 87,5, kerning del GPOS, mayúscula
  normalizada a 1 y bordes ópticos alineados); fontTools no está en `requirements.txt` y ese paso no está en el repo.
- El favicon usa barras de 3 px en columnas enteras, así que queda pegado a la izquierda del cuadrado de 16 px.
