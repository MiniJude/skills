"""Iconify network icons: fetch, cache, recolor and draw through skia.SVGDOM.

References use the form "prefix:name" (for example "tabler:repeat").
Fetched SVG files live in a per-project cache directory, so re-renders and
offline runs do not hit the network again. Failures are reported as warnings
and the caller falls back to a built-in icon.
"""

import urllib.request
import re
from functools import lru_cache
from pathlib import Path

import skia as sk

import art

CACHE = None
WARNINGS = []


def setup(cache_dir):
    global CACHE
    CACHE = Path(cache_dir)
    CACHE.mkdir(parents=True, exist_ok=True)


def _path(ref):
    return CACHE / f"{ref.replace(':', '-')}.svg"


def prefetch(refs, offline=False):
    for ref in sorted(set(refs)):
        path = _path(ref)
        if path.is_file():
            continue
        if offline:
            WARNINGS.append(f"Icon not in local cache, using fallback: {ref}")
            continue
        prefix, name = ref.split(":", 1)
        url = f"https://api.iconify.design/{prefix}/{name}.svg"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
            svg = urllib.request.urlopen(req, timeout=25).read().decode()
            if "<svg" not in svg:
                raise ValueError("response is not an SVG")
            path.write_text(svg, "utf-8")
        except Exception as exc:
            WARNINGS.append(f"Icon fetch failed, using fallback: {ref}: {exc}")


@lru_cache(maxsize=96)
def _dom(ref, color):
    path = _path(ref)
    if not path.is_file():
        return None
    svg = path.read_text("utf-8")
    if color:
        svg = svg.replace("currentColor", color)
    # Iconify serves width/height as "1em". Percent sizing lets the viewBox
    # fill the explicit container instead of rendering at its tiny intrinsic size.
    viewbox = re.search(r'viewBox="([\d.\s-]+)"', svg)
    if viewbox:
        svg = re.sub(r'width="[^"]*"', 'width="100%"', svg, count=1)
        svg = re.sub(r'height="[^"]*"', 'height="100%"', svg, count=1)
    data = sk.Data.MakeWithCopy(svg.encode())
    stream = sk.MemoryStream(data)
    dom = sk.SVGDOM.MakeFromStream(stream)
    if dom is None:
        return None
    return dom, stream, data


def draw(ref, x, y, s=1, size=232, color=art.N):
    """Draw a cached network icon centered at (x, y). Returns False when unavailable."""
    if CACHE is None:
        return False
    cached = _dom(ref, color)
    if cached is None:
        return False
    dom = cached[0]
    with art.group(x, y, s):
        art.C.save()
        art.C.translate(-size / 2, -size / 2)
        dom.setContainerSize(sk.Size(size, size))
        dom.render(art.C)
        art.C.restore()
    return True
