"""Start the installed loopback project or open the official one-time provisioning window."""
import ctypes
import os
from pathlib import Path
import re
import subprocess
import sys

APP = Path(__file__).resolve().parents[1]
PROJECTS = APP / ".local" / "Projects"
SETUPS = {"Supply": "setup_supply.py", "Exchange": "setup_reports.py", "Analytics": "setup_reports.py"}
INVENTORY = "SHA256SUMS.txt"


def select_file(title, pattern, folder=None):
    """Let the operator select an existing file without changing the working directory."""
    from ctypes import wintypes as w

    class OpenFileName(ctypes.Structure):
        _fields_ = [
            ("size", w.DWORD), ("owner", w.HWND), ("instance", w.HINSTANCE),
            ("filters", w.LPCWSTR), ("custom", w.LPWSTR), ("maxCustom", w.DWORD),
            ("index", w.DWORD), ("file", w.LPWSTR), ("maxFile", w.DWORD),
            ("short", w.LPWSTR), ("maxShort", w.DWORD), ("folder", w.LPCWSTR),
            ("title", w.LPCWSTR), ("flags", w.DWORD), ("offset", w.WORD),
            ("extension", w.WORD), ("default", w.LPCWSTR), ("data", w.LPARAM),
            ("hook", ctypes.c_void_p), ("template", w.LPCWSTR), ("reserved", ctypes.c_void_p),
            ("reserved2", w.DWORD), ("extended", w.DWORD),
        ]

    path = ctypes.create_unicode_buffer(32768)
    dialog = OpenFileName()
    dialog.size = ctypes.sizeof(dialog)
    dialog.title = title
    dialog.filters = f"{pattern}\0{pattern}\0\0"
    dialog.index = 1
    dialog.file = ctypes.cast(path, w.LPWSTR)
    dialog.maxFile = len(path)
    dialog.folder = str(folder) if folder else None
    dialog.flags = 0x80000 | 0x1000 | 0x800 | 0x8 | 0x4  # Explorer, existing file and path, no chdir
    library = ctypes.WinDLL("comdlg32", winmode=0x800)
    if not library.GetOpenFileNameW(ctypes.byref(dialog)):
        if library.CommDlgExtendedError():
            raise OSError("dialog")
        raise SystemExit(0)
    return Path(path.value).resolve(strict=True)


def existing(folder, file):
    path = file.resolve(strict=True)
    if path.parent != folder or not path.is_file() or path.suffix != ".sqlite3":
        raise ValueError("project")
    return path


def setup_files(kind, inventory, folder, review=None):
    inventory = inventory.resolve(strict=True)
    source = inventory.parent
    if (kind not in SETUPS or inventory.name != INVENTORY or not inventory.is_file()
            or not re.fullmatch("[A-Za-z][A-Za-z0-9-]{0,23}", source.name)):
        raise ValueError("inventory")
    if kind != "Supply" and source.name not in {"NPS", "KOT"}:
        raise ValueError("training project")
    database = folder / f"{source.name}-{kind}.sqlite3"
    if os.path.lexists(database):
        raise FileExistsError(database)
    args = [str(APP / "scripts" / SETUPS[kind]), str(source)]
    if kind == "Analytics":
        if not review:
            raise ValueError("review")
        review = review.resolve(strict=True)
        if review.name != "index.json" or review.parent.name != source.name or not review.is_file():
            raise ValueError("review")
        args.append(str(review.parent))
    args.append(str(database))
    if kind == "Exchange":
        args.append("--dispatch")
    return database, args


def launch(args, setup=False):
    command = [sys.executable, "-X", "utf8", "-B", "-u", *args]
    with subprocess.Popen(command, cwd=APP, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          text=True, encoding="utf-8") as child:
        try:
            first = child.stdout.readline().strip()
            url = first.split(" ")[-1]
            if not re.fullmatch(r"http://127[.]0[.]0[.]1:[0-9]{1,5}/?", url):
                raise OSError("startup")
            if setup:
                value = child.stdout.readline().strip()
                if not re.fullmatch(r"Code [a-zA-Z0-9_-]{32}", value):
                    raise OSError("setup")
                print("Скопируйте код ниже в окно подготовки. Никому не передавайте код.")
                print("Copy the code below into the setup window. Keep the code private.")
                print(value[5:], flush=True)
                del value
            else:
                print("Адрес для входа на этом ПК / Sign in on this PC", url)
                print("Остановить сервер / Stop the server   Ctrl+C", flush=True)
            os.startfile(url)
            for _ in child.stdout:
                pass
            if child.wait():
                raise OSError("interrupted")
        finally:
            if child.poll() is None:
                child.terminate()


def main(kind):
    PROJECTS.mkdir(parents=True, exist_ok=True)
    if PROJECTS.resolve() != PROJECTS:
        raise ValueError("folder")
    if kind == "Open":
        chosen = select_file("Открыть проект Hub / Open a Hub project", "*.sqlite3", PROJECTS)
        db = existing(PROJECTS, chosen)
    else:
        inventory = select_file("Опись исходных данных / Project inventory", INVENTORY)
        review = select_file("Опись проверок / Review index", "index.json") if kind == "Analytics" else None
        db, args = setup_files(kind, inventory, PROJECTS, review)
        launch(args, setup=True)
        existing(PROJECTS, db)
    launch(["-m", "server", "--database", str(db), "serve", "--port", "0"])


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except KeyboardInterrupt:
        pass
    except FileExistsError:
        sys.exit("Проект уже создан. Откройте Open Project.cmd. / Project exists. Run Open Project.cmd.")
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        sys.exit("Проверьте опись, выбранный проект и право записи. Распакуйте архив полностью.\n"
                 "Check the inventory, project and write access. Extract the entire archive.")
