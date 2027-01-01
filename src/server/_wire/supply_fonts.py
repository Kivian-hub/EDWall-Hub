# EDWall contributors, Apache-2.0. Adapted for in-package exchange.
"""Select installed regular and bold faces with Cyrillic support for supply PDFs."""
import os
from pathlib import Path


def font_pair(roots=None):
    if roots is None:
        ttf = Path("/usr/share/fonts/truetype")
        roots = [
            Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
            ttf / "liberation2", ttf / "liberation", ttf / "dejavu",
        ]
    for root in roots:
        for regular, bold in (
            ("arial.ttf", "arialbd.ttf"),
            ("LiberationSans-Regular.ttf", "LiberationSans-Bold.ttf"),
            ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
        ):
            if (root / regular).is_file() and (root / bold).is_file():
                return root / regular, root / bold
    raise RuntimeError("Supply PDFs require TrueType Arial, Liberation Sans or DejaVu Sans with a bold face")
