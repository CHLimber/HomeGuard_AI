"""Genera la identidad visual de HomeGuard AI: logo, banners y tarjetas de presentación.

La casa del logo son los cuatro bits bajos del byte de estado (reglas/estado.py): cuatro barras, una por
anomalía, que son lámparas de un anunciador. Apagada = oscura, encendida = roja.

Uso:
    python scripts/generar_marca.py                  todo
    python scripts/generar_marca.py --solo logo      o banner, tarjetas o triptico

Entradas: docs/marca/datos.json (editable), docs/marca/letras.json (letras trazadas, ver README),
docs/marca/escudo_facultad.png, docs/marca/facultad/ (logos institucionales) y las plantillas de docs/marca/plantillas/.
Salida: docs/marca/logo/ (SVG y png/), docs/marca/banner/, docs/marca/tarjetas/ y docs/marca/triptico/ (PDF y PNG).
Requiere Windows (Bahnschrift, Segoe UI, Cascadia Mono) con Microsoft Edge o Google Chrome.
"""
from __future__ import annotations

import argparse
import csv
import itertools
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup
from pydantic import BaseModel, ConfigDict, Field, model_validator

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from homeguard.logs import consola_utf8  # noqa: E402
from homeguard.reglas.estado import BIT_POR_TIPO, MASCARA_POR_TIPO, esta_activo  # noqa: E402

MARCA = RAIZ / "docs" / "marca"
RUTA_DATOS = MARCA / "datos.json"
RUTA_LETRAS = MARCA / "letras.json"
RUTA_ESCUDO = MARCA / "escudo_facultad.png"
RUTA_LOGO_IICCT = MARCA / "facultad" / "iicct_investigacion_completo.jpeg"
RUTA_BENCHMARK = RAIZ / "docs" / "benchmark.csv"
NAVEGADORES = (
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
)

# Mismos tokens que homeguard/web/static/css/estilo.css
ESMALTE = "#dfe4dc"
TINTA = "#1d2321"
TINTA_SUAVE = "#56605b"
MARCO = "#2b3330"
ROJO = "#e5281c"
BLANCO = "#ffffff"

PX_POR_MM = 96 / 25.4
MAX_PIXELES_CAPTURA = 30_000_000
HOJA_CARTA = (215.9, 279.4)

# Estado del logo: solo la última barra encendida (bit 0)
ESTADO_LOGO = MASCARA_POR_TIPO["intrusion"]

# Geometría del isotipo, en unidades u con y hacia abajo
BASE = 12.7
RADIO = 0.3
ANCHO_CASA = 15
X_BARRAS = ((0, 3), (4, 7), (8, 11), (12, 15))
# De la barra izquierda (bit 3) a la derecha (bit 0): el orden en que se escribe un binario
TIPOS = sorted(BIT_POR_TIPO, key=BIT_POR_TIPO.get, reverse=True)
ALERO = 8.5

# Reverso de la tarjeta: u = 12.5 mm, así que cuatro reversos en fila arman la casa a escala real
U_TARJETA = 12.5
MARGEN_BARRA_TARJETA = 6.25
ORIGEN_Y_TARJETA = 13.75
BASE_BARRA_TARJETA_MM = 120
# Cifras de Bahnschrift 700 en em, medidas sobre una captura a 1000 px con line-height 1 (measureText del canvas
# redondea a 1/64 em y se pasa unos mm en un cuerpo de 250 mm): borde izquierdo de tinta, ancho de tinta del "0",
# línea base y alto de la cifra plana
CIFRA_IZQUIERDA = {"0": 0.063, "1": 0.034}
ANCHO_CERO = 0.425
LINEA_BASE_CIFRA = 0.794
ALTO_CIFRA = 0.710

TARJETA_ANCHO, TARJETA_ALTO, SANGRADO = 50, 90, 3
# Los fondos de tarjetas pegadas se solapan un poco para que el rasterizador no deje una línea clara en la unión
SOLAPE = 0.2


@dataclass(frozen=True)
class Colores:
    apagada: str
    encendida: str
    letras: str
    contorno: bool = False


COLORES = {
    "color": Colores(MARCO, ROJO, TINTA),
    "negativo": Colores(ESMALTE, ROJO, ESMALTE),
    "tinta": Colores(TINTA, TINTA, TINTA, contorno=True),
    "blanco": Colores(BLANCO, BLANCO, BLANCO, contorno=True),
}
ANCHO_PNG_LOGO = {"isotipo": 1200, "horizontal": 2400, "vertical": 1500}


class Modelo(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Proyecto(Modelo):
    nombre: str
    lema: str
    descripcion: str
    enlace: str | None = None
    universidad: str
    facultad: str
    carrera: str
    materia: str
    grupo: str
    docente: str
    lugar: str


class Anomalia(Modelo):
    nombre: str
    detalle: str


class Integrante(Modelo):
    nombres: str
    apellidos: str
    anomalia: str
    orcid: str | None = Field(None, pattern=r"^\d{4}-\d{4}-\d{4}-\d{3}[\dX]$")
    rol: str | None = None
    correo: str | None = None
    telefono: str | None = None
    github: str | None = None
    semestre: str | None = None
    registro: str | None = Field(None, pattern=r"^\d{9}$")

    @property
    def apellido_archivo(self) -> str:
        primero = self.apellidos.split()[0]
        return unicodedata.normalize("NFD", primero).encode("ascii", "ignore").decode().lower()

    @property
    def contactos(self) -> list[str]:
        datos = [self.telefono, self.correo, self.github, f"Reg. {self.registro}" if self.registro else None,
                 f"ORCID {self.orcid}" if self.orcid else None]
        return [d for d in datos if d]


class Datos(Modelo):
    proyecto: Proyecto
    anomalias: dict[str, Anomalia]
    integrantes: list[Integrante]

    @model_validator(mode="after")
    def _coherencia(self) -> Datos:
        if set(self.anomalias) != set(BIT_POR_TIPO):
            raise ValueError(f"anomalias debe tener exactamente {sorted(BIT_POR_TIPO)}")
        asignadas = [i.anomalia for i in self.integrantes]
        if sorted(asignadas) != sorted(BIT_POR_TIPO):
            raise ValueError("cada integrante necesita una anomalía distinta: " + ", ".join(sorted(BIT_POR_TIPO)))
        return self


class Letras(Modelo):
    negrita: str
    fina: str
    ancho: float
    ascenso: float
    descenso: float


@dataclass(frozen=True)
class Sangrado:
    arriba: float = 0
    derecha: float = 0
    abajo: float = 0
    izquierda: float = 0


def numero(valor: float, decimales: int = 4) -> str:
    return f"{round(valor, decimales) + 0.0:.{decimales}f}"


def poligono_redondeado(puntos: list[tuple[float, float]], radio: float) -> str:
    """Polígono en sentido horario (y hacia abajo) con arcos de radio fijo en cada vértice."""
    if radio == 0:
        return "M" + "L".join(f"{numero(x)} {numero(y)}" for x, y in puntos) + "Z"
    tramos = []
    for i, (px, py) in enumerate(puntos):
        ax, ay = puntos[i - 1]
        bx, by = puntos[(i + 1) % len(puntos)]
        la, lb = math.hypot(ax - px, ay - py), math.hypot(bx - px, by - py)
        ua, ub = ((ax - px) / la, (ay - py) / la), ((bx - px) / lb, (by - py) / lb)
        tangente = radio / math.tan(math.acos(ua[0] * ub[0] + ua[1] * ub[1]) / 2)
        tramos.append(((px + ua[0] * tangente, py + ua[1] * tangente), (px + ub[0] * tangente, py + ub[1] * tangente)))
    r = numero(radio)
    d = "M{} {}".format(*map(numero, tramos[0][1]))
    for (ex, ey), (sx, sy) in tramos[1:] + tramos[:1]:
        d += f"L{numero(ex)} {numero(ey)}A{r} {r} 0 0 1 {numero(sx)} {numero(sy)}"
    return d + "Z"


def y_superior(x: float) -> float:
    return 0.6 * abs(x - 7.5) - 0.3


def techo_casa(radio: float = RADIO) -> float:
    """Punto más alto del dibujo: el redondeo baja el vértice (7, 0) de las barras centrales."""
    vertice = np.array([7.0, 0.0])
    ua = np.array([4.0, y_superior(4)]) - vertice
    ub = np.array([7.0, BASE]) - vertice
    ua, ub = ua / np.linalg.norm(ua), ub / np.linalg.norm(ub)
    bisectriz = (ua + ub) / np.linalg.norm(ua + ub)
    centro = vertice + bisectriz * radio / math.sin(math.acos(ua @ ub) / 2)
    return float(centro[1] - radio)


def trazado_barra(indice: int, base: float = BASE, radio: float = RADIO) -> str:
    x0, x1 = X_BARRAS[indice]
    return poligono_redondeado([(x0, base), (x0, y_superior(x0)), (x1, y_superior(x1)), (x1, base)], radio)


def casa(estado: int, colores: Colores, extra_base: float = 0, radio: float = RADIO, prefijo: str = "b") -> str:
    """Las cuatro barras de la casa. Con `extra_base` las barras se alargan hacia abajo (sangran)."""
    barras = []
    for i, tipo in enumerate(TIPOS):
        d = trazado_barra(i, BASE + extra_base, radio)
        if not esta_activo(estado, tipo):
            barras.append(f'<path d="{d}" fill="{colores.apagada}"/>')
        elif not colores.contorno:
            barras.append(f'<path d="{d}" fill="{colores.encendida}"/>')
        else:
            # Contorno interior: el trazo se recorta a la forma, así que solo cuenta su mitad de adentro
            id_recorte = f"{prefijo}{i}"
            barras.append(f'<clipPath id="{id_recorte}"><path d="{d}"/></clipPath>'
                          f'<path d="{d}" fill="none" stroke="{colores.encendida}" stroke-width="0.7" '
                          f'clip-path="url(#{id_recorte})"/>')
    return "".join(barras)


def letras_trazadas(letras: Letras, color: str, x: float, y_base: float, escala: float) -> str:
    return (f'<g fill="{color}" transform="translate({numero(x)} {numero(y_base)}) scale({numero(escala, 6)})">'
            f'<path d="{letras.negrita}"/><path d="{letras.fina}"/></g>')


@dataclass(frozen=True)
class Logo:
    """`alto` se mide desde `arriba`, el punto más alto del dibujo, para que el viewBox no deje una franja vacía."""
    contenido: str
    ancho: float
    alto: float
    arriba: float = 0

    @property
    def viewbox(self) -> str:
        return f"0 {numero(self.arriba)} {numero(self.ancho)} {numero(self.alto)}"

    def svg(self) -> str:
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{self.viewbox}" role="img" '
                f'aria-label="HomeGuard AI"><title>HomeGuard AI</title>{self.contenido}</svg>')


def construir_logo(forma: str, version: str, letras: Letras, estado: int = ESTADO_LOGO) -> Logo:
    colores = COLORES[version]
    isotipo = casa(estado, colores)
    arriba = techo_casa()
    if forma == "isotipo":
        return Logo(isotipo, ANCHO_CASA, BASE - arriba, arriba)
    if forma == "horizontal":
        x = ANCHO_CASA + 2.5
        texto = letras_trazadas(letras, colores.letras, x, BASE, ALERO)
        return Logo(isotipo + texto, x + letras.ancho * ALERO, BASE + letras.descenso * ALERO - arriba, arriba)
    escala = ANCHO_CASA / letras.ancho
    y_base = BASE + 1 + letras.ascenso * escala
    texto = letras_trazadas(letras, colores.letras, 0, y_base, escala)
    return Logo(isotipo + texto, ANCHO_CASA, y_base + letras.descenso * escala - arriba, arriba)


def svg_favicon() -> str:
    # Barras de 3 px en columnas enteras y base en fila entera; el 0,3 px que sobra va arriba
    cuerpo = casa(ESTADO_LOGO, COLORES["color"], radio=0)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" role="img" aria-label="HomeGuard AI">'
            f'<title>HomeGuard AI</title><g transform="translate(0 {numero(14 - BASE)})">{cuerpo}</g></svg>')


def matriz_qr(texto: str) -> np.ndarray:
    parametros = cv2.QRCodeEncoder_Params()
    parametros.correction_level = cv2.QRCodeEncoder_CORRECT_LEVEL_M
    imagen = cv2.QRCodeEncoder.create(parametros).encode(texto)
    oscuros = np.argwhere(imagen == 0)
    (y0, x0), (y1, x1) = oscuros.min(axis=0), oscuros.max(axis=0)
    return imagen[y0:y1 + 1, x0:x1 + 1] == 0


def svg_qr(texto: str) -> Markup:
    """QR vectorial en tinta, sin margen: el esmalte que lo rodea hace de zona de silencio."""
    matriz = matriz_qr(texto)
    trazos = []
    for y, fila in enumerate(matriz):
        x = 0
        for oscuro, grupo in itertools.groupby(fila):
            largo = len(list(grupo))
            if oscuro:
                trazos.append(f"M{x} {y}h{largo}v1h-{largo}z")
            x += largo
    n = matriz.shape[0]
    return Markup(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" shape-rendering="crispEdges">'
                  f'<path d="{"".join(trazos)}" fill="{TINTA}"/></svg>')


def buscar_navegador() -> Path:
    for ruta in NAVEGADORES:
        if ruta.exists():
            return ruta
    raise SystemExit("No se encontró Microsoft Edge ni Google Chrome (hacen falta para dibujar PDF y PNG).")


def reducir(imagen: np.ndarray, ancho: int, alto: int) -> np.ndarray:
    """INTER_AREA conservando el alfa: se promedia con el color premultiplicado."""
    if imagen.shape[2] == 3:
        return cv2.resize(imagen, (ancho, alto), interpolation=cv2.INTER_AREA)
    f = imagen.astype(np.float32)
    f[..., :3] *= f[..., 3:4] / 255
    f = cv2.resize(f, (ancho, alto), interpolation=cv2.INTER_AREA)
    alfa = f[..., 3:4] / 255
    f[..., :3] = np.divide(f[..., :3], alfa, out=np.zeros_like(f[..., :3]), where=alfa > 0)
    return np.clip(np.rint(f), 0, 255).astype(np.uint8)


class Navegador:
    """Dibuja HTML a PDF o PNG con Edge/Chrome sin ventana, con un perfil temporal propio."""

    def __init__(self, tmp: Path) -> None:
        self.exe = buscar_navegador()
        self.tmp = tmp
        self.contador = itertools.count()

    def _correr(self, html: str, argumentos: list[str], salida: Path) -> None:
        pagina = self.tmp / f"pagina{next(self.contador)}.html"
        pagina.write_text(html, encoding="utf-8")
        salida.parent.mkdir(parents=True, exist_ok=True)
        salida.unlink(missing_ok=True)
        with tempfile.TemporaryDirectory(dir=self.tmp, ignore_cleanup_errors=True) as perfil:
            subprocess.run([str(self.exe), "--headless=new", "--disable-gpu", "--no-first-run",
                            f"--user-data-dir={perfil}", *argumentos, pagina.as_uri()],
                           check=True, capture_output=True, timeout=300)
        if not salida.exists():
            raise RuntimeError(f"El navegador no generó {salida}")

    def pdf(self, html: str, salida: Path) -> None:
        self._correr(html, [f"--print-to-pdf={salida}", "--no-pdf-header-footer"], salida)

    def captura(self, html: str, salida: Path, ancho: int, alto: int, densidad: float) -> None:
        self._correr(html, [f"--screenshot={salida}", f"--window-size={ancho},{alto}",
                            f"--force-device-scale-factor={densidad}", "--hide-scrollbars",
                            "--default-background-color=00000000"], salida)


class Generador:
    def __init__(self, datos: Datos, letras: Letras, navegador: Navegador) -> None:
        self.datos = datos
        self.p = datos.proyecto
        self.letras = letras
        self.nav = navegador
        self.env = Environment(loader=FileSystemLoader(MARCA / "plantillas"),
                               autoescape=select_autoescape(enabled_extensions=("j2",)))
        self.env.globals.update(escudo_url=RUTA_ESCUDO.as_uri(), iicct_url=RUTA_LOGO_IICCT.as_uri())
        fuentes = Path(os.environ["WINDIR"]) / "Fonts"
        self.fuente_senal = (fuentes / "bahnschrift.ttf").as_uri()

    def html(self, plantilla: str, ancho_mm: float, alto_mm: float, fondo: str = "transparent",
             png: bool = False, n_paginas: int = 1, **contexto: object) -> str:
        return self.env.get_template(plantilla).render(
            pagina_ancho=ancho_mm, pagina_alto=alto_mm, fondo_pagina=fondo, png=png, n_paginas=n_paginas,
            fuente_senal=self.fuente_senal, **contexto)

    def pdf(self, plantilla: str, ancho_mm: float, alto_mm: float, salida: Path, **contexto: object) -> None:
        self.nav.pdf(self.html(plantilla, ancho_mm, alto_mm, **contexto), salida)

    def png(self, plantilla: str, ancho_mm: float, alto_mm: float, ancho_px: int, salida: Path, **contexto: object) -> None:
        """Dibuja a más del doble de tamaño y reduce con INTER_AREA.

        Se usa la densidad de pantalla del navegador y no un zoom o transform: así el diseño en mm no se redondea.
        La ventana nunca baja de 500 px porque el headless nuevo recorta o agranda las más chicas.
        """
        pagina_ancho, pagina_alto = ancho_mm * PX_POR_MM, alto_mm * PX_POR_MM
        alto_px = round(ancho_px * alto_mm / ancho_mm)
        ventana = (max(500, math.ceil(pagina_ancho)), max(500, math.ceil(pagina_alto)))
        ss = max(2, math.ceil(1000 / ancho_px))
        while ss > 1 and ventana[0] * ventana[1] * (ancho_px * ss / pagina_ancho) ** 2 > MAX_PIXELES_CAPTURA:
            ss -= 1
        densidad = ancho_px * ss / pagina_ancho
        bruto = self.nav.tmp / "captura.png"
        self.nav.captura(self.html(plantilla, ancho_mm, alto_mm, png=True, **contexto), bruto, *ventana, densidad)
        imagen = cv2.imread(str(bruto), cv2.IMREAD_UNCHANGED)
        ancho_bruto, alto_bruto = ancho_px * ss, round(pagina_alto * densidad)
        if imagen.shape[0] < alto_bruto or imagen.shape[1] < ancho_bruto:
            raise RuntimeError(f"Captura de {imagen.shape[1]}x{imagen.shape[0]}, se esperaba al menos {ancho_bruto}x{alto_bruto}")
        salida.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(salida), reducir(imagen[:alto_bruto, :ancho_bruto], ancho_px, alto_px))

    def logo(self) -> None:
        carpeta = MARCA / "logo"
        carpeta.mkdir(parents=True, exist_ok=True)
        figuras: list[tuple[str, str, Logo]] = []
        for forma in ANCHO_PNG_LOGO:
            for version in COLORES:
                figuras.append((f"{forma}_{version}", forma, construir_logo(forma, version, self.letras)))
        archivos = {nombre: logo.svg() for nombre, _, logo in figuras}
        archivos["favicon"] = svg_favicon()
        for nombre, svg in archivos.items():
            (carpeta / f"{nombre}.svg").write_text(svg, encoding="utf-8")
            print(f"  {nombre}.svg")
        for nombre, forma, logo in figuras:
            self.png_svg(carpeta / f"{nombre}.svg", logo.ancho, logo.alto, ANCHO_PNG_LOGO[forma], carpeta / "png" / f"{nombre}.png")
        for lado in (16, 32, 180, 512):
            self.png_svg(carpeta / "favicon.svg", 16, 16, lado, carpeta / "png" / f"favicon_{lado}.png")

    def png_svg(self, svg: Path, ancho: float, alto: float, ancho_px: int, salida: Path) -> None:
        # 1 u = 20 mm de página: una página de 15 mm sería de 57 px y obligaría a una densidad de pantalla enorme
        self.png("logo.html.j2", ancho * 20, alto * 20, ancho_px, salida, svg_url=svg.resolve().as_uri())
        print(f"  png/{salida.name}")

    def cara_frente(self, integrante: Integrante, sangrado: Sangrado, recortar: bool = False) -> Markup:
        logo = construir_logo("vertical", "color", self.letras, MASCARA_POR_TIPO[integrante.anomalia])
        enlace = self.p.enlace
        return Markup(self.env.get_template("cara_frente.html.j2").render(
            p=integrante, carrera=self.p.carrera, grupo=self.p.grupo, contactos=integrante.contactos,
            descripcion=self.p.descripcion.replace(" %", " %"),
            logo=Markup(f'<svg viewBox="{logo.viewbox}" width="100%" height="100%">{logo.contenido}</svg>'),
            logo_alto=numero(20 * logo.alto / logo.ancho),
            qr=svg_qr(enlace) if enlace else None, enlace_lineas=lineas_enlace(enlace) if enlace else [],
            sangrado=sangrado, recortar=recortar))

    def cara_reverso(self, integrante: Integrante, sangrado: Sangrado, recortar: bool = False) -> Markup:
        tipo = integrante.anomalia
        bit = BIT_POR_TIPO[tipo]
        indice = TIPOS.index(tipo)
        base = (BASE_BARRA_TARJETA_MM - ORIGEN_Y_TARJETA) / U_TARJETA
        x0 = X_BARRAS[indice][0]
        barra = (f'<path d="{trazado_barra(indice, base)}" fill="{ROJO}" transform="translate('
                 f'{numero(MARGEN_BARRA_TARJETA - x0 * U_TARJETA)} {ORIGEN_Y_TARJETA}) scale({U_TARJETA})"/>')
        anomalia = self.datos.anomalias[tipo]
        return Markup(self.env.get_template("cara_reverso.html.j2").render(
            barra=Markup(barra), binario=f"0b{MASCARA_POR_TIPO[tipo]:04b}", bit=bit,
            anomalia=anomalia.nombre, detalle=anomalia.detalle, sangrado=sangrado, recortar=recortar))

    def tarjetas(self) -> None:
        carpeta = MARCA / "tarjetas"
        ints = self.datos.integrantes
        marcas_tarjeta = marcas([8, 58], [8, 98], (8, 8, 58, 98))
        sangre = Sangrado(SANGRADO, SANGRADO, SANGRADO, SANGRADO)
        for i in ints:
            caras = [self.cara_frente(i, sangre), self.cara_reverso(i, sangre)]
            salida = carpeta / f"tarjeta_{i.apellido_archivo}.pdf"
            self.pdf("tarjeta.html.j2", 66, 106, salida, n_paginas=2, caras=caras, marcas=marcas_tarjeta)
            print(f"  {salida.name}")
            for lado, cara in (("frente", self.cara_frente(i, Sangrado(), True)), ("reverso", self.cara_reverso(i, Sangrado(), True))):
                destino = carpeta / "png" / f"{i.apellido_archivo}_{lado}.png"
                self.png("cara_sola.html.j2", TARJETA_ANCHO, TARJETA_ALTO, 1181, destino, cara=cara)
                print(f"  png/{destino.name}")

        ancho_bloque, alto_bloque, separacion_filas = 4 * TARJETA_ANCHO, 2 * TARJETA_ALTO + 10, 10
        x0 = (HOJA_CARTA[0] - ancho_bloque) / 2
        y0 = (HOJA_CARTA[1] - alto_bloque) / 2
        filas = [y0, y0 + TARJETA_ALTO + separacion_filas]
        marcas_hoja = marcas([x0 + TARJETA_ANCHO * k for k in range(5)],
                             [filas[0], filas[0] + TARJETA_ALTO, filas[1], filas[1] + TARJETA_ALTO],
                             (x0, y0, x0 + ancho_bloque, y0 + alto_bloque))
        paginas = []
        for cara_de, orden in ((self.cara_frente, ints), (self.cara_reverso, ints[::-1])):
            pagina = []
            for y in filas:
                for columna, i in enumerate(orden):
                    borde = Sangrado(SANGRADO, SANGRADO if columna == 3 else SOLAPE, SANGRADO, SANGRADO if columna == 0 else SOLAPE)
                    pagina.append({"x": x0 + columna * TARJETA_ANCHO, "y": y, "cara": cara_de(i, borde)})
            paginas.append(pagina)
        self.pdf("hoja_carta.html.j2", *HOJA_CARTA, carpeta / "hoja_impresion_carta.pdf", n_paginas=2, paginas=paginas, marcas=marcas_hoja)
        print("  hoja_impresion_carta.pdf")

        margen, entre = 12, 8
        ancho = 2 * margen + 4 * TARJETA_ANCHO + 3 * entre
        y_reversos = margen + TARJETA_ALTO + 14
        caras = [{"x": margen + j * (TARJETA_ANCHO + entre), "y": margen, "cara": self.cara_frente(i, Sangrado(), True)}
                 for j, i in enumerate(ints)]
        caras += [{"x": (ancho - ancho_bloque) / 2 + j * TARJETA_ANCHO, "y": y_reversos, "cara": self.cara_reverso(i, Sangrado(), True)}
                  for j, i in enumerate(ints)]
        self.png("vista_conjunto.html.j2", ancho, y_reversos + TARJETA_ALTO + margen, 2400, carpeta / "vista_conjunto.png",
                 caras=caras, fondo=MARCO)
        print("  vista_conjunto.png")

    def triptico(self) -> None:
        carpeta = MARCA / "triptico"
        p = self.p
        enlace = p.enlace
        u = 78 / ANCHO_CASA
        a_ms, d_ms = medianas_benchmark()
        integrantes = [{"nombre": f"{i.nombres} {i.apellidos}", "anomalia": self.datos.anomalias[i.anomalia].nombre,
                        "contactos": [c for c in (i.telefono, i.correo, i.github) if c], "mini": self.isotipo_encendido(i.anomalia)}
                       for i in self.datos.integrantes]
        anomalias = [{"bit": BIT_POR_TIPO[t], "binario": f"0b{MASCARA_POR_TIPO[t]:04b}", "nombre": self.datos.anomalias[t].nombre,
                      "detalle": self.datos.anomalias[t].detalle, "como": COMO_DETECTA[t], "mini": self.isotipo_encendido(t)} for t in TIPOS]
        contexto = {
            "p": p, "integrantes": integrantes, "anomalias": anomalias, "semestre": self.datos.integrantes[0].semestre,
            "casa": self.contexto_casa_banner(u, 3, 0, 8, 0.2), "letras": self.letras_para_banner(),
            "titulo_pasos": TITULO_PASOS, "pasos": PASOS_TRIPTICO, "tecnologias": TECNOLOGIAS,
            "veces": f"{a_ms / d_ms:.0f}", "a_ms": coma_decimal(a_ms), "d_ms": coma_decimal(d_ms),
            "qr": svg_qr(enlace) if enlace else None, "enlace_lineas": lineas_enlace(enlace) if enlace else [],
            "margen_impresion": MARGEN_IMPRESION,
        }
        y0 = 11.5
        pliegues = {nombre: list(itertools.accumulate(anchos[:-1])) for nombre, anchos in ANCHOS_TRIPTICO.items()}
        caras_pdf = [{"nombre": nombre, "anchos": anchos,
                      "marcas": marcas(pliegues[nombre], [], (0, y0, 0, TRIPTICO_ALTO - y0), 3, 2.5)}
                     for nombre, anchos in ANCHOS_TRIPTICO.items()]
        self.pdf("triptico.html.j2", TRIPTICO_ANCHO, TRIPTICO_ALTO, carpeta / "triptico_HomeGuard_AI.pdf", n_paginas=2,
                 caras=caras_pdf, **contexto)
        print("  triptico_HomeGuard_AI.pdf")
        for cara in caras_pdf:
            destino = carpeta / f"triptico_{cara['nombre']}.png"
            self.png("triptico.html.j2", TRIPTICO_ANCHO, TRIPTICO_ALTO, 3300, destino, caras=[cara | {"marcas": None}], **contexto)
            print(f"  {destino.name}")

    def isotipo_encendido(self, tipo: str) -> Markup:
        return Markup(construir_logo("isotipo", "color", self.letras, MASCARA_POR_TIPO[tipo]).svg())

    def contexto_casa_banner(self, u: float, extra_base: float, y_casa: float, tinta_cifra: float, sangria_texto: float) -> dict[str, object]:
        colores = COLORES["color"]
        barras = [{"bit": BIT_POR_TIPO[t], "encendida": esta_activo(ESTADO_LOGO, t),
                   "cifra": cifra("1" if esta_activo(ESTADO_LOGO, t) else "0", tinta_cifra, sangria_texto),
                   "nombre": self.datos.anomalias[t].nombre, "detalle": self.datos.anomalias[t].detalle} for t in TIPOS]
        return {"u": u, "p": self.p, "y_casa": y_casa, "barras": barras, "alto_casa": BASE + extra_base,
                "casa": Markup(casa(ESTADO_LOGO, colores, extra_base))}

    def letras_para_banner(self) -> dict[str, object]:
        alto = self.letras.ascenso + self.letras.descenso
        svg = letras_trazadas(self.letras, TINTA, 0, self.letras.ascenso, 1)
        return {"ancho": self.letras.ancho, "alto": alto, "svg": Markup(svg)}

    def banner(self) -> None:
        carpeta = MARCA / "banner"
        p = self.p
        u = 680 / ANCHO_CASA
        contexto = self.contexto_casa_banner(u, 0, 490, 108, 1.2) | {
            "m": 60, "letras": self.letras_para_banner(),
            "y_letras": 230, "y_lema": 338, "y_titulo": 1180, "y_pasos": 1262, "y_frase": 1410, "y_final": 1555,
            "tam_frase": 24, "titulo_pasos": TITULO_PASOS, "pasos": PASOS, "frase": frase_benchmark(), "integrantes": [f"{i.nombres} {i.apellidos}" for i in self.datos.integrantes],
            "qr": svg_qr(p.enlace) if p.enlace else None,
        }
        self.pdf("banner_vertical.html.j2", 800, 2000, carpeta / "banner_vertical_80x200cm.pdf", fondo=ESMALTE, **contexto)
        print("  banner_vertical_80x200cm.pdf")
        self.png("banner_vertical.html.j2", 800, 2000, 1600, carpeta / "banner_vertical.png", fondo=ESMALTE, **contexto)
        print("  banner_vertical.png")

        u = 540 / ANCHO_CASA
        contexto = self.contexto_casa_banner(u, 0.5, 60, 3 * u - 20, 1.0) | {
            "letras": self.letras_para_banner(), "x_casa": 1500 - 90 - 540}
        self.pdf("banner_horizontal.html.j2", 1500, 500, carpeta / "banner_horizontal_150x50cm.pdf", fondo=ESMALTE, **contexto)
        print("  banner_horizontal_150x50cm.pdf")
        self.png("banner_horizontal.html.j2", 1500, 500, 3000, carpeta / "banner_horizontal.png", fondo=ESMALTE, **contexto)
        print("  banner_horizontal.png")


TITULO_PASOS = "De la cámara a tu celular"
PASOS = [
    {"titulo": "Cámaras", "texto": "De una a tres: la webcam y celulares por WiFi."},
    {"titulo": "Laptop", "texto": "Python analiza el video con operaciones de bits."},
    {"titulo": "Panel", "texto": "Suena la sirena y se enciende la lámpara de esa anomalía."},
    {"titulo": "Telegram", "texto": "El dueño recibe una foto en su celular."},
]


COMO_DETECTA = {
    "puerta": "La puerta cambia respecto a la foto de «cerrada» durante 2 segundos.",
    "caida": "La pose muestra el cuerpo horizontal tras un desplome brusco, y la persona se queda quieta.",
    "fuego": "Un filtro de color naranja en movimiento avisa y un modelo de IA lo confirma.",
    "intrusion": "El rostro se compara con el de los residentes registrados.",
}
PASOS_TRIPTICO = [
    {"titulo": "Cámaras", "texto": "De una a tres: la webcam de la laptop y celulares por Wi-Fi. Cada cámara entrega su último cuadro."},
    {"titulo": "Análisis", "texto": "La laptop prepara la imagen con operaciones de bits y aplica los detectores de rostros, fuego, caídas y puerta."},
    {"titulo": "Confirmación", "texto": "Un motor de reglas confirma la alarma solo si varios cuadros coinciden, y deja pasar un tiempo entre una alarma y la siguiente."},
    {"titulo": "Alarma", "texto": "Al confirmarse, sale por tres caminos:", "salidas": [
        {"titulo": "Panel", "texto": "suena la sirena en un celular o tablet de la misma red. El dueño puede silenciarla."},
        {"titulo": "Telegram", "texto": "llega una foto del momento."},
        {"titulo": "Registro", "texto": "queda guardada en SQLite con sus tiempos de respuesta."},
    ]},
]
TECNOLOGIAS = ["Python", "OpenCV", "NumPy", "YOLOv8", "YuNet + SFace", "FastAPI", "WebSocket", "SQLite", "Telegram Bot API"]

# Tríptico en C sobre carta horizontal: el panel de la solapa (el que se pliega primero) es más angosto para
# que no choque con el panel central al cerrar
TRIPTICO_ANCHO, TRIPTICO_ALTO = HOJA_CARTA[1], HOJA_CARTA[0]
RETRANQUE_SOLAPA = 10
MARGEN_IMPRESION = 5
ANCHO_PANEL = (TRIPTICO_ANCHO + RETRANQUE_SOLAPA) / 3
ANCHO_SOLAPA = ANCHO_PANEL - RETRANQUE_SOLAPA
# El exterior es el interior espejado: de izquierda a derecha, portada, contraportada y solapa
ANCHOS_TRIPTICO = {"exterior": [ANCHO_PANEL, ANCHO_PANEL, ANCHO_SOLAPA], "interior": [ANCHO_SOLAPA, ANCHO_PANEL, ANCHO_PANEL]}


def cifra(digito: str, tinta_mm: float, sangria_texto_mm: float) -> dict[str, object]:
    """Cuerpo y desplazamientos para que la cifra tenga `tinta_mm` de ancho (la medida del 0), una caja de su
    altura real y su borde izquierdo visible donde empieza la tinta del texto de abajo (`sangria_texto_mm`
    es el espacio lateral de sus primeras letras, medido sobre las capturas)."""
    cuerpo = tinta_mm / ANCHO_CERO
    return {"digito": digito, "cuerpo": numero(cuerpo), "alto": numero(ALTO_CIFRA * cuerpo),
            "arriba": numero((ALTO_CIFRA - LINEA_BASE_CIFRA) * cuerpo), "izq": numero(sangria_texto_mm - CIFRA_IZQUIERDA[digito] * cuerpo)}


def coma_decimal(valor: float) -> str:
    return f"{valor:.1f}".replace(".", ",")


def medianas_benchmark() -> tuple[float, float]:
    """Medianas en ms de las variantes A (bucle Python) y D (bits con ROI) de docs/benchmark.csv."""
    with RUTA_BENCHMARK.open(encoding="utf-8") as f:
        ms = {fila["variante"]: float(fila["ms_mediana"]) for fila in csv.DictReader(f)}
    return ms["A"], ms["D"]


def frase_benchmark() -> str:
    """Variantes D (bits con ROI) y A (bucle Python) de docs/benchmark.csv, con coma decimal."""
    a, d = medianas_benchmark()
    return (f"El primer filtro de fuego, hecho con operaciones de bits, revisa cada frame en {coma_decimal(d)} ms. "
            f"Recorrer los píxeles uno por uno en Python tarda {coma_decimal(a)} ms: {a / d:.0f} veces más.")


def lineas_enlace(enlace: str) -> list[str]:
    """El enlace sin esquema, partido en dos líneas en la última barra."""
    sin_esquema = re.sub(r"^https?://", "", enlace).rstrip("/")
    cabeza, barra, cola = sin_esquema.rpartition("/")
    return [cabeza + barra, cola] if barra else [sin_esquema]


def marcas(xs: list[float], ys: list[float], caja: tuple[float, float, float, float],
           separacion: float = 3.5, largo: float = 2.5) -> Markup:
    """Marcas de corte fuera de la caja (que incluye el sangrado dentro de `separacion`)."""
    x0, y0, x1, y1 = caja
    trazos = []
    for x in xs:
        trazos.append(f"M{numero(x)} {numero(y0 - separacion - largo)}V{numero(y0 - separacion)}")
        trazos.append(f"M{numero(x)} {numero(y1 + separacion)}V{numero(y1 + separacion + largo)}")
    for y in ys:
        trazos.append(f"M{numero(x0 - separacion - largo)} {numero(y)}H{numero(x0 - separacion)}")
        trazos.append(f"M{numero(x1 + separacion)} {numero(y)}H{numero(x1 + separacion + largo)}")
    return Markup(f'<path d="{"".join(trazos)}" stroke="{TINTA}" stroke-width="0.15" fill="none"/>')


def main() -> None:
    consola_utf8()
    ap = argparse.ArgumentParser(description="Genera logo, banners, tarjetas y tríptico de HomeGuard AI en docs/marca/")
    ap.add_argument("--solo", choices=["logo", "banner", "tarjetas", "triptico"], help="regenera solo esa parte")
    args = ap.parse_args()

    datos = Datos.model_validate_json(RUTA_DATOS.read_text(encoding="utf-8"))
    letras = Letras.model_validate_json(RUTA_LETRAS.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        generador = Generador(datos, letras, Navegador(Path(tmp)))
        partes = {"logo": generador.logo, "banner": generador.banner, "tarjetas": generador.tarjetas,
                  "triptico": generador.triptico}
        for nombre, generar in partes.items():
            if args.solo in (None, nombre):
                print(f"{nombre}:")
                generar()


if __name__ == "__main__":
    main()
