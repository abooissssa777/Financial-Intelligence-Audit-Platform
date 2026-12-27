"""Colours taken from a logo, and the shades a page needs from them: readable text, headings, and charts whose colours
stay apart, also for colour-blind readers. Colours are "#rrggbb"; distances are OKLab x 100."""

import re
from collections.abc import Iterable
from itertools import combinations

DEFAULT = "#0b6a51"
DOWN = "#c2560f"  # what lowered a result
_CHART = ("#b97a10", "#3b78c9", "#007f5f", "#8a4fa3", "#2f3e73", "#c2608f", "#7a3e12", "#0e8f9c")  # fill the chart places a brand leaves empty
_DOWN = (DOWN, "#3b78c9", "#5f6f88")
_BLIND = (  # Machado, Oliveira and Fernandes (2009): protanopia and deuteranopia, linear RGB
    ((0.152286, 1.052583, -0.204868), (0.114503, 0.786281, 0.099216), (-0.003882, -0.048116, 1.051998)),
    ((0.367322, 0.860646, -0.227968), (0.280085, 0.672501, 0.047413), (-0.011820, 0.042940, 0.968881)),
)
Rgb = tuple[float, float, float]


def valid(colour: str) -> bool:
    return bool(re.fullmatch(r"#[0-9a-f]{6}", colour))


def _rgb(colour: str) -> Rgb:
    return tuple(int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5))


def _hex(rgb: Iterable[float]) -> str:
    return "#" + "".join(f"{round(min(1, max(0, c)) * 255):02x}" for c in rgb)


def _linear(rgb: Rgb) -> Rgb:
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb)


def _lab(rgb: Rgb) -> Rgb:
    r, g, b = rgb
    x, y, z = (
        max(0.0, v) ** (1 / 3)
        for v in (
            0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b,
            0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b,
            0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b,
        )
    )
    return (
        0.2104542553 * x + 0.7936177850 * y - 0.0040720468 * z,
        1.9779984951 * x - 2.4285922050 * y + 0.4505937099 * z,
        0.0259040371 * x + 0.7827717662 * y - 0.8086757660 * z,
    )


def lightness_chroma(colour: str) -> tuple[float, float]:
    lightness, a, b = _lab(_linear(_rgb(colour)))
    return lightness, (a * a + b * b) ** 0.5


def distance(one: str, two: str) -> float:
    a, b = (_lab(_linear(_rgb(c))) for c in (one, two))
    return 100 * sum((x - y) ** 2 for x, y in zip(a, b, strict=True)) ** 0.5


def _apart(one: str, two: str) -> bool:
    """Neighbouring marks can be told apart with full colour vision and without red or green."""
    if distance(one, two) < 15:
        return False
    a, b = (_linear(_rgb(c)) for c in (one, two))
    for m in _BLIND:
        x, y = (_lab(tuple(sum(k * c for k, c in zip(row, v, strict=True)) for row in m)) for v in (a, b))
        if 100 * sum((p - q) ** 2 for p, q in zip(x, y, strict=True)) ** 0.5 < 8:
            return False
    return True


def contrast(one: str, two: str = "#ffffff") -> float:
    a, b = sorted((0.2126 * r + 0.7152 * g + 0.0722 * b for r, g, b in (_linear(_rgb(c)) for c in (one, two))), reverse=True)
    return (a + 0.05) / (b + 0.05)


def _mix(colour: str, other: str, part: float) -> str:
    return _hex(x + (y - x) * part for x, y in zip(_rgb(colour), _rgb(other), strict=True))


def _darken(colour: str, against_white: float) -> str:
    while contrast(colour) < against_white:
        colour = _mix(colour, "#000000", 0.04)
    return colour


def _steps(wanted: Iterable[str]) -> Iterable[str]:
    """Each colour, then darker steps of it: a different lightness separates colours a colour-blind reader confuses."""
    return (_darken(c, k) for c in wanted for k in (3.5, 6, 9))


def shades(primary: str | None, accent: str | None) -> dict[str, str]:
    """`main` carries white text and is readable on white, `deep` is the dark side, `soft` a background."""
    main = _darken(primary or DEFAULT, 4.5)
    first = _darken(main, 4.5) if lightness_chroma(main)[1] >= 0.04 else "#4f5f6f"  # a black or grey brand
    down = next(c for c in _steps(_DOWN) if _apart(first, c))
    usable = [c for c in _steps((*([accent] if accent else ()), *_CHART)) if lightness_chroma(c)[1] >= 0.04 and _apart(first, c)]
    second, third = next(((a, b) for a, b in combinations(usable, 2) if _apart(a, b)), usable[:2])
    return {
        "main": main, "deep": _darken(_mix(main, "#000000", 0.3), 11), "soft": _mix(main, "#ffffff", 0.9),
        "accent": accent or main, "chart_1": first, "chart_2": second, "chart_3": third, "down": down,
    }  # fmt: skip


def rank(found: Iterable[tuple[int, str]]) -> list[str]:
    """The brand colours among (pixels, colour), the leading one first. White, black and grey only count when alone."""
    groups: list[list] = []  # [pixels, colour with most pixels]
    for n, c in sorted(found, reverse=True):
        near = next((g for g in groups if distance(g[1], c) < 9), None)
        if near:
            near[0] += n
        else:
            groups.append([n, c])
    whole = sum(n for n, _ in groups) or 1
    vivid = [(n * lightness_chroma(c)[1], c) for n, c in groups if lightness_chroma(c)[1] >= 0.04 and n / whole >= 0.01]
    if vivid:
        ordered = [c for _, c in sorted(vivid, reverse=True)]
        # Smoothed edges mix a colour with the white around it, and those mixtures are not colours of the brand
        mixed = lambda c, k: any(distance(c, _mix(k, "#ffffff", part / 10)) < 7 for part in range(1, 10))
        kept: list[str] = []
        for c in ordered:
            if all(distance(c, k) >= 14 and not mixed(c, k) for k in kept):
                kept.append(c)
        return kept[:6]
    return [c for _, c in groups if lightness_chroma(c)[0] < 0.75][:1]
