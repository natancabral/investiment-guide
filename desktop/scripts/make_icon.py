"""Gera build/icon.png (1024 px), os tamanhos do Linux em build/icons/ e src/icon.png (ícone da janela no Linux). Rodar: uv run --project ../analyzer python scripts/make_icon.py"""

from pathlib import Path

from PIL import Image, ImageDraw

S = 4096  # desenha em 4x e reduz, para suavizar as bordas
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle((400, 400, S - 400, S - 400), radius=740, fill=255)
top, bottom = (124, 84, 214), (67, 17, 147)
grad = Image.new("RGBA", (S, S))
draw = ImageDraw.Draw(grad)
for y in range(S):
    t = y / S
    draw.line([(0, y), (S, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(top, bottom, strict=True)) + (255,))
img.paste(grad, (0, 0), mask)


def stroke(points, width=250):
    d = ImageDraw.Draw(img)
    d.line(points, fill="white", width=width, joint="curve")
    for x, y in points:
        d.ellipse((x - width / 2, y - width / 2, x + width / 2, y + width / 2), fill="white")


stroke([(1000, 2700), (1650, 2050), (2130, 2530), (3060, 1500)])
stroke([(2500, 1450), (3100, 1450), (3100, 2050)])
out = Path(__file__).resolve().parents[1] / "build" / "icon.png"
img.resize((1024, 1024), Image.LANCZOS).save(out)
# Linux: o tema hicolor procura até 512 px; 1024 sozinho deixa o app sem ícone no menu e na barra
for size in (16, 24, 32, 48, 64, 128, 256, 512):
    (out.parent / "icons").mkdir(exist_ok=True)
    img.resize((size, size), Image.LANCZOS).save(out.parent / "icons" / f"{size}x{size}.png")
img.resize((512, 512), Image.LANCZOS).save(out.parents[1] / "src" / "icon.png")
print(out)
