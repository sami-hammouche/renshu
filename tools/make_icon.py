"""Génère assets/renshu.ico (icône du logiciel) avec Qt."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QLinearGradient, QPainter  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def render(size: int) -> QImage:
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    m = size * 0.04
    rect = QRectF(m, m, size - 2 * m, size - 2 * m)
    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0, QColor("#1b2a45"))
    grad.setColorAt(1, QColor("#0e1117"))
    p.setPen(QColor("#3d8bff"))
    p.setBrush(grad)
    p.drawRoundedRect(rect, size * 0.2, size * 0.2)
    p.setPen(QColor("#69a7ff"))
    f = QFont("Yu Gothic UI", int(size * 0.5))
    f.setBold(True)
    f.setPixelSize(int(size * 0.56))
    p.setFont(f)
    p.drawText(rect, Qt.AlignCenter, "練")
    p.end()
    return img


def main():
    QGuiApplication(sys.argv)
    out = ROOT / "assets"
    out.mkdir(exist_ok=True)
    big = render(256)
    big.save(str(out / "renshu.png"))
    if not big.save(str(out / "renshu.ico")):
        raise SystemExit("Impossible d'écrire le .ico")
    print("ok", out / "renshu.ico")


if __name__ == "__main__":
    main()
