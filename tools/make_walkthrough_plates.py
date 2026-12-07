#!/usr/bin/env python3
"""Generate the walkthrough's original 1990s browser illustration."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def main():
    image = Image.new('RGB', (1600, 1000), '#a7a59d')
    draw = ImageDraw.Draw(image)
    fonts = {size: ImageFont.load_default(size=size) for size in (21, 25, 29, 34, 45, 88)}
    for face in ('/System/Library/Fonts/Times.ttc',
                 '/usr/share/fonts/truetype/liberation2/LiberationSerif-Regular.ttf'):
        if Path(face).is_file():
            fonts[88] = ImageFont.truetype(face, 88)
            break

    def label(x, y, text, size, ink='#1b222a'):
        draw.text((x, y), text, font=fonts[size], fill=ink, anchor='lt')

    def bevel(bounds, fill, pressed=False):
        x0, y0, x1, y1 = bounds
        high, low = ('#5c5e5f', '#f9f7ef') if pressed else ('#f9f7ef', '#5c5e5f')
        draw.rectangle(bounds, fill=fill)
        draw.line([(x0, y1), (x0, y0), (x1, y0)], fill=high, width=4)
        draw.line([(x1, y0), (x1, y1), (x0, y1)], fill=low, width=4)

    bevel((1, 1, 1598, 998), '#c2c0b7')
    draw.rectangle((11, 11, 1588, 87), fill='#213a73')
    draw.rectangle((27, 30, 60, 64), fill='#e3bb6e')
    draw.rectangle((35, 38, 52, 56), fill='#213a73')
    label(80, 27, 'Portfolio.html  -  Navigator', 45, '#ffffff')
    for x in (1405, 1465, 1525):
        bevel((x, 25, x + 49, 71), '#c2c0b7')
    draw.line((1419, 58, 1441, 58), fill='#1b222a', width=4)
    draw.rectangle((1479, 39, 1500, 58), outline='#1b222a', width=3)
    draw.line((1540, 39, 1560, 59), fill='#1b222a', width=3)
    draw.line((1560, 39, 1540, 59), fill='#1b222a', width=3)

    label(34, 104, 'File     Edit     View     Go     Bookmarks     Help', 29)
    for i, text in enumerate(('Back', 'Forward', 'Reload', 'Home')):
        x = 26 + i * 154
        bevel((x, 151, x + 138, 216), '#c2c0b7')
        label(x + 15, 170, text, 25)
    label(656, 172, 'Location:', 25)
    bevel((787, 153, 1571, 213), '#faf9f4', pressed=True)
    label(808, 171, 'http://www.example.net/~me/', 25)
    bevel((24, 236, 1571, 917), '#f7f4e8', pressed=True)

    label(86, 274, 'PERSONAL HOME PAGE', 25, '#6c5e49')
    draw.line((88, 330, 1504, 330), fill='#ac9e80', width=4)
    label(86, 373, 'Welcome to my website.', 88)
    label(91, 497, 'A little about me, what I make, and what I write.', 34)
    for i, text in enumerate(('About me', 'Selected projects', 'Writing archive')):
        y = 590 + i * 77
        draw.rectangle((93, y + 8, 105, y + 20), fill='#213a73')
        label(131, y, text, 34, '#152c88')
        width = round(draw.textlength(text, font=fonts[34]))
        draw.line((131, y + 40, 131 + width, y + 40), fill='#152c88', width=3)
    draw.line((87, 840, 1505, 840), fill='#ac9e80', width=3)
    label(91, 864, 'LAST UPDATED: 1998', 21, '#6c5e49')
    bevel((26, 936, 1254, 975), '#cfcdc4', pressed=True)
    label(39, 943, 'Document: Done.', 21)
    bevel((1274, 936, 1571, 975), '#cfcdc4', pressed=True)
    label(1291, 943, '1 DOCUMENT', 21)

    output = Path(__file__).resolve().parents[1] / 'assets/walkthrough'
    output.mkdir(parents=True, exist_ok=True)
    image.save(output / 'period-web.png', optimize=True)


if __name__ == '__main__':
    main()
