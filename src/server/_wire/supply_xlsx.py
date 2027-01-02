"""Local supply registers for hosts without a spreadsheet service."""
from decimal import Decimal
import json
from pathlib import Path
import sys

import xlsxwriter

DATES = set(("Выдана|План передачи|Действует с|Покупка|Монтаж|План паспорта|Получен|Проверен|Принят|"
             "Выдан|Дата решения|Открыт|Срок ответа|Ответ|Закрыт|Проверено|Получено|"
             "Исполнено|Открыто|Закрыто|Осмотр|Устранено|Подтверждено|Лист OP|План|Паспорт принят").split("|"))
NUMBERS = {"Изделий", "Лист", "Страница", "X, м", "Y, м", "Z, м", "X факт, м", "Y факт, м", "Z факт, м", "ТО, мес.", "Страница OP"}


def write_book(path, tables):
    # Treat user-supplied values literally. Only the calculated ratio is a formula.
    options = {"strings_to_formulas": False, "strings_to_urls": False}
    with xlsxwriter.Workbook(path, options) as book:
        formats = {}
        for index, (name, rows) in enumerate(tables.items(), 1):
            titles = rows[0]
            width = len(titles)
            if not width or len(rows) < 2 or any(len(r) != width for r in rows):
                raise ValueError("Invalid worksheet dimensions")
            sheet = book.add_worksheet(name)
            sheet.freeze_panes(1, 1)
            sheet.set_row(0, 30)
            if sheet.add_table(0, 0, len(rows) - 1, width - 1, {
                "name": f"SheetData{index}", "style": "Table Style Light 9",
                "columns": [{"header": c} for c in titles],
            }) != 0:
                raise ValueError("Invalid worksheet headers")
            wrap = False
            for col, label in enumerate(titles):
                date = name != "Срезы" and (label in DATES or (label == "Срок" and name != "Требования"))
                number = label in NUMBERS and name != "Осмотры 02"
                ratio = name == "Срезы" and col == 10
                length = max(len(str(r[col])) + 3 for r in rows)
                sheet.set_column(col, col, max(16, len(label)+6) if date else max(13, min(63, length*1.15)))
                wrap |= length > 57
                key = ("0.0%" if ratio else "yyyy-mm-dd" if date else "General", length > 57)
                if key not in formats:
                    formats[key] = book.add_format({"valign": "vcenter", "num_format": key[0],
                                                    "text_wrap": key[1], "font_color": "#16334A"})
                for line, row in enumerate(rows[1:], 1):
                    v = row[col]
                    if ratio:
                        n = line + 1
                        cached = float(row[6])/float(row[4]) if float(row[4]) else ""
                        rc = sheet.write_formula(line, col, f'=IF(E{n}=0,"",G{n}/E{n})', formats[key], cached)
                    else:
                        if v == "" or v is None:
                            v = None
                        elif date or number:
                            v = Decimal(str(v))
                        rc = sheet.write(line, col, v, formats[key])
                    if rc:
                        raise ValueError("Value cannot be written without loss")
            for line in range(1, len(rows)):
                sheet.set_row(line, 45 if wrap else 22)


def generate(root, project):
    if project not in ("NPS", "KOT") or (root / project / "SHA256SUMS.txt").exists():
        raise ValueError("Expected an unsealed training project")
    (root / "previews").mkdir(exist_ok=True)
    for suffix, filename in (("current", "Supply.xlsx"), ("V01-register", "V01/Register.xlsx"),
                             ("V02-register", "V02/Register.xlsx")):
        data = json.loads((root / f"{project}-{suffix}.json").read_bytes())
        write_book(root / project / "Supply" / filename, data)


if __name__ == "__main__" and sys.argv[1:] != ["--check"]:
    generate(Path(sys.argv[1]), sys.argv[2])
