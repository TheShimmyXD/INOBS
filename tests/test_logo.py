"""El logo: sello ocre afuera, punto en tinta al centro y fondo transparente."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtCore import QRectF  # noqa: E402
from PySide6.QtGui import QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from ui.blocks.logo import OUTER_RADIUS, app_icon, logo_colors, paint_logo  # noqa: E402


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize("dark", [False, True])
def test_ring_is_ochre_dot_is_ink_and_corners_are_empty(qapp: QApplication, dark: bool) -> None:
    ink, seal = logo_colors(dark)
    size = 128
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    paint_logo(painter, QRectF(0, 0, size, size), ink, seal)
    painter.end()
    scale = size / 64
    ring = image.pixelColor(int(32 * scale), int((32 - OUTER_RADIUS) * scale))
    assert ring.rgb() == seal.rgb()
    assert image.pixelColor(size // 2, size // 2).rgb() == ink.rgb()
    assert image.pixelColor(1, 1).alpha() == 0


def test_app_icon_has_every_size(qapp: QApplication) -> None:
    sizes = {size.width() for size in app_icon().availableSizes()}
    assert {16, 32, 256} <= sizes
