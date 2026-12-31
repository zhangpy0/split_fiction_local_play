"""Locate the local Steam installation of Split Fiction using stdlib only."""
from __future__ import annotations

import os
import re
from pathlib import Path

GAME_SUBPATH = Path("steamapps/common/Split Fiction")
EXE_SUBPATH = Path("Split/Binaries/Win64/SplitFiction.exe")
FALLBACK_PATH = Path("C:/Program Files (x86)/Steam") / GAME_SUBPATH


def _steam_install_roots() -> list[Path]:
    roots: list[Path] = []
    if os.name == "nt":
        import winreg

        for hive, subkey, value_name in (
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
        ):
            try:
                with winreg.OpenKey(hive, subkey) as key:
                    value, _ = winreg.QueryValueEx(key, value_name)
                    if value:
                        roots.append(Path(str(value)))
            except OSError:
                continue
    for candidate in (
        Path("C:/Program Files (x86)/Steam"),
        Path("C:/Program Files/Steam"),
    ):
        if candidate not in roots:
            roots.append(candidate)
    return roots


def _library_roots() -> list[Path]:
    seen: set[str] = set()
    libraries: list[Path] = []

    def add(path: Path) -> None:
        norm = os.path.normcase(os.path.normpath(str(path)))
        if norm not in seen:
            seen.add(norm)
            libraries.append(path)

    for root in _steam_install_roots():
        add(root)
        vdf = root / "steamapps/libraryfolders.vdf"
        try:
            text = vdf.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for match in re.finditer(r'"path"\s+"([^"]+)"', text):
            raw = match.group(1).replace("\\\\", "\\")
            add(Path(raw))

    if os.name == "nt":
        for drive in "CDEFGHIJKL":
            candidate = Path(f"{drive}:/SteamLibrary")
            if candidate.is_dir():
                add(candidate)
    return libraries


def default_game_root() -> Path:
    """Resolve Split Fiction root: env var -> Steam libraryfolders.vdf -> fallback."""
    env_root = os.environ.get("SPLIT_FICTION_GAME_ROOT")
    if env_root:
        return Path(env_root)
    for lib in _library_roots():
        game_dir = lib / GAME_SUBPATH
        if (game_dir / EXE_SUBPATH).is_file():
            return game_dir
    return FALLBACK_PATH
