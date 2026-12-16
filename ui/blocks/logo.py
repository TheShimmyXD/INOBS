"""El logo de INOBS: un punto de grabación dentro de un sello.

Se dibuja con QPainter sobre una rejilla de 64, en cualquier tamaño; no hay archivo de
imagen. El sello es un anillo ocre con un anillo punteado dentro; el glifo es un punto
macizo en azul petróleo, que se lee hasta a 16 px.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap

GRID = 64.0
CENTER = QPointF(32, 32)
OUTER_RADIUS, OUTER_WIDTH = 29.0, 3.0
INNER_RADIUS, INNER_WIDTH = 23.5, 2.0
# Trazo de 2.2 y hueco de 3.4 en la rejilla; Qt los mide en anchos de línea.
INNER_DASHES = (2.2 / INNER_WIDTH, 3.4 / INNER_WIDTH)
DOT_RADIUS = 12.5
ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)
PIXEL_RATIO = 2.0

# Tinta y ocre de los temas claro y oscuro.
LIGHT_COLORS = ("#1F5266", "#A8802F")
DARK_COLORS = ("#7DBCD0", "#C9A04A")


def logo_colors(dark: bool = False) -> tuple[QColor, QColor]:
    """Tinta del punto y ocre del sello para un fondo claro u oscuro."""
    ink, seal = DARK_COLORS if dark else LIGHT_COLORS
    return QColor(ink), QColor(seal)


def _paint_seal(painter: QPainter, seal: QColor) -> None:
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(seal, OUTER_WIDTH))
    painter.drawEllipse(CENTER, OUTER_RADIUS, OUTER_RADIUS)
    dashed = QPen(seal, INNER_WIDTH)
    dashed.setDashPattern(list(INNER_DASHES))
    painter.setPen(dashed)
    painter.drawEllipse(CENTER, INNER_RADIUS, INNER_RADIUS)


def paint_logo(painter: QPainter, rect: QRectF, ink: QColor, seal: QColor) -> None:
    """Dibuja el sello con el punto dentro de ``rect`` (cuadrado)."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(rect.topLeft())
    scale = min(rect.width(), rect.height()) / GRID
    painter.scale(scale, scale)
    _paint_seal(painter, seal)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(ink)
    painter.drawEllipse(CENTER, DOT_RADIUS, DOT_RADIUS)
    painter.restore()


def logo_pixmap(size: int, dark: bool = False, pixel_ratio: float = PIXEL_RATIO) -> QPixmap:
    """El logo de ``size`` px con fondo transparente."""
    pixmap = QPixmap(int(size * pixel_ratio), int(size * pixel_ratio))
    pixmap.setDevicePixelRatio(pixel_ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    paint_logo(painter, QRectF(0, 0, size, size), *logo_colors(dark))
    painter.end()
    return pixmap


def app_icon() -> QIcon:
    """Icono de la ventana en todos los tamaños, a resolución 1."""
    icon = QIcon()
    for size in ICON_SIZES:
        icon.addPixmap(logo_pixmap(size, pixel_ratio=1.0))
    return icon
