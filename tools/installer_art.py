"""Make the installer's side picture (welcome / finish page) and header picture.

    python tools/installer_art.py

Dark like the app (#141820 with a gold line), the app icon and the name. Text font: Nanum Square Round (OFL),
drawn into the picture at build time only. Writes installer/welcome.bmp (164 x 314) and installer/header.bmp
(150 x 57), the sizes NSIS Modern UI expects.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
ICON = ROOT / 'app' / 'poe2coach' / 'assets' / 'poe2-coach-64.png'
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
    icon = Image.open(ICON).convert('RGBA')
    w = gradient(164, 314)
    d = ImageDraw.Draw(w)
    w.paste(icon, ((164 - 64) // 2, 70), icon)
    d.text((82, 160), 'POE2 코치', font=ImageFont.truetype(FONT, 22), fill=FG, anchor='mm')
    d.text((82, 188), '개인용 팬 도구', font=ImageFont.truetype(FONT, 11), fill=DIM, anchor='mm')
    d.line([(40, 206), (124, 206)], fill=GOLD, width=1)
    d.rectangle([(160, 0), (163, 313)], fill=GOLD)
    w.save(ROOT / 'installer' / 'welcome.bmp')
    h = Image.new('RGB', (150, 57), BG)
    small = icon.resize((40, 40), Image.LANCZOS)
    h.paste(small, (102, 8), small)
    ImageDraw.Draw(h).line([(0, 56), (150, 56)], fill=GOLD)
    h.save(ROOT / 'installer' / 'header.bmp')
    print('ok')


if __name__ == '__main__':
    main()
