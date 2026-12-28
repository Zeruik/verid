"""Build Verid's vector and raster marks with the Python standard library.

Run from the repository with --check to verify or --write to regenerate.
"""

import argparse
import math
from pathlib import Path
from struct import pack, unpack_from
import zlib


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "verid" / "static" / "brand"
SIZES = (16, 32, 64, 256)
INK, PAPER, AMBER = "#292552", "#F5F3ED", "#E7B86D"
RGB = tuple(bytes.fromhex(color[1:]) for color in (INK, PAPER, AMBER))
PNG_HEADER = b"\x89PNG\r\n\x1a\n"

# Coordinates on a 64-unit square. The inner stroke and left stem share a 1:2 slope.
STEM = ((1, 11), (17, 11), (32, 41), (42, 21), (55, 21), (35, 61), (26, 61))
INSERT = ((22, 11), (32, 11), (37, 21), (32, 31))
RING = (51, 15, 11, 5)

# At 16 px, keep an open counter and widen the citation ring.
SMALL_STEM = ((0, 12), (16, 12), (32, 44), (43, 22), (55, 22), (36, 60), (24, 60))
SMALL_INSERT = ((22, 12), (32, 12), (37, 22), (32, 32))
SMALL_RING = (51, 15, 12, 5.5)


def svg(dark):
    """Transparent mark for a light or dark surface."""
    path = "".join(
        "M" + " ".join(f"{x} {y}" for x, y in points) + "Z" for points in (STEM, INSERT)
    )
    x, y, outer, inner = RING
    body = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" '
        'width="64" height="64" role="img" aria-labelledby="title">\n'
        '  <title id="title">Verid</title>\n'
        f'  <path fill="{PAPER if dark else INK}" d="{path}"/>\n'
        f'  <circle cx="{x}" cy="{y}" r="{(outer + inner) // 2}" '
        f'fill="none" stroke="{AMBER}" stroke-width="{outer - inner}"/>\n'
        '</svg>\n'
    )
    return body.encode("ascii")


def spans(points, y):
    """Intersect a scan line with the polygon, excluding the lower endpoint."""
    crossings = sorted(
        ax + (y - ay) * (bx - ax) / (by - ay)
        for (ax, ay), (bx, by) in zip(points, points[1:] + points[:1])
        if (ay <= y < by) or (by <= y < ay)
    )
    return zip(crossings[::2], crossings[1::2])


def ring_spans(ring, y):
    x, cy, outer, inner = ring
    dy = abs(y - cy)
    if dy >= outer:
        return ()
    a = math.sqrt(outer * outer - dy * dy)
    b = math.sqrt(max(0, inner * inner - dy * dy))
    return ((x - a, x - b), (x + b, x + a))


def scanline(width, sy, tiled):
    """One supersampled strip. Values indicate transparency, then the three inks."""
    row = bytearray(width)
    if tiled:
        radius = width * (3 / 16)
        height = max(0, radius - min(sy + 0.5, width - sy - 0.5))
        inset = round(radius - math.sqrt(radius * radius - height * height))
        row[inset:width - inset] = b"\x01" * (width - 2 * inset)
    return row


def rgba(size, dark, tiled):
    """Rasterize the two polygons and ring directly, using straight alpha."""
    stem, insert, ring = (SMALL_STEM, SMALL_INSERT, SMALL_RING) if size == 16 else (STEM, INSERT, RING)
    samples = 16 if size <= 32 else 8
    width = size * samples
    padding = width / 8 if tiled else 0
    scale = (width - 2 * padding) / 64
    mark = 2 if dark or tiled else 1
    pixels = bytearray()
    total = samples * samples
    for py in range(size):
        counts = [[0, 0, 0] for _ in range(size)]
        for sy in range(py * samples, (py + 1) * samples):
            row = scanline(width, sy, tiled)
            y = (sy + 0.5 - padding) / scale
            for ink, segments in (
                (mark, spans(stem, y)),
                (mark, spans(insert, y)),
                (3, ring_spans(ring, y)),
            ):
                for left, right in segments:
                    start = math.ceil(padding + left * scale - 0.5)
                    end = math.ceil(padding + right * scale - 0.5)
                    row[start:end] = bytes([ink]) * (end - start)
            for px, coverage in enumerate(counts):
                a = px * samples
                for index in range(3):
                    coverage[index] += row.count(index + 1, a, a + samples)
        pixels.append(0)  # PNG filter type None.
        for coverage in counts:
            n = sum(coverage)
            if n == 0:
                pixels.extend(b"\x00" * 4)
            elif n in coverage:
                pixels.extend(RGB[coverage.index(n)])
                pixels.append(round(255 * n / total))
            else:
                for channel in range(3):
                    mixed = sum(count * color[channel] for count, color in zip(coverage, RGB))
                    pixels.append(round(mixed / n))
                pixels.append(round(255 * n / total))
    return bytes(pixels)


def chunk(name, payload):
    return pack(">I", len(payload)) + name + payload + pack(">I", zlib.crc32(name + payload))


def png(size, rows):
    header = pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return PNG_HEADER + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b"")


def ico(frames):
    """Multi-resolution ICO with one true-color PNG for each target size."""
    records = bytearray(pack("<HHH", 0, 1, len(frames)))
    offset = 6 + 16 * len(frames)
    for size, image in frames.items():
        records.extend(pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(image), offset))
        offset += len(image)
    return bytes(records) + b"".join(frames.values())


def verify_png(data, size, rows):
    """Check the exact geometry and metadata, allowing for zlib version differences."""
    header = pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    prefix = PNG_HEADER + chunk(b"IHDR", header)
    if not data.startswith(prefix) or len(data) < len(prefix) + 24:
        return False
    start = len(prefix)
    n = unpack_from(">I", data, start)[0]
    compressed = data[start + 8:start + 8 + n]
    if data != prefix + chunk(b"IDAT", compressed) + chunk(b"IEND", b""):
        return False
    stream = zlib.decompressobj()
    plain = stream.decompress(compressed, len(rows) + 1)
    return stream.eof and not stream.unused_data and plain == rows


def build(write):
    if write:
        ASSETS.mkdir(parents=True, exist_ok=True)
    for dark in (False, True):
        path = ASSETS / ("mark-dark.svg" if dark else "mark.svg")
        if write:
            path.write_bytes(svg(dark))
        if path.read_bytes() != svg(dark):
            raise SystemExit(f"Unexpected vector geometry in {path.name}")
    frames = {}
    for size in SIZES:
        for name, dark, tiled in (("mark", False, False), ("mark-dark", True, False), ("icon", True, True)):
            path = ASSETS / f"{name}-{size}.png"
            rows = rgba(size, dark, tiled)
            if write:
                path.write_bytes(png(size, rows))
            image = path.read_bytes()
            if not verify_png(image, size, rows):
                raise SystemExit(f"Unexpected pixels or metadata in {path.name}")
            if tiled:
                frames[size] = image
    path = ASSETS / "favicon.ico"
    if write:
        path.write_bytes(ico(frames))
    if path.read_bytes() != ico(frames):
        raise SystemExit("Unexpected ICO sizes, offsets or embedded images")
    print("Verified two SVG marks, twelve RGBA PNGs and one four-size ICO.")


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    mode = args.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Compare geometry, pixels and ICO records")
    mode.add_argument("--write", action="store_true", help="Regenerate all application icons and check them")
    build(args.parse_args().write)
