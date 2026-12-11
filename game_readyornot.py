"""Ready or Not support for Mod Organizer 2 (basic_games).

Install: copy this file into <MO2>/plugins/basic_games/games/ and restart MO2.

A mod's root folder maps onto <game>/ReadyOrNot, so every kind of mod is handled
by MO2 itself:

    Content/Paks/~mods      pak mods (.pak/.ucas/.utoc)
    Content/Paks/LogicMods  UE4SS blueprint mods
    Content/FMOD/Desktop    audio banks
    Content/Movies, Splash  videos and the splash image
    Config                  difficulties and other loose config
    Binaries/Win64         UE4SS, ReShade and other DLL based tools
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
import winreg
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

import mobase
from PyQt6.QtCore import QDir, QFileInfo, qInfo, qWarning

from ..basic_features import BasicLocalSavegames
from ..basic_game import BasicGame

# --------------------------------------------------------------------------------------
# Mod layout (pure functions, no MO2 involved)
# --------------------------------------------------------------------------------------

_PAK_SUFFIXES = (".pak", ".ucas", ".utoc", ".sig")
_PROXY_DLLS = {
    "dwmapi.dll",
    "dxgi.dll",
    "d3d11.dll",
    "d3d12.dll",
    "dinput8.dll",
    "version.dll",
    "winmm.dll",
    "winhttp.dll",
    "xinput1_3.dll",
}
_DOC_SUFFIXES = (".txt", ".md", ".pdf", ".url", ".png", ".jpg", ".jpeg", ".webp")

# Folder name found in an archive -> where it belongs, relative to <game>/ReadyOrNot.
_ANCHORS: dict[str, tuple[str, ...]] = {
    "content": ("Content",),
    "binaries": ("Binaries",),
    "config": ("Config",),
    "plugins": ("Plugins",),
    "paks": ("Content", "Paks"),
    "~mods": ("Content", "Paks", "~mods"),
    "logicmods": ("Content", "Paks", "LogicMods"),
    "movies": ("Content", "Movies"),
    "fmod": ("Content", "FMOD"),
    "win64": ("Binaries", "Win64"),
    "ue4ss": ("Binaries", "Win64", "ue4ss"),
    "difficulties": ("Config", "Difficulties"),
}
# Game files that mods replace one by one and often ship with no folders at all.
_LOOSE_SUFFIXES: dict[str, tuple[str, ...]] = {
    ".bank": ("Content", "FMOD", "Desktop"),  # Audio.
    ".mp4": ("Content", "Movies"),
}
# By exact name only: other images in an archive are previews.
_LOOSE_NAMES: dict[str, tuple[str, ...]] = {"splash.bmp": ("Content", "Splash")}
_PROJECT_DIR = "readyornot"
_UE4SS_MODS = ("Binaries", "Win64", "ue4ss", "Mods")

Parts = tuple[str, ...]


def _log(sink: Callable[[str], None], message: str) -> None:
    # PyQt6 only takes ASCII here, and localized Windows errors or mod names are not.
    text = f"Ready or Not: {message}"
    sink(text.encode("ascii", "backslashreplace").decode())


def _is_anchor(part: str) -> bool:
    low = part.casefold()
    return low == _PROJECT_DIR or low in _ANCHORS


def _has_anchor(parts: Iterable[str]) -> bool:
    return any(_is_anchor(p) for p in parts)


def _ue4ss_mod_dirs(files: list[Parts]) -> set[Parts]:
    """Folders that look like a UE4SS mod and are not already placed in a game folder."""
    found: set[Parts] = set()
    for parts in files:
        low = [p.casefold() for p in parts]
        for i in range(len(parts) - 1):
            lua = low[i] == "scripts" and low[-1].endswith(".lua")
            native = low[i] == "dlls" and low[-1] == "main.dll"
            if (lua or native) and not _has_anchor(parts[:i]):
                found.add(tuple(low[:i]))
                break
    return found


def _proxy_dirs(files: list[Parts]) -> set[Parts]:
    return {
        tuple(p.casefold() for p in parts[:-1])
        for parts in files
        if parts[-1].casefold() in _PROXY_DLLS and not _has_anchor(parts[:-1])
    }


def _route_one(
    parts: Parts, mod_dirs: set[Parts], proxy_dirs: set[Parts]
) -> tuple[Parts, Parts] | None:
    """Return (wrapper folders to drop, destination), or None for unrecognised files."""
    low = tuple(p.casefold() for p in parts)
    name = parts[-1]
    suffix = os.path.splitext(low[-1])[1]
    dirs = parts[:-1]

    # Files next to a proxy DLL (UE4SS, ReShade...) live in Binaries/Win64.
    for i in range(len(dirs), -1, -1):
        if low[:i] in proxy_dirs:
            # Readmes beside the DLL are not part of the tool; subfolders are.
            readme = i == len(dirs) and suffix in _DOC_SUFFIXES
            if not (_has_anchor(dirs[i:]) or readme or suffix in _PAK_SUFFIXES):
                return parts[:i], ("Binaries", "Win64", *parts[i:])
            break

    # Loose UE4SS mod folders ("MyMod/Scripts/main.lua" or "Mods/MyMod/...").
    for i in range(len(dirs), -1, -1):
        if low[:i] in mod_dirs:
            if i == 0:
                return None  # The mod folder name is missing: manual install.
            start = i - 1
            wrapper = start - 1 if start and low[start - 1] == "mods" else start
            return parts[:wrapper], (*_UE4SS_MODS, *parts[start:])
    for i, part in enumerate(low[:-1]):
        if part == "mods" and not _has_anchor(dirs[:i]):
            if any(d[: i + 1] == low[: i + 1] for d in mod_dirs):
                return parts[:i], (*_UE4SS_MODS, *parts[i + 1 :])

    for i, part in enumerate(low[:-1]):
        if part == _PROJECT_DIR:
            rest = parts[i + 1 :]
            inner = _route_one(rest, set(), set())
            return parts[:i], inner[1] if inner else rest
        if part in _ANCHORS:
            return parts[:i], (*_ANCHORS[part], *parts[i + 1 :])

    if suffix in _PAK_SUFFIXES:
        return dirs, ("Content", "Paks", "~mods", name)
    if low[-1].endswith("difficulty.ini"):
        return dirs, ("Config", "Difficulties", name)
    folder = _LOOSE_NAMES.get(low[-1]) or _LOOSE_SUFFIXES.get(suffix)
    if folder:
        return dirs, (*folder, name)
    return None


def route_files(paths: Iterable[str]) -> dict[str, str] | None:
    """Map every file of a mod to its place under <game>/ReadyOrNot.

    Args:
        paths: file paths relative to the mod root, using "/".

    Returns:
        {source: destination}, or None if the layout cannot be decided safely
        (nothing recognised, several variants to choose from, FOMOD...).
    """
    sources = list(paths)
    files = [tuple(p.split("/")) for p in sources]
    if any(p.casefold().endswith("fomod/moduleconfig.xml") for p in sources):
        return None

    mod_dirs = _ue4ss_mod_dirs(files)
    proxy_dirs = _proxy_dirs(files)
    routed = [_route_one(parts, mod_dirs, proxy_dirs) for parts in files]

    wrappers = {tuple(p.casefold() for p in r[0]) for r in routed if r}
    if len(wrappers) != 1:
        return None
    wrapper = next(iter(wrappers))

    result: dict[str, str] = {}
    taken: set[str] = set()
    for source, parts, target in zip(sources, files, routed):
        if target:
            dest = "/".join(target[1])
        else:
            # Readmes and the like: just drop the wrapper folder.
            inside = tuple(p.casefold() for p in parts[: len(wrapper)]) == wrapper
            dest = "/".join(parts[len(wrapper) :] if inside else parts)
        if dest.casefold() in taken:
            return None
        taken.add(dest.casefold())
        result[source] = dest
    return result


def is_identity(plan: dict[str, str]) -> bool:
    return all(src.casefold() == dst.casefold() for src, dst in plan.items())


# --------------------------------------------------------------------------------------
# Disk helpers
# --------------------------------------------------------------------------------------


def _walk(root: Path) -> Iterator[str]:
    """Relative paths ("/" separated) of the files under root."""
    for current, _, names in os.walk(root):
        rel = os.path.relpath(current, root).replace(os.sep, "/")
        prefix = "" if rel == "." else rel + "/"
        for name in names:
            yield prefix + name


def _prune_empty(root: Path) -> None:
    for current, _, _ in os.walk(root, topdown=False):
        if Path(current) != root:
            try:
                os.rmdir(current)
            except OSError:
                pass  # Not empty.


def normalize_mod_folder(root: Path) -> bool:
    """Fix the layout of an installed mod (installers such as FOMOD skip the checker).

    Returns True if something moved.
    """
    files = [f for f in _walk(root) if f.casefold() != "meta.ini"]
    plan = route_files(files)
    if plan is None or is_identity(plan):
        return False
    moves = [(s, d) for s, d in plan.items() if s.casefold() != d.casefold()]
    staying = {s.casefold() for s, d in plan.items() if s.casefold() == d.casefold()}
    if any(d.casefold() in staying for _, d in moves):
        return False

    # Two steps, so a destination can safely reuse the name of another source.
    staging = root / "__mo2_staging__"
    staging.mkdir()
    for index, (source, _) in enumerate(moves):
        os.replace(root / source, staging / str(index))
    _prune_empty(root)
    for index, (_, dest) in enumerate(moves):
        (root / dest).parent.mkdir(parents=True, exist_ok=True)
        os.replace(staging / str(index), root / dest)
    _prune_empty(root)
    if staging.exists():
        staging.rmdir()
    return True


# --------------------------------------------------------------------------------------
# Pak load order
# --------------------------------------------------------------------------------------

_ORDER_PREFIX = "mo2_"


def _is_order_dir(name: str) -> bool:
    digits = name[len(_ORDER_PREFIX) :]
    return name.casefold().startswith(_ORDER_PREFIX) and digits.isdigit()


def apply_pak_order(mods: list[Path], game_paks: Path) -> int:
    """Make the mod priority decide which pak wins.

    Unreal ignores MO2 priority: between paks of the same kind the one with the
    greatest path wins. Each mod's paks in Content/Paks/~mods are therefore moved
    into ~mods/mo2_NNNN, NNNN growing with priority.

    Args:
        mods: active mod folders, lowest priority first.
        game_paks: the real <game>/ReadyOrNot/Content/Paks/~mods folder.

    Returns:
        Number of files moved.
    """
    # Same pak name in several mods = MO2 file conflict: keep them on one path so
    # that only the highest priority one is visible.
    groups: dict[str, list[tuple[Path, str, str]]] = {}
    order: dict[str, int] = {}
    for index, mod in enumerate(mods):
        base = mod / "Content" / "Paks" / "~mods"
        if not base.is_dir():
            continue
        # Unnumbered copies first: after a "Merge" update they are the new files.
        found: dict[str, tuple[str, list[str]]] = {}
        for rel in sorted(_walk(base), key=lambda r: _is_order_dir(r.split("/")[0])):
            if rel.casefold().endswith(".mohidden"):
                continue  # The game never loads it.
            parts = rel.split("/")
            if len(parts) > 1 and _is_order_dir(parts[0]):
                parts = parts[1:]
            clean = "/".join(parts).casefold()
            if clean in found:  # Outdated copy: hide it, or both would be loaded.
                os.replace(base / rel, base / (rel + ".mohidden"))
            else:
                found[clean] = (rel, parts)
        for rel, parts in found.values():
            stem, suffix = os.path.splitext(parts[-1])
            if suffix.casefold() not in _PAK_SUFFIXES:
                continue
            key = "/".join([*parts[:-1], stem]).casefold()
            groups.setdefault(key, []).append((base, rel, "/".join(parts)))
            order[key] = index

    moved = 0
    touched: set[Path] = set()
    for key, files in groups.items():
        # A copy installed by hand in the game folder can only be overridden if the
        # mod keeps the same path.
        manual = any((game_paks / clean).exists() for _, _, clean in files)
        folder = "" if manual else f"{_ORDER_PREFIX}{order[key]:04d}/"
        for base, rel, clean in files:
            target = folder + clean
            if rel == target or (base / target).exists():
                continue
            (base / target).parent.mkdir(parents=True, exist_ok=True)
            os.replace(base / rel, base / target)
            touched.add(base)
            moved += 1
    for base in touched:
        _prune_empty(base)
    return moved


# --------------------------------------------------------------------------------------
# DLL deployment
# --------------------------------------------------------------------------------------


class Deployer:
    """Temporarily puts real copies of Binaries/Win64 files in the game folder.

    UE4SS and other proxy DLLs run before MO2's virtual file system is active, and
    UE4SS looks for its Mods folder right then. So everything under Binaries/Win64
    must really exist while the game runs. What the tools write there (logs,
    settings) is moved to the overwrite folder afterwards and comes back next time.
    """

    def __init__(self, manifest: Path, overwrite: Path):
        self._manifest = manifest
        self._overwrite = overwrite

    def deploy(self, mods: list[Path], game_data: Path) -> int:
        self.cleanup()
        wanted: dict[str, tuple[str, Path]] = {}
        # Lowest priority first, later folders win. The overwrite folder beats all.
        for mod in [*mods, self._overwrite]:
            base = mod / "Binaries" / "Win64"
            if not base.is_dir():
                continue
            for rel in _walk(base):
                if not rel.casefold().endswith(".mohidden"):
                    wanted[rel.casefold()] = (f"Binaries/Win64/{rel}", base / rel)

        previous = self._read()
        entries: list[dict[str, object]] = previous.get("files", [])
        dirs: list[str] = previous.get("dirs", [])
        todo: list[tuple[Path, Path]] = []
        for rel, source in wanted.values():
            target = game_data / rel
            if target.exists():
                continue  # Never touch files that are really in the game folder.
            stat = source.stat()
            entries.append(
                {
                    "path": rel,
                    "source": str(source),
                    "size": stat.st_size,
                    "mtime": stat.st_mtime_ns,
                }
            )
            parent = Path(rel).parent
            while parent != Path(".") and not (game_data / parent).exists():
                if parent.as_posix() not in dirs:
                    dirs.append(parent.as_posix())
                parent = parent.parent
            todo.append((source, target))

        if not todo:
            return 0
        # Written first: if MO2 dies half way, the next cleanup still knows.
        self._write(str(game_data), entries, dirs)
        for source, target in todo:
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.link(source, target)  # Instant and takes no disk space.
            except OSError:
                shutil.copy2(source, target)  # Mods are on another drive.
        return len(todo)

    def cleanup(self) -> None:
        data = self._read()
        if not data:
            return
        game_data = Path(data["game"])
        left: list[dict[str, object]] = []
        for entry in data["files"]:
            target = game_data / str(entry["path"])
            try:
                stat = target.stat()
                # A hard link follows its mod file when UE4SS or ReShade save settings.
                source = Path(str(entry["source"]))
                linked = source.exists() and os.path.samefile(source, target)
                same = (stat.st_size, stat.st_mtime_ns) == (
                    entry["size"],
                    entry["mtime"],
                )
                if not (linked or same):  # Rewritten in place: keep the new content.
                    self._keep(target, str(entry["path"]))
                    continue
                target.unlink()
            except FileNotFoundError:
                pass
            except OSError as error:  # Still in use: retried next time.
                _log(qWarning, f"could not remove {target}: {error}")
                left.append(entry)

        if left:
            self._write(data["game"], left, data["dirs"])
            return
        # Folders we created now only hold files written while the game was running.
        for rel in sorted(data["dirs"], key=len, reverse=True):
            folder = game_data / rel
            if not folder.is_dir():
                continue
            try:
                for name in list(_walk(folder)):
                    self._keep(folder / name, f"{rel}/{name}")
                _prune_empty(folder)
                folder.rmdir()
            except OSError as error:
                _log(qWarning, f"could not empty {folder}: {error}")
        self._manifest.unlink(missing_ok=True)

    def _keep(self, source: Path, rel: str) -> None:
        dest = self._overwrite / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(source, dest)

    def _read(self) -> dict:
        try:
            return json.loads(self._manifest.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as error:
            _log(qWarning, f"unreadable {self._manifest}: {error}")
            return {}

    def _write(self, game: str, files: list, dirs: list[str]) -> None:
        temp = self._manifest.with_suffix(".tmp")
        temp.write_text(
            json.dumps({"game": game, "files": files, "dirs": dirs}, indent=1),
            encoding="utf-8",
        )
        os.replace(temp, self._manifest)


# --------------------------------------------------------------------------------------
# Steam
# --------------------------------------------------------------------------------------

_STEAM_KEY = r"Software\Valve\Steam"
_NO_WINDOW = 0x08000000  # subprocess.CREATE_NO_WINDOW
_DETACHED = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP


def _steam_running() -> bool:
    out = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq steam.exe", "/NH", "/FO", "CSV"],
        capture_output=True,
        text=True,
        creationflags=_NO_WINDOW,
        timeout=15,
    ).stdout
    return "steam.exe" in out.casefold()


def _steam_logged_in() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _STEAM_KEY + r"\ActiveProcess") as key:
            return winreg.QueryValueEx(key, "ActiveUser")[0] != 0
    except OSError:
        return False


def _steam_exe() -> Path | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _STEAM_KEY) as key:
            exe = Path(winreg.QueryValueEx(key, "SteamExe")[0])
    except OSError:
        return None
    return exe if exe.is_file() else None


class _WaitDialog:
    """A small modal "Starting Steam" window that keeps MO2 repainting while we wait."""

    def __init__(self) -> None:
        from PyQt6.QtCore import Qt
        from PyQt6.QtWidgets import QProgressDialog

        self._dialog = QProgressDialog(
            "Starting Steam before the game...", "Skip", 0, 0
        )
        self._dialog.setWindowTitle("Ready or Not")
        self._dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
        self._dialog.setMinimumDuration(0)
        self._dialog.setAutoClose(False)
        self._dialog.setAutoReset(False)
        self._dialog.show()

    def tick(self) -> bool:
        """Process window events. True if the user pressed Skip."""
        from PyQt6.QtCore import QCoreApplication

        QCoreApplication.processEvents()
        return self._dialog.wasCanceled()

    def close(self) -> None:
        self._dialog.close()


def ensure_steam(
    timeout: float = 90.0,
    settle: float = 3.0,
    ui: Callable[[], object] | None = None,
) -> str:
    """Make sure Steam is running and signed in before the game starts.

    The Steam build of Ready or Not restarts itself through Steam when Steam is
    closed, which ends the process MO2 started (and with it the mods). Starting
    Steam first avoids that.

    Args:
        timeout: seconds to wait for Steam to sign in.
        settle: extra seconds after a start, while Steam loads its services.
        ui: makes an object with tick() -> bool (True = stop waiting) and close(),
            called once, only if there is something to wait for.

    Returns:
        "ready" (already running), "started" (we started it), "skipped" (the user
        stopped waiting), "missing" (Steam could not be found) or "timeout" (not
        signed in after `timeout` seconds).
    """
    try:
        running = _steam_running()
    except (OSError, subprocess.SubprocessError):
        return "ready"  # Cannot tell: do not get in the way.
    if running and _steam_logged_in():
        return "ready"
    window = None
    if ui is not None:
        try:
            window = ui()
        except Exception as error:  # Never let the window get in the way.
            _log(qWarning, f"could not show the Steam window: {error!r}")
    try:
        return _start_and_wait(running, timeout, settle, window)
    finally:
        if window is not None:
            window.close()


def _start_and_wait(running: bool, timeout: float, settle: float, window) -> str:
    def pause(seconds: float) -> bool:
        """Wait, keeping the window alive. True if the user pressed Skip."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if window is not None and window.tick():
                return True
            time.sleep(0.1)
        return False

    started = False
    if not running:
        exe = _steam_exe()
        if exe is None:
            return "missing"
        subprocess.Popen(
            [str(exe), "-silent"],
            creationflags=_DETACHED,
            close_fds=True,
            cwd=exe.parent,
        )
        started = True
    deadline = time.monotonic() + timeout
    while not (_steam_running() and _steam_logged_in()):
        if time.monotonic() >= deadline:
            return "timeout"
        if pause(1):  # Looking costs a process call: once a second is enough.
            return "skipped"
    if started and pause(settle):  # Signed in, but still loading its services.
        return "skipped"
    return "started" if started else "ready"


# --------------------------------------------------------------------------------------
# Checks, warnings and tidying (each function only reads or tidies; the caller logs)
# --------------------------------------------------------------------------------------

_STEAM_APP_ID = 1144200
_UE4SS_DLL = ("Binaries", "Win64", "ue4ss", "UE4SS.dll")


def _paks_in(base: Path) -> dict[str, str]:
    """{lowercase path without any mo2_NNNN folder: path as found} of the paks in base."""
    found: dict[str, str] = {}
    if not base.is_dir():
        return found
    for rel in _walk(base):
        if os.path.splitext(rel)[1].casefold() not in _PAK_SUFFIXES:
            continue
        parts = rel.split("/")
        if len(parts) > 1 and _is_order_dir(parts[0]):
            parts = parts[1:]
        found["/".join(parts).casefold()] = "/".join(parts)
    return found


def ue4ss_mods_without_ue4ss(mods: list[Path], game_data: Path) -> list[str]:
    """Names of active mods that need UE4SS when UE4SS is nowhere to be found."""
    if any((base.joinpath(*_UE4SS_DLL)).is_file() for base in [game_data, *mods]):
        return []
    needing = []
    for mod in mods:
        folder = mod.joinpath(*_UE4SS_MODS)
        if folder.is_dir() and any(entry.is_dir() for entry in folder.iterdir()):
            needing.append(mod.name)
    return needing


def manual_paks(mods: list[Path], game_paks: Path) -> list[tuple[str, str | None]]:
    """Paks copied by hand into the game's ~mods, MO2 can neither order nor disable them.

    Returns:
        (pak, mod) pairs; mod is the MO2 mod shipping a pak with the same name, if
        any (the mod's copy hides the manual one while the game runs).
    """
    by_hand = _paks_in(game_paks)
    owner: dict[str, str] = {}
    for mod in mods:
        for key in _paks_in(mod / "Content" / "Paks" / "~mods"):
            owner[key] = mod.name
    return [(name, owner.get(key)) for key, name in sorted(by_hand.items())]


def game_build(game_root: Path) -> str | None:
    """Steam build id of the installed game, from its appmanifest."""
    manifest = game_root.parent.parent / f"appmanifest_{_STEAM_APP_ID}.acf"
    try:
        text = manifest.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    match = re.search(r'"buildid"\s+"(\d+)"', text)
    return match.group(1) if match else None


def game_update(game_root: Path, record: Path) -> tuple[str, str] | None:
    """(old, new) build ids if the game was updated since the last call."""
    new = game_build(game_root)
    if new is None:
        return None
    try:
        old = json.loads(record.read_text(encoding="utf-8")).get("build")
    except (OSError, ValueError, AttributeError):
        old = None
    if old != new:
        try:
            record.write_text(json.dumps({"build": new}), encoding="utf-8")
        except OSError:
            pass
    return (old, new) if old and old != new else None


def mods_replacing_game_files(mods: list[Path]) -> list[str]:
    """Mods that replace audio, videos or the splash image of the game."""
    where = (("Content", "FMOD"), ("Content", "Movies"), ("Content", "Splash"))
    return [
        mod.name
        for mod in mods
        if any(any(mod.joinpath(*w).rglob("*")) for w in where if mod.joinpath(*w).is_dir())
    ]


def prune_crash_dumps(overwrite: Path, keep: int = 2) -> int:
    """Delete all but the newest `keep` UE4SS crash dumps in Overwrite."""
    base = overwrite / "Binaries" / "Win64"
    if not base.is_dir():
        return 0
    dumps = sorted(base.rglob("*.dmp"), key=lambda p: p.stat().st_mtime, reverse=True)
    removed = 0
    for dump in dumps[keep:]:
        try:
            dump.unlink()
            removed += 1
        except OSError:
            pass
    return removed


def enable_new_ue4ss_mods(mod_root: Path) -> list[str]:
    """Create enabled.txt for freshly installed UE4SS mods that lack one.

    UE4SS only starts a mod with enabled.txt or a line in mods.txt. A package that
    brings its own mods.txt (UE4SS itself) keeps its own choices.
    """
    folder = mod_root.joinpath(*_UE4SS_MODS)
    if not folder.is_dir() or (folder / "mods.txt").exists():
        return []
    enabled = []
    for entry in sorted(folder.iterdir()):
        runs = (entry / "Scripts" / "main.lua").is_file() or (
            entry / "dlls" / "main.dll"
        ).is_file()
        if entry.is_dir() and runs and not (entry / "enabled.txt").exists():
            (entry / "enabled.txt").write_bytes(b"")
            enabled.append(entry.name)
    return enabled


def modio_mods(game_data: Path) -> list[str]:
    """Mods installed from the in-game menu (mod.io), which MO2 does not manage."""
    base = game_data / "Content" / "Paks" / "mod.io"
    if not base.is_dir():
        return []
    return [
        entry.name
        for entry in sorted(base.iterdir())
        if entry.is_dir() and any(os.path.splitext(f)[1].casefold() in _PAK_SUFFIXES for f in _walk(entry))
    ]


# --------------------------------------------------------------------------------------
# MO2 integration
# --------------------------------------------------------------------------------------


def _tree_files(tree: mobase.IFileTree, prefix: str = "") -> Iterator[tuple]:
    for entry in tree:
        path = prefix + entry.name()
        if isinstance(entry, mobase.IFileTree):
            yield from _tree_files(entry, path + "/")
        else:
            yield path, entry


class ReadyOrNotModDataChecker(mobase.ModDataChecker):
    def dataLooksValid(
        self, filetree: mobase.IFileTree
    ) -> mobase.ModDataChecker.CheckReturn:
        paths = [path for path, _ in _tree_files(filetree)]
        plan = route_files(paths)
        if plan is None:
            # The quick installer also asks about each wrapper folder on its own and
            # rejects the archive on INVALID. "MyMod/" alone has lost its name, so
            # judge it with the full path; fix() is then called on the archive root.
            if filetree.parent() is not None:
                prefix = filetree.path("/") + "/"
                if route_files(prefix + path for path in paths) is not None:
                    return mobase.ModDataChecker.FIXABLE
            return mobase.ModDataChecker.INVALID
        if is_identity(plan):
            return mobase.ModDataChecker.VALID
        return mobase.ModDataChecker.FIXABLE

    def fix(self, filetree: mobase.IFileTree) -> mobase.IFileTree:
        entries = dict(_tree_files(filetree))
        plan = route_files(entries)
        if plan is None:
            return filetree
        moves = [(s, d) for s, d in plan.items() if s.casefold() != d.casefold()]
        for index, (source, _) in enumerate(moves):
            filetree.move(entries[source], f"__mo2_staging__/{index}")
        self._prune(filetree, keep="__mo2_staging__")
        for source, dest in moves:
            filetree.move(entries[source], dest)
        self._prune(filetree)
        return filetree

    def _prune(self, tree: mobase.IFileTree, keep: str = "") -> None:
        for entry in list(tree):
            if isinstance(entry, mobase.IFileTree) and entry.name() != keep:
                self._prune(entry)
                if not len(entry):
                    entry.detach()


class ReadyOrNotGame(BasicGame):
    Name = "Ready or Not Support Plugin"
    Author = "AXC000001"
    Version = "1.2.0"
    Description = "Full Ready or Not support: paks, UE4SS, config and pak load order."

    GameName = "Ready or Not"
    GameShortName = "readyornot"
    GameNexusName = "readyornot"
    GameSteamId = 1144200
    GameLauncher = "ReadyOrNot.exe"
    GameDataPath = "ReadyOrNot"
    GameDocumentsDirectory = (
        "%USERPROFILE%/AppData/Local/ReadyOrNot/Saved/Config/Windows"
    )
    GameIniFiles = ["GameUserSettings.ini", "Engine.ini", "Game.ini", "Input.ini"]
    GameSavesDirectory = "%USERPROFILE%/AppData/Local/ReadyOrNot/Saved/SaveGames"
    GameSaveExtension = "sav"

    # The Steam build adds "Steam" to the executable name.
    _SHIPPING = (
        "ReadyOrNot/Binaries/Win64/ReadyOrNotSteam-Win64-Shipping.exe",
        "ReadyOrNot/Binaries/Win64/ReadyOrNot-Win64-Shipping.exe",
    )

    def init(self, organizer: mobase.IOrganizer) -> bool:
        if not super().init(organizer):
            return False
        self._register_feature(ReadyOrNotModDataChecker())
        self._register_feature(BasicLocalSavegames(self.savesDirectory()))
        organizer.onAboutToRun(self._on_about_to_run)
        organizer.onFinishedRun(self._on_finished_run)
        organizer.onUserInterfaceInitialized(self._on_ui_ready)
        organizer.modList().onModInstalled(self._on_mod_installed)
        return True

    def settings(self) -> list[mobase.PluginSetting]:
        return [
            mobase.PluginSetting(
                "pak_load_order",
                "Mod priority decides which pak wins (moves paks into ~mods/mo2_NNNN "
                "inside each mod before launching).",
                True,
            ),
            mobase.PluginSetting(
                "start_steam",
                "Start Steam first if it is closed: otherwise the game restarts itself "
                "through Steam, outside MO2, and crashes with UE4SS.",
                True,
            ),
            mobase.PluginSetting(
                "deploy_binaries",
                "Needed by UE4SS/ReShade: real copies of Binaries/Win64 mod files in "
                "the game folder while the game runs.",
                True,
            ),
            mobase.PluginSetting(
                "warn_problems",
                "Before launching, log warnings: UE4SS missing, paks copied by hand, "
                "mod.io mods and game updates.",
                True,
            ),
            mobase.PluginSetting(
                "clean_crash_dumps",
                "After the game closes, delete old UE4SS crash dumps from Overwrite "
                "(the newest two stay).",
                True,
            ),
            mobase.PluginSetting(
                "auto_enable_ue4ss_mods",
                "Create enabled.txt for newly installed UE4SS mods that have none.",
                True,
            ),
        ]

    def binaryName(self) -> str:
        game = self.gameDirectory()
        return next((e for e in self._SHIPPING if game.exists(e)), self._SHIPPING[0])

    def looksValid(self, directory: QDir) -> bool:
        return any(directory.exists(exe) for exe in self._SHIPPING)

    def executables(self) -> list[mobase.ExecutableInfo]:
        game = self.gameDirectory()
        return [
            mobase.ExecutableInfo(title, QFileInfo(game.absoluteFilePath(binary)))
            for title, binary in (
                ("Ready or Not", self.binaryName()),
                ("Ready or Not (launcher)", self.getLauncherName()),
            )
        ]

    # Callbacks. MO2 initializes every game plugin, so each one checks isActive().

    def _active_mods(self) -> list[Path]:
        mod_list = self._organizer.modList()
        return [
            Path(mod_list.getMod(name).absolutePath())
            for name in mod_list.allModsByProfilePriority()
            if mod_list.state(name) & mobase.ModState.ACTIVE
        ]

    def _is_game(self, executable: str) -> bool:
        names = {Path(exe).name.casefold() for exe in self._SHIPPING}
        names.add(self.getLauncherName().casefold())
        return Path(executable).name.casefold() in names

    def _deployer(self) -> Deployer:
        return Deployer(
            Path(self._organizer.basePath()) / "readyornot_deployed.json",
            Path(self._organizer.overwritePath()),
        )

    def _enabled(self, setting: str) -> bool:
        return self._organizer.pluginSetting(self.name(), setting) is not False

    def _on_about_to_run(self, executable: str) -> bool:
        if not self.isActive() or not self._is_game(executable):
            return True
        # A failure here must never stop the game from starting.
        try:
            if self._enabled("start_steam") and "steam" in self.binaryName().casefold():
                state = ensure_steam(ui=_WaitDialog)
                if state == "started":
                    _log(qInfo, "Steam was closed: started it first.")
                elif state != "ready":
                    _log(qWarning, f"Steam is not ready ({state}): the game may restart itself.")
        except Exception as error:
            _log(qWarning, f"could not check Steam: {error!r}")
        try:
            mods = self._active_mods()
            data = Path(self.dataDirectory().absolutePath())
            if self._enabled("warn_problems"):
                self._warn_problems(mods, data)
        except Exception as error:
            _log(qWarning, f"could not check the setup: {error!r}")
        try:
            if self._enabled("pak_load_order"):
                moved = apply_pak_order(mods, data / "Content" / "Paks" / "~mods")
                if moved:
                    _log(qInfo, f"reordered {moved} pak file(s).")
            if self._enabled("deploy_binaries"):
                count = self._deployer().deploy(mods, data)
                if count:
                    _log(qInfo, f"deployed {count} file(s) to Binaries/Win64.")
        except Exception as error:
            _log(qWarning, f"could not prepare the mods: {error!r}")
        return True

    def _warn_problems(self, mods: list[Path], data: Path) -> None:
        names = ", ".join(mod.name for mod in ue4ss_mods_without_ue4ss(mods, data))
        if names:
            _log(qWarning, f"UE4SS is not installed but these mods need it: {names}.")

        for pak, mod in manual_paks(mods, data / "Content" / "Paks" / "~mods"):
            if mod:
                _log(qWarning, f"{pak} is also copied by hand in the game folder; the copy from '{mod}' is used.")
            else:
                _log(qWarning, f"{pak} was copied by hand into the game's ~mods: MO2 cannot order or disable it.")

        if ids := modio_mods(data):
            _log(qInfo, f"mod.io mods from the in-game menu are installed ({', '.join(ids)}); MO2 does not manage them.")

        update = game_update(data.parent, Path(self._organizer.basePath()) / "readyornot_build.json")
        if update:
            replacing = ", ".join(mods_replacing_game_files(mods))
            _log(qWarning, f"the game was updated (build {update[0]} -> {update[1]}): check that your mods still work.")
            if replacing:
                _log(qWarning, f"these mods replace game audio, videos or images and may be outdated: {replacing}.")

    def _on_finished_run(self, executable: str, exit_code: int) -> None:
        if self.isActive() and self._is_game(executable):
            self._deployer().cleanup()
            if self._enabled("clean_crash_dumps"):
                try:
                    removed = prune_crash_dumps(Path(self._organizer.overwritePath()))
                    if removed:
                        _log(qInfo, f"deleted {removed} old crash dump(s) from Overwrite.")
                except Exception as error:
                    _log(qWarning, f"could not clean crash dumps: {error!r}")

    def _on_ui_ready(self, window: object) -> None:
        if self.isActive():
            self._deployer().cleanup()  # Left over if MO2 was closed mid game.

    def _on_mod_installed(self, mod: mobase.IModInterface) -> None:
        if not self.isActive():
            return
        try:
            root = Path(mod.absolutePath())
            changed = normalize_mod_folder(root)
            if self._enabled("auto_enable_ue4ss_mods"):
                if enabled := enable_new_ue4ss_mods(root):
                    _log(qInfo, f"enabled UE4SS mod(s) in {mod.name()}: {', '.join(enabled)}.")
                    changed = True
            if changed:
                self._organizer.modDataChanged(mod)
        except OSError as error:
            _log(qWarning, f"could not rearrange {mod.name()}: {error}")
