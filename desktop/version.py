"""Write version.txt (Windows file details) and the icons for the build. Usage: version.py 1.0.0"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw

here = Path(__file__).parent
number = sys.argv[1]
parts = tuple(int(x) for x in number.split(".")) + (0,)
(here / "version.txt").write_text(
    f"""VSVersionInfo(ffi=FixedFileInfo(filevers={parts}, prodvers={parts}), kids=[
StringFileInfo([StringTable('040904B0', [StringStruct('FileDescription', 'Financial Intelligence & Audit Platform'),
StringStruct('ProductName', 'Financial Intelligence & Audit Platform'), StringStruct('FileVersion', '{number}'),
StringStruct('ProductVersion', '{number}')])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])])""",
    encoding="utf-8",
)
# The same mark as frontend/public/icon.svg
image = Image.new("RGBA", (256, 256))
draw = ImageDraw.Draw(image)
draw.rounded_rectangle((0, 0, 255, 255), 56, fill="#0f5c4a")
for y in (88, 128, 176, 200):
    draw.rounded_rectangle((64, y - 7, 192, y + 7), 7, fill="white")
image.resize((1024, 1024)).save(here / "icon.icns")
image.save(here / "icon.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
