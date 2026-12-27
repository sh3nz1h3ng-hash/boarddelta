"""Compare a tiny edit, new strokes and a page change using generated JPEGs."""

import io
import random

from PIL import Image, ImageDraw

import boarddelta


def frame(page, tick, added=0):
    rng = random.Random(page)
    image = Image.new("RGB", (1280, 720), "#193c38")
    draw = ImageDraw.Draw(image)
    draw.rectangle((1150, 24, 1230, 32), outline="white")
    draw.rectangle((1153, 27, 1153 + tick, 29), fill="white")
    for _ in range(65 + added):
        x, y = rng.randrange(40, 1100), rng.randrange(65, 650)
        points = [(x + 6 * i, y + rng.randrange(40)) for i in range(16)]
        draw.line(points, fill="#f2f0de", width=2)
    out = io.BytesIO()
    image.save(out, "JPEG", quality=85)
    return out.getvalue()


def main():
    base = frame(0, 15)
    for label, current in (
        ("progress bar", frame(0, 16)),
        ("more strokes", frame(0, 16, 3)),
        ("new page", frame(1, 16)),
    ):
        patch = boarddelta.pack(base, current)
        if boarddelta.unpack(base, patch) != current:
            raise RuntimeError("round trip failed")
        print(f"{label:14} {len(current):7,} B -> {len(patch):7,} B  ({len(patch) / len(current):6.2%})")


if __name__ == "__main__":
    main()
