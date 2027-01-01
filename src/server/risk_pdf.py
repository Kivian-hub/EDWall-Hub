"""Optional two-page export from a freshly authorized risk briefing."""

import base64
import io
from pathlib import Path
from urllib.parse import urlencode

from .assignments import allowed


def font():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    name = "HubBrief"
    if name in pdfmetrics.getRegisteredFontNames():
        return name
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
    ):
        if Path(path).is_file():
            pdfmetrics.registerFont(TTFont(name, path))
            return name
    raise ValueError("A Cyrillic-capable TrueType font is required")


def render(view, user, lang, origin):
    """No client-provided image, text, link destination or project data."""
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.lib.utils import ImageReader
    from reportlab.lib.colors import HexColor

    allowed(lang in {"ru", "en"} and view.get("image") and view["spec"]["group"] == "section")
    rows = view["rows"]
    allowed(
        rows
        and all(
            row["fields"].get("risk") == 1
            and row["fields"]["status"] == "approved"
            and row["fields"]["source"] == "History / Risks"
            for row in rows
        )
    )
    target = next(r for r in rows if r["fields"].get("modelPreview"))
    facts = target["fields"]
    language = lambda en, ru: ru if lang == "ru" else en
    label = language("Risks by discipline", "Риски по разделам")
    result = io.BytesIO()
    page = Canvas(result, pagesize=(842, 595), invariant=1)
    page.setTitle(view["spec"]["name"])
    face = font()

    def text(x, y, value, size=12, color="#193436", width=750):
        clean = " ".join(str(value).split())
        page.setFillColor(HexColor(color))
        page.setFont(face, min(size, size * width / max(1, page.stringWidth(clean, face, size))))
        page.drawString(x, y, clean)

    def header(title, index):
        page.setFillColor(HexColor("#123d39"))
        page.rect(0, 517, 842, 78, fill=1, stroke=0)
        text(
            42,
            562,
            "EDWall   /   " + view["project"] + "   /   " + language("Risk review", "Обзор рисков"),
            12,
            "#c6e6ce",
        )
        text(42, 532, title, 20, "#ffffff", 680)
        text(750, 542, str(index) + " / 2", 14, "#ffffff")
        text(
            42,
            488,
            language("As of", "На дату")
            + "  "
            + view["spec"]["date"]
            + "     ·     "
            + language("Recipient", "Адресат")
            + "  "
            + user
            + "     ·     "
            + language("Records", "Записей")
            + "  "
            + str(len(rows)),
        )
        text(42, 21, "Hub    /    " + view["id"], 8, "#456267")

    header(view["spec"]["name"], 1)
    text(42, 453, language("Basis · Discipline · Risk register", "Основание · Раздел · Реестр рисков"))
    text(42, 410, label, 20)
    groups = view["groups"]
    allowed(0 < len(groups) <= 30)
    most = max(item["count"] for item in groups)
    step = min(38, 340 / len(groups))
    for i, g in enumerate(groups):
        top = 376 - i * step
        text(42, top, g["group"], min(14, step * 0.74), width=155)
        page.setFillColor(HexColor("#147965"))
        page.rect(206, top - 2, 510 * g["count"] / most, step * 0.61, stroke=0, fill=1)
        text(738, top, g["count"], min(14, step * 0.74))
    page.showPage()
    header(language("Source and model", "Источник и модель"), 2)
    text(42, 460, "  ·  ".join([facts["id"], facts["package"], facts["owner"], facts["due"]]))
    image = ImageReader(io.BytesIO(base64.b64decode(view["image"], validate=True)))
    page.drawImage(image, 42, 100, 755, 345, preserveAspectRatio=True, mask="auto")
    text(42, 78, facts.get("modelRevision", "") + "   SHA-256   " + facts["modelPreview"], 10)
    text(42, 48, language("Open source", "К источнику"), 14, "#006252")
    link = (
        origin
        + "/?"
        + urlencode(dict(lang=lang, project=view["project"]))
        + "#"
        + urlencode(dict(report=view["id"], ref=target["ref"]))
    )
    page.linkURL(link, (42, 42, 190, 64), relative=0)
    page.showPage()
    page.save()
    return result.getvalue()
