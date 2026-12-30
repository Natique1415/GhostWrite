"""Render the Windows icon from the master vector using the project Qt install."""

import struct
from pathlib import Path

from PyQt6.QtCore import QBuffer, QIODevice, Qt
from PyQt6.QtGui import QImage, QPainter
from PyQt6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parents[1]
SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)


def render():
    svg = QSvgRenderer(str(ROOT / "assets/ghostwrite.svg"))
    if not svg.isValid():
        raise ValueError("Invalid icon vector")
    master = QImage(1024, 1024, QImage.Format.Format_ARGB32_Premultiplied)
    master.fill(Qt.GlobalColor.transparent)
    painter = QPainter(master)
    svg.render(painter)
    painter.end()
    directory = bytearray(struct.pack("<HHH", 0, 1, len(SIZES)))
    images = bytearray()
    for size in SIZES:
        image = master.scaledToWidth(size, Qt.TransformationMode.SmoothTransformation)
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not image.save(buffer, "PNG"):
            raise RuntimeError("Cannot encode icon")
        png = bytes(buffer.data())
        offset = 6 + 16 * len(SIZES) + len(images)
        # ICO encodes 256 as zero in its one-byte dimensions.
        directory.extend(struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), offset))
        images.extend(png)
    (ROOT / "src/ghostwrite/icon.ico").write_bytes(directory + images)


if __name__ == "__main__":
    render()
