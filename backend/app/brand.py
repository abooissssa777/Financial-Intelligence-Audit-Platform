"""A company's logo and colours: reading an uploaded picture, and what the reports and the program take from it."""

import base64
import io
from dataclasses import dataclass

from PIL import Image, ImageChops, UnidentifiedImageError
from sqlalchemy.orm import Session

from .engine import colours
from .errors import fail
from .models import CompanyBrand

MAX_SIDE = 1200
SHARP = 300  # pixels across below which a printed logo looks blurred: 25 mm at 300 dots per inch
Image.MAX_IMAGE_PIXELS = 50_000_000


def read_logo(content: bytes) -> bytes:
    """Any common picture as a clean PNG without its empty margins. Only the pixels are kept."""
    try:
        with Image.open(io.BytesIO(content), formats=("PNG", "JPEG", "WEBP", "GIF", "BMP")) as found:
            im = found.convert("RGBA")
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise fail(422, "logo_unreadable") from None
    solid = im.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox()
    if not solid:
        raise fail(422, "logo_unreadable")
    im = im.crop(solid)
    # A drawing on a plain ground, such as a scan or a screenshot, carries wide margins of that ground
    corners = {im.getpixel(at) for at in ((0, 0), (im.width - 1, 0), (0, im.height - 1), (im.width - 1, im.height - 1))}
    if len(corners) == 1:
        inside = ImageChops.difference(im.convert("RGB"), Image.new("RGB", im.size, corners.pop()[:3])).point(lambda v: 255 if v > 12 else 0).getbbox()
        im = im.crop(inside) if inside else im
    im.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def _pixels(logo: bytes) -> list[tuple[int, str]]:
    """Visible pixels by colour, on a small copy. Close colours count together, under the average of what fell in the bin."""
    with Image.open(io.BytesIO(logo)) as im:
        im = im.convert("RGBA")
        im.thumbnail((240, 240))
        raw = im.tobytes()
    bins: dict[tuple[int, ...], list[int]] = {}
    for i in range(0, len(raw), 4):
        if raw[i + 3] >= 160:
            rgb = raw[i : i + 3]
            x = bins.setdefault(tuple(c >> 4 for c in rgb), [0, 0, 0, 0])
            for k, c in enumerate((1, *rgb)):
                x[k] += c
    return [(n, "#{:02x}{:02x}{:02x}".format(*(round(c / n) for c in rgb))) for n, *rgb in bins.values()]


@dataclass(frozen=True)
class Brand:
    logo: bytes | None = None
    primary: str | None = None
    accent: str | None = None

    @property
    def shades(self) -> dict[str, str]:
        return colours.shades(self.primary, self.accent)

    def out(self) -> dict:
        found = _pixels(self.logo) if self.logo else []
        whole = sum(n for n, _ in found) or 1
        size = Image.open(io.BytesIO(self.logo)).size if self.logo else (0, 0)
        return {
            "logo": self.logo and "data:image/png;base64," + base64.b64encode(self.logo).decode(),
            "small": bool(self.logo) and max(size) < SHARP,
            # A logo drawn in white disappears on paper, so it gets a dark ground
            "on_dark": bool(found) and sum(n for n, c in found if colours.contrast(c) < 1.3) / whole > 0.8,
            "primary": self.primary, "accent": self.accent, "suggested": colours.rank(found), "shades": self.shades,
        }  # fmt: skip


def brand_of(db: Session, company_id) -> Brand:
    b = db.get(CompanyBrand, company_id)
    return Brand(b.logo, b.primary, b.accent) if b else Brand()
