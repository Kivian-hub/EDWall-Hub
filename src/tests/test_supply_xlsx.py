import datetime

import pytest

pytest.importorskip("xlsxwriter")
reader = pytest.importorskip("openpyxl")
from server._wire.supply_xlsx import generate, write_book


def test_register_literals_and_numbers(tmp_path):
    file = tmp_path / "Поставка.xlsx"
    write_book(file, {
        "Поставка": [["Код", "Дата решения", "Изделий", "Путь", "X, м"],
                     ["=1+1", 45658, "43", "https://example.invalid/", "79.79"]],
        "Срезы": [[f"Колонка {i}" for i in range(11)],
                  [""] * 4 + [4, "", 3] + [""] * 4,
                  [""] * 4 + [0, "", 0] + [""] * 4],
    })
    book = reader.load_workbook(file)
    a, b, c, d, x = book["Поставка"][2]
    assert a.data_type == "s" and a.value == "=1+1"
    assert b.value == datetime.datetime(2025, 1, 1)
    assert c.value == 43
    assert x.value == 79.79
    assert d.hyperlink is None and d.value == "https://example.invalid/"
    assert book["Срезы"]["K2"].data_type == "f"
    cached = reader.load_workbook(file, data_only=True)
    assert cached["Срезы"]["K2"].value == 0.75
    assert cached["Срезы"]["K3"].value is None


def test_reject_overwriting_sealed_project_or_invalid_data(tmp_path):
    (tmp_path / "NPS").mkdir()
    (tmp_path / "NPS" / "SHA256SUMS.txt").touch()
    for project in ("NPS", "../KOT"):
        with pytest.raises(ValueError):
            generate(tmp_path, project)
    with pytest.raises(ValueError):
        write_book(tmp_path / "Book.xlsx", {"Список": [["Тег"], ["A", "B"]]})
