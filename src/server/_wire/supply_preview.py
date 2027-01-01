# EDWall contributors, Apache-2.0. Adapted for in-package exchange.
"""Local thumbnail of the first five rows and columns read back from an issued sheet."""
from PIL import Image, ImageDraw, ImageFont
from .supply_fonts import font_pair


def preview(path, rows):
    regular, bold = (ImageFont.truetype(str(face), 15) for face in font_pair())
    data = [row[:5] for row in rows[:5]]
    widths = [max(116, min(320, int(max(bold.getlength(str(row[i])) for row in data if i < len(row)))+30))
              for i in range(max(map(len, data)))]
    image = Image.new("RGB", (sum(widths), len(data)*40), "white")
    canvas = ImageDraw.Draw(image)
    for y, row in enumerate(data):
        top = y * 40
        left = 0
        font = regular if y else bold
        for width, value in zip(widths, row):
            background = ("#F1F7FA" if y % 2 else "white") if y else "#15425A"
            canvas.rectangle((left, top, left+width-1, top+39), fill=background, outline="#CBDBE3")
            text = str(value).replace("\n", " ")
            if font.getlength(text) > width-20:
                text = text[:60]
                while text and font.getlength(text+"…") > width-20:
                    text = text[:-1]
                text += "…"
            canvas.text((left+10, top+20), text, anchor="lm", font=font, fill="#16334A" if y else "white")
            left += width
    image.save(path)
