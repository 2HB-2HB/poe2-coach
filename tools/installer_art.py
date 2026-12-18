"""Make the installer's side picture (welcome / finish page) and header picture.

    python tools/installer_art.py

Dark like the app (#141820 with a gold line), the app icon and the name. Text font: Nanum Square Round (OFL),
drawn into the picture at build time only. Writes installer/welcome.bmp and installer/header.bmp at 3x the
size NSIS Modern UI expects (164 x 314, 150 x 57): NSIS stretches them to the page, so at 150-200 % Windows scaling
they are scaled down (sharp) instead of up (blurry). The icon comes from the 256 px image in the .ico.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
ICON = ROOT / 'app' / 'poe2coach' / 'assets' / 'poe2-coach.ico'
K = 3
FONT = '/usr/share/fonts/truetype/nanum/NanumSquareRoundB.ttf'
BG, BG2, GOLD, FG, DIM = (20, 24, 32), (32, 38, 52), (227, 199, 90), (232, 215, 168), (150, 156, 170)


def gradient(w, h):
    im = Image.new('RGB', (w, h), BG)
    d = ImageDraw.Draw(im)
    for y in range(h):
        t = y / max(1, h - 1)
        d.line([(0, y), (w, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(BG2, BG)))
    return im


def main():
    ico = Image.open(ICON)
    ico.size = (256, 256)
    icon = ico.convert('RGBA')
    w = gradient(164 * K, 314 * K)
    d = ImageDraw.Draw(w)
    big = icon.resize((64 * K, 64 * K), Image.LANCZOS)
    w.paste(big, ((164 - 64) * K // 2, 70 * K), big)
    d.text((82 * K, 160 * K), 'POE2 코치', font=ImageFont.truetype(FONT, 22 * K), fill=FG, anchor='mm')
    d.text((82 * K, 188 * K), '개인용 팬 도구', font=ImageFont.truetype(FONT, 11 * K), fill=DIM, anchor='mm')
    d.line([(40 * K, 206 * K), (124 * K, 206 * K)], fill=GOLD, width=K)
    d.rectangle([(160 * K, 0), (164 * K - 1, 314 * K - 1)], fill=GOLD)
    w.save(ROOT / 'installer' / 'welcome.bmp')
    h = Image.new('RGB', (150 * K, 57 * K), BG)
    small = icon.resize((40 * K, 40 * K), Image.LANCZOS)
    h.paste(small, (102 * K, 8 * K), small)
    ImageDraw.Draw(h).rectangle([(0, 56 * K), (150 * K, 57 * K - 1)], fill=GOLD)
    h.save(ROOT / 'installer' / 'header.bmp')
    print('ok')


if __name__ == '__main__':
    main()
