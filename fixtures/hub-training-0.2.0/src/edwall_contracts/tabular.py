
"""Read the plain-text workbook and CSV forms produced by EDWall Standard."""
import csv
import io
import re
import zipfile
import zlib
from xml.etree import ElementTree

from tectum.contracts.validation import ContractError, MIB, limit, require

MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
BOOK_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
ZIP_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
CHUNK_SIZE = 64 * 1024
MAX_TOTAL_BYTES = 192 * MIB
MAX_ENTRY_BYTES = 64 * MIB
MAX_EXPANDED_TEXT_CHARS = 64 * 1024 * 1024


def _text(raw):
    return raw.decode("utf-8")


def _read_entry(archive, path, budget):
    chunks = []
    entry_size = 0
    with archive.open(path, "r") as stream:
        while True:
            chunk = stream.read(CHUNK_SIZE)
            if not chunk:
                break
            entry_size += len(chunk)
            limit(entry_size, MAX_ENTRY_BYTES, "standard.entry")
            budget[0] += len(chunk)
            limit(budget[0], MAX_TOTAL_BYTES, "standard.contents")
            chunks.append(chunk)
    return b"".join(chunks)


def _xml(archive, path, budget):
    data = _text(_read_entry(archive, path, budget))
    require("<!DOCTYPE" not in data and "<!ENTITY" not in data, "xlsx", "plain workbook XML")
    return ElementTree.fromstring(data)


def _workbook_text(node):
    if node is None:
        raise ContractError(locator="xlsx.cell", expected="plain text")
    text = "".join(item.text or "" for item in node.findall(MAIN + "t"))
    if not text and list(node):
        text = "".join(item.text or "" for item in node.findall(MAIN + "r/" + MAIN + "t"))
    text = re.sub(r"_x([0-9A-Fa-f]{4})_", lambda match: chr(int(match[1], 16)), text)
    text.encode("utf-8")
    return text


def _column_name(index):
    letters = ""
    while index:
        index, digit = divmod(index - 1, 26)
        letters = chr(65 + digit) + letters
    return letters


def _sheet_rows(root, strings, expanded):
    require(root.tag == MAIN + "worksheet", "xlsx.sheet")
    table = root.find(MAIN + "sheetData")
    require(table is not None, "xlsx.sheet")
    rows = []
    for i, row in enumerate(table, 1):
        require(row.tag == MAIN + "row" and row.get("r") == str(i), "xlsx.row", "contiguous row order")
        cells = []
        for j, cell in enumerate(row, 1):
            require(cell.tag == MAIN + "c" and cell.get("r") == _column_name(j) + str(i),
                    "xlsx.cell", "contiguous cell order")
            require(cell.find(MAIN + "f") is None, "xlsx.cell", "plain text without formulas")
            kind = cell.get("t")
            if kind == "s":
                index = cell.findtext(MAIN + "v", default="")
                require(re.fullmatch(r"[0-9]{1,10}", index) and int(index) < len(strings),
                        "xlsx.cell", "existing shared string")
                value = strings[int(index)]
            else:
                require(kind == "inlineStr", "xlsx.cell", "plain text storage")
                value = _workbook_text(cell.find(MAIN + "is"))
            expanded[0] += len(value)
            limit(expanded[0], MAX_EXPANDED_TEXT_CHARS, "xlsx.expandedText")
            cells.append(value)
        rows.append(cells)
    return rows


def _workbook(archive, budget):
    book = _xml(archive, "xl/workbook.xml", budget)
    rels = _xml(archive, "xl/_rels/workbook.xml.rels", budget)
    require(book.tag == MAIN + "workbook" and rels.tag == ZIP_REL + "Relationships", "xlsx.workbook")
    paths = {}
    for rel in rels:
        if rel.get("Type") != BOOK_REL.strip("{}") + "/worksheet":
            continue
        key, target = rel.get("Id"), rel.get("Target", "")
        require(key and key not in paths and rel.get("TargetMode") in (None, "Internal") and
                re.fullmatch(r"(?:/xl/)?worksheets/sheet[0-9]+\.xml", target), "xlsx.sheet", "local worksheet")
        paths[key] = target.lstrip("/") if target.startswith("/") else "xl/" + target
    sheets = book.find(MAIN + "sheets")
    require(sheets is not None and len(sheets) == len(paths) and len(set(paths.values())) == len(paths),
            "xlsx.workbook", "one local worksheet per table")
    strings = []
    if "xl/sharedStrings.xml" in archive.namelist():
        shared = _xml(archive, "xl/sharedStrings.xml", budget)
        require(shared.tag == MAIN + "sst", "xlsx.strings")
        strings = [_workbook_text(node) for node in shared.findall(MAIN + "si")]
    tables, used_paths = {}, set()
    expanded = [0]
    for sheet in sheets:
        name = sheet.get("name")
        path = paths.get(sheet.get(BOOK_REL + "id"))
        require(name and name not in tables and path and path not in used_paths, "xlsx.sheet", "unique worksheet")
        tables[name] = _sheet_rows(_xml(archive, path, budget), strings, expanded)
        used_paths.add(path)
    return tables


def read_tables(raw, file_format):
    require(file_format in ("csv", "xlsx"), "standard.format", "CSV ZIP or XLSX", "UNSUPPORTED_SCHEMA")
    limit(len(raw), 192 * MIB, "standard.file")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            entries = archive.infolist()
            limit(len(entries), 1000, "standard.entries")
            limit(sum(entry.file_size for entry in entries), 192 * MIB, "standard.contents")
            require(len({entry.filename.casefold() for entry in entries}) == len(entries),
                    "standard.files", "unique archive entries")
            require(all(not entry.flag_bits & 1 and
                        entry.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) for entry in entries),
                    "standard.files", "plain ZIP entries")
            budget = [0]
            if file_format == "xlsx":
                return _workbook(archive, budget)
            require(all(re.fullmatch(r"[A-Za-z][A-Za-z0-9]*\.csv", entry.filename) for entry in entries),
                    "standard.files", "one CSV per table")
            return {
                name.removesuffix(".csv"): list(csv.reader(
                    io.StringIO(_text(_read_entry(archive, name, budget)), newline=""), strict=True))
                for name in archive.namelist()
            }
    except ContractError:
        raise
    except (zipfile.BadZipFile, zlib.error, ElementTree.ParseError, UnicodeError, KeyError, csv.Error,
            ValueError, OSError, RuntimeError, EOFError, OverflowError):
        raise ContractError(locator="standard.file", expected="readable Standard export") from None
