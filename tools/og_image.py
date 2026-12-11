"""Bağlantı önizleme görseli (`docs/og.png`, 1200x630) üretir: yalnızca yazı ve kulübün rengi, arma ya da logo yok.

Pillow proje bağımlılığı değildir; görsel kulüp adı ya da rengi değişince elle yeniden üretilip depoya eklenir:

    python tools/og_image.py                 # club.toml'daki kulüp, docs/og.png
    python tools/og_image.py --font /yol/Font-Bold.ttf

Yazı tipi Türkçe harfleri (ş, ğ, İ) içermelidir; varsayılan DejaVu Sans'tır.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from club_calendar.club import Club, load_club  # noqa: E402

WIDTH, HEIGHT = 1200, 630
DEFAULT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
DEFAULT_REGULAR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def render(club: Club, bold: str, regular: str) -> Image.Image:
    theme = club.theme
    image = Image.new("RGB", (WIDTH, HEIGHT), theme.accent)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, WIDTH, 18), fill=theme.highlight)
    left = 80
    draw.text((left, 140), club.name, font=ImageFont.truetype(bold, 104), fill=theme.on_accent)
    draw.text((left, 268), "Maç Takvimi", font=ImageFont.truetype(bold, 72), fill=theme.on_accent)
    body = ImageFont.truetype(regular, 38)
    draw.text((left, 382), "Futbol ve basketbol maçları takviminizde,", font=body, fill=theme.on_accent)
    draw.text((left, 432), "her gün otomatik güncellenir.", font=body, fill=theme.on_accent)
    draw.text((left, 540), "Resmî olmayan taraftar takvimi", font=ImageFont.truetype(regular, 30), fill=theme.on_accent)
    return image


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--club-file", type=Path, default=ROOT / "club.toml")
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "og.png")
    parser.add_argument("--font", default=DEFAULT_BOLD, help="kalın yazı tipi (.ttf)")
    parser.add_argument("--regular-font", default=DEFAULT_REGULAR, help="normal yazı tipi (.ttf)")
    args = parser.parse_args()
    render(load_club(args.club_file), args.font, args.regular_font).save(args.out, optimize=True)
    print(f"{args.out} yazıldı")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
