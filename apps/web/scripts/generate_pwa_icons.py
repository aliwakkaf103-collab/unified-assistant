#!/usr/bin/env python3
"""Generate the A30 PWA icons from the brand: Kufi "A30" wordmark on the
day-theme accent background. Run from the repo root:

    python3 apps/web/scripts/generate_pwa_icons.py

Writes PNGs into apps/web/public/icons/. Requires Pillow and the system
Noto Kufi Arabic font. No external assets are downloaded.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parents[1] / "public" / "icons"
ACCENT = (30, 58, 95)  # --accent on [data-theme="day"] (#1e3a5f)
ON_ACCENT = (255, 255, 255)  # --on-accent
KUFI_FONT = "/usr/share/fonts/truetype/noto/NotoKufiArabic-Bold.ttf"
# Noto Kufi Arabic has no Latin glyphs, so the "A" comes from Noto Sans Bold
# (geometric, sits cleanly next to the Kufi digits).
LATIN_FONT = "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"

# (filename, size, wordmark_scale) - maskable icons keep the wordmark inside
# the 80% safe zone so Android's circular/squircle masks never crop it.
SPECS = [
    ("icon-192.png", 192, 0.52),
    ("icon-512.png", 512, 0.52),
    ("icon-maskable-192.png", 192, 0.40),
    ("icon-maskable-512.png", 512, 0.40),
    ("apple-touch-icon-180.png", 180, 0.52),
]


def render(size: int, scale: float) -> Image.Image:
    img = Image.new("RGBA", (size, size), ACCENT + (255,))
    draw = ImageDraw.Draw(img)
    font_size = int(size * scale)
    latin = ImageFont.truetype(LATIN_FONT, font_size)
    kufi = ImageFont.truetype(KUFI_FONT, font_size)
    parts = [("A", latin), ("30", kufi)]
    bboxes = [draw.textbbox((0, 0), txt, font=font) for txt, font in parts]
    widths = [b[2] - b[0] for b in bboxes]
    heights = [b[3] - b[1] for b in bboxes]
    total_w = sum(widths)
    max_h = max(heights)
    x = (size - total_w) / 2
    for (txt, font), b, w in zip(parts, bboxes, widths):
        # Baseline-align by bottom edge; subtract bbox origin for bearings.
        y = (size - max_h) / 2 + (max_h - (b[3] - b[1]))
        draw.text((x - b[0], y - b[1]), txt, font=font, fill=ON_ACCENT + (255,))
        x += w
    return img


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, size, scale in SPECS:
        img = render(size, scale)
        img.save(OUT / name)
        print(f"wrote {OUT / name} ({img.size[0]}x{img.size[1]})")


if __name__ == "__main__":
    main()
