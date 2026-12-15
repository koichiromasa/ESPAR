"""Draw the application mark as a multi-resolution icon."""

import sys
from io import BytesIO

from PIL import Image
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

app = QGuiApplication([])
svg = b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">
<defs>
 <linearGradient id="panel" x2="0.8" y2="1"><stop stop-color="#205561"/><stop offset="1" stop-color="#0a213b"/></linearGradient>
 <radialGradient id="red" cx=".32" cy=".27" r=".79"><stop stop-color="#ffd2bf"/><stop offset=".55" stop-color="#fa6d62"/><stop offset="1" stop-color="#ab2544"/></radialGradient>
 <radialGradient id="blue" cx=".31" cy=".22" r=".77"><stop stop-color="#c1ffff"/><stop offset=".58" stop-color="#43bcf4"/><stop offset="1" stop-color="#245dd2"/></radialGradient>
</defs>
<rect x="60" y="60" width="904" height="904" rx="205" fill="url(#panel)"/>
<g transform="rotate(-32 512 512)">
<ellipse cx="512" cy="512" rx="387" ry="235" stroke="#83bbca" stroke-width="13" fill="none"/>
<ellipse cx="512" cy="512" rx="325" ry="177" stroke="#e5fcff" stroke-width="15" fill="none"/>
<circle cx="402" cy="512" r="134" fill="url(#red)"/>
<circle cx="622" cy="512" r="134" fill="url(#blue)"/>
<circle cx="512" cy="512" r="67" fill="#f9fcff"/>
</g></svg>"""
image = QImage(1024, 1024, QImage.Format_ARGB32)
image.fill(0)
p = QPainter(image)
QSvgRenderer(svg).render(p)
p.end()
buffer = QBuffer()
buffer.open(QIODevice.WriteOnly)
image.save(buffer, "PNG")
Image.open(BytesIO(buffer.data().data())).save(sys.argv[1], format="ICO" if sys.argv[1].endswith(".ico") else "ICNS")
