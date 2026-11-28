"""Draw the app icon: a white knight on a rounded board-green square.

Writes build/icon.ico (for the exe and installer) and chessreview/app/ui/icon.png (for the window header).
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
SIZE = 512
GREEN, DARK_GREEN, LIGHT = (115, 149, 82), (95, 125, 67), (235, 236, 208)
KNIGHT = "\u265E"  # black-knight glyph, drawn filled in white


def draw(size: int = SIZE) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = size // 5
    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=r, fill=GREEN)
    # a light square in one corner, like a board
    d.rounded_rectangle([size * 0.58, size * 0.58, size - 1, size - 1], radius=r, fill=DARK_GREEN)
    font = ImageFont.truetype(r"C:\Windows\Fonts\seguisym.ttf", int(size * 0.78))
    box = d.textbbox((0, 0), KNIGHT, font=font)
    w, h = box[2] - box[0], box[3] - box[1]
    x, y = (size - w) / 2 - box[0], (size - h) / 2 - box[1]
    shadow = int(size * 0.012)
    d.text((x + shadow, y + shadow * 2), KNIGHT, font=font, fill=(40, 55, 28, 160))
    d.text((x, y), KNIGHT, font=font, fill=LIGHT, stroke_width=int(size * 0.012), stroke_fill=(30, 40, 22))
    return img


def main() -> None:
    img = draw()
    img.save(HERE / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    img.resize((128, 128), Image.LANCZOS).save(PROJECT / "chessreview" / "app" / "ui" / "icon.png")
    print("icon written")


if __name__ == "__main__":
    main()
