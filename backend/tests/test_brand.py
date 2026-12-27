"""Logo and colours. The logos are drawn here; none belongs to a real company."""

import io
from itertools import combinations

import pytest
from PIL import Image, ImageDraw

from app.brand import Brand, read_logo
from app.engine import colours


def logo(*fills, ground=(255, 255, 255, 255), size=(600, 300), kind="PNG") -> bytes:
    im = Image.new("RGBA", (size[0] * 2, size[1] * 2), ground)
    d = ImageDraw.Draw(im)
    for i, (colour, width) in enumerate(fills):
        d.ellipse((40 + i * 420, 80, 40 + i * 420 + width, 480), fill=colour)
    im = im.resize(size, Image.Resampling.LANCZOS)  # smoothed edges, as in a real logo
    out = io.BytesIO()
    (im.convert("RGB") if kind == "JPEG" else im).save(out, kind)
    return out.getvalue()


@pytest.mark.parametrize("kind", ["PNG", "JPEG"])
@pytest.mark.parametrize("ground", [(255, 255, 255, 255), (0, 0, 0, 0)])
def test_colours_of_a_logo(kind, ground):
    if kind == "JPEG" and not ground[3]:
        return
    found = Brand(read_logo(logo(("#1c8a3c", 400), ("#a01c1c", 200), ground=ground, kind=kind))).out()
    assert len(found["suggested"]) == 2, found["suggested"]
    assert colours.distance(found["suggested"][0], "#1c8a3c") < 3 and colours.distance(found["suggested"][1], "#a01c1c") < 3
    assert not found["small"] and not found["on_dark"]


def test_unusual_logos():
    assert Brand(read_logo(logo(("#111111", 400)))).out()["suggested"][0] < "#202020"  # black only
    white = Brand(read_logo(logo(("#ffffff", 400), ground=(0, 0, 0, 0)))).out()
    assert white["on_dark"] and white["suggested"] == []
    assert Brand(read_logo(logo(("#1c8a3c", 400), size=(140, 70)))).out()["small"]
    for bad in (b"", b"<svg/>", b"\x89PNG\r\n\x1a\n rest", logo(ground=(0, 0, 0, 0))):
        with pytest.raises(Exception, match="logo_unreadable"):
            read_logo(bad)


@pytest.mark.parametrize("primary", [None, "#1c8a3c", "#a01c1c", "#f2c200", "#ffffff", "#000000", "#00bcd4", "#e0dcf2", "#e67e22"])
@pytest.mark.parametrize("accent", [None, "#a01c1c", "#1f4e9c", "#ffff00", "#e49e76"])
def test_every_choice_stays_readable(primary, accent):
    s = colours.shades(primary, accent)
    assert all(map(colours.valid, s.values()))
    assert colours.contrast(s["main"]) >= 4.5 and colours.contrast(s["deep"]) >= 11 and colours.contrast(s["main"], s["soft"]) >= 3.8
    charts = [s["chart_1"], s["chart_2"], s["chart_3"]]
    assert all(colours.contrast(c) >= 3 for c in (*charts, s["down"]))
    assert all(colours.distance(a, b) > 8 for a, b in combinations(charts, 2)) and colours.distance(charts[0], s["down"]) >= 15


def test_only_the_manager_changes_it_and_companies_stay_apart(world):
    path = f"{world.path}/brand"
    assert world.acc("GET", path)["shades"]["main"] == colours.DEFAULT
    file = {"file": ("logo.png", logo(("#1c8a3c", 400), ("#a01c1c", 200)))}
    for user in (world.acc, world.aud, world.exe):
        user("PUT", f"{path}/logo", 403, files=file)
    world.outsider("PUT", f"{path}/logo", 404, files=file)
    new = world.mgr("PUT", f"{path}/logo", files=file)
    assert new["primary"] == new["suggested"][0] and new["logo"].startswith("data:image/png")
    assert world.exe("GET", path) == new
    assert world.outsider("GET", f"/companies/{world.b}/brand")["logo"] is None
    changed = world.mgr("PUT", f"{path}/colours", json={"primary": "#1f4e9c", "accent": None})
    assert changed["logo"] == new["logo"] and changed["shades"]["main"] == "#1f4e9c"
    world.mgr("PUT", f"{path}/colours", 422, json={"primary": "red;}"})
    world.mgr("PUT", f"{path}/logo", 413, files={"file": ("a.png", b"0" * (5 * 1024 * 1024 + 1))})
    assert world.mgr("DELETE", path)["primary"] is None
    assert [e["action"] for e in world.mgr("GET", f"{world.path}/audit-log")[:3]] == ["company.brand"] * 3
