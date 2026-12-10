#!/usr/bin/env python3
# =============================================================================
# COMMAND GLOSSARY — tools this script may invoke
# -----
# python3   Runs this installer. Here: detects OS and drives setup steps.
# platform  Stdlib OS detector. Here: chooses macOS / Windows / Linux paths.
# shutil    Stdlib path helper. Here: finds brew, winget, flatpak, etc.
# subprocess  Runs shell commands. Here: installs apps via package managers.
# webbrowser  Opens URLs. Here: VDO.Ninja, and install pages if an automatic install fails.
# pathlib   Path helpers. Here: plugin folders and status checks.
# urllib.request  Downloads files. Here: Homebrew's install.sh and Source Record.
# pkgutil / cpio  Expand the Source Record macOS package into the OBS plugin folder.
# mas       Mac App Store CLI. Here: install DaVinci Resolve (free) after brew install mas.
# pip       Python package installer. Here: pypdf/openpyxl/python-docx into vendor/.
# ffmpeg    Media converter. Here: brew/apt/winget install for tools/convert_audio.py.
# =============================================================================
"""
Install and verify the free three-stream podcast stack:

  - OBS Studio (record / mix)
  - VDO.Ninja (three separate remote A/V feeds)
  - OBS Source Record plugin (one file per person), from the latest GitHub release
  - DaVinci Resolve free, from the Mac App Store (sign in if macOS asks)
  - Homebrew, when it is missing, so OBS and ffmpeg can be installed
  - live-stream/destination.json, copied from the example when absent
  - pypdf / openpyxl / python-docx into ./vendor (PDF, Word, Excel helpers)
  - ffmpeg (audio extract/convert for publishing)

Run:
  python3 install_podcast_stack.py
  python3 install_podcast_stack.py --check-only
  python3 install_podcast_stack.py --skip-browser
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
import webbrowser
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Links (free tools + docs)
# ---------------------------------------------------------------------------
VDO_NINJA_URL = "https://vdo.ninja"
VDO_NINJA_DOCS_URL = "https://docs.vdo.ninja"
OBS_DOWNLOAD_URL = "https://obsproject.com/download"
OBS_SOURCE_RECORD_URL = (
    "https://obsproject.com/forum/resources/source-record.1285/"
)
# Community builds are also mirrored on GitHub releases for some platforms.
SOURCE_RECORD_GITHUB = "https://github.com/exeldro/obs-source-record/releases"
RESOLVE_DOWNLOAD_URL = (
    "https://www.blackmagicdesign.com/products/davinciresolve"
)
# Free DaVinci Resolve on the Mac App Store (not the paid Studio app).
RESOLVE_MAS_ID = "571213070"
RESOLVE_MAS_URL = "https://apps.apple.com/app/id571213070"
HOMEBREW_INSTALL_URL = (
    "https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh"
)
SOURCE_RECORD_API = (
    "https://api.github.com/repos/exeldro/obs-source-record/releases/latest"
)
DOWNLOAD_HEADERS = {"User-Agent": "chudley-podcast-installer"}
DISCORD_URL = "https://discord.com/download"
HEADPHONES_REMINDER = (
    "Everyone needs headphones (wired preferred) so speakers do not bleed "
    "into mics. Separate tracks will not fix echo."
)
REPO_ROOT = Path(__file__).resolve().parent
VENDOR_DIR = REPO_ROOT / "vendor"
REQUIREMENTS_FILE = REPO_ROOT / "requirements.txt"
LIVE_DEST_EXAMPLE = REPO_ROOT / "live-stream" / "destination.example.json"
LIVE_DEST_FILE = REPO_ROOT / "live-stream" / "destination.json"
PYTHON_MEDIA_MODULES = (
    ("pypdf", "pypdf"),
    ("openpyxl", "openpyxl"),
    ("docx", "python-docx"),
)


@dataclass
class StepResult:
    name: str
    ok: bool
    detail: str
    action_needed: str = ""


@dataclass
class Report:
    results: list[StepResult] = field(default_factory=list)

    def add(self, result: StepResult) -> None:
        self.results.append(result)

    def print_summary(self) -> None:
        print("\n" + "=" * 64)
        print("The Chudley Do Right Podcast — setup summary")
        print("=" * 64)
        for r in self.results:
            mark = "OK" if r.ok else "NEED"
            print(f"[{mark}] {r.name}: {r.detail}")
            if r.action_needed:
                print(f"       → {r.action_needed}")
        print("=" * 64)
        print(HEADPHONES_REMINDER)
        print()
        print("Quick session flow:")
        print("  1. Open VDO.Ninja director room; send one link per person.")
        print("  2. In OBS, add each person as a separate Browser Source.")
        print("  3. Set levels per person in the OBS audio mixer.")
        print("  4. Enable Source Record on each source (separate files).")
        print("  5. Clap once on camera for sync, then record ~1 hour.")
        print("  6. Sync/edit the three files in DaVinci Resolve.")
        print("  7. Optional live audience: fill in live-stream/destination.json.")
        print("  8. Optional: tools/ for PDF/DOCX/XLSX and ffmpeg audio convert.")


def which(cmd: str) -> Optional[str]:
    """Locate an executable on PATH. Returns None if missing."""
    return shutil.which(cmd)


def run(
    args: list[str],
    *,
    check: bool = False,
    capture: bool = True,
) -> subprocess.CompletedProcess[str]:
    """
    Run a subprocess command.
    Safety: never uses shell=True; never pipes remote scripts into bash.
    """
    return subprocess.run(
        args,
        check=check,
        text=True,
        capture_output=capture,
    )


def open_url(url: str, *, skip_browser: bool) -> None:
    """Open a URL in the default browser unless --skip-browser was passed."""
    print(f"  Open: {url}")
    if skip_browser:
        return
    try:
        webbrowser.open(url)
    except Exception as exc:  # noqa: BLE001 — report and continue
        print(f"  Could not open browser automatically: {exc}")


def detect_os() -> str:
    """Return one of: macos, windows, linux, other."""
    system = platform.system().lower()
    if system == "darwin":
        return "macos"
    if system == "windows":
        return "windows"
    if system == "linux":
        return "linux"
    return "other"


# ---------------------------------------------------------------------------
# OBS Studio
# ---------------------------------------------------------------------------
def obs_installed() -> bool:
    """True if OBS looks installed on this machine."""
    os_id = detect_os()
    if which("obs") or which("obs64") or which("obs32"):
        return True
    if os_id == "macos":
        return Path("/Applications/OBS.app").exists()
    if os_id == "windows":
        candidates = [
            Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
            / "obs-studio"
            / "bin"
            / "64bit"
            / "obs64.exe",
            Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
            / "obs-studio"
            / "bin"
            / "64bit"
            / "obs64.exe",
        ]
        return any(p.exists() for p in candidates)
    if os_id == "linux":
        # Flatpak app id is common on Linux desktops.
        if which("flatpak"):
            proc = run(["flatpak", "info", "com.obsproject.Studio"])
            if proc.returncode == 0:
                return True
        return False
    return False


def install_obs() -> StepResult:
    """Install OBS Studio with the platform package manager when possible."""
    if obs_installed():
        return StepResult("OBS Studio", True, "Already installed")

    os_id = detect_os()
    print("\nInstalling OBS Studio…")

    try:
        if os_id == "macos":
            brew_ready = prepare_homebrew()
            if not brew_ready.ok:
                return StepResult(
                    "OBS Studio",
                    False,
                    brew_ready.detail,
                    brew_ready.action_needed
                    or f"Download OBS from {OBS_DOWNLOAD_URL}",
                )
            # Action: install OBS via Homebrew cask.
            # Safety: uses the official brew cask name.
            proc = run(["brew", "install", "--cask", "obs"], capture=False)
            if proc.returncode == 0 or obs_installed():
                return StepResult("OBS Studio", True, "Installed via Homebrew")
            return StepResult(
                "OBS Studio",
                False,
                "brew install failed",
                f"Download manually: {OBS_DOWNLOAD_URL}",
            )

        if os_id == "windows":
            winget = which("winget")
            if not winget:
                return StepResult(
                    "OBS Studio",
                    False,
                    "winget not found",
                    f"Install from Microsoft Store / winget, or {OBS_DOWNLOAD_URL}",
                )
            # Action: install OBS with winget (Windows package manager).
            # Safety: official package id OBSProject.OBSStudio; may prompt UAC.
            proc = run(
                [
                    "winget",
                    "install",
                    "--id",
                    "OBSProject.OBSStudio",
                    "-e",
                    "--accept-package-agreements",
                    "--accept-source-agreements",
                ],
                capture=False,
            )
            if proc.returncode == 0 or obs_installed():
                return StepResult("OBS Studio", True, "Installed via winget")
            return StepResult(
                "OBS Studio",
                False,
                "winget install failed",
                f"Download manually: {OBS_DOWNLOAD_URL}",
            )

        if os_id == "linux":
            if which("flatpak"):
                # Action: install OBS from Flathub.
                # Safety: known app id; may ask for sudo/user confirmation.
                run(
                    [
                        "flatpak",
                        "install",
                        "-y",
                        "flathub",
                        "com.obsproject.Studio",
                    ],
                    capture=False,
                )
                if obs_installed():
                    return StepResult(
                        "OBS Studio", True, "Installed via Flatpak"
                    )
            if which("apt-get"):
                # Action: try distro package (name varies by Ubuntu/Debian).
                # Safety: may require sudo password in your terminal.
                run(["sudo", "apt-get", "update"], capture=False)
                run(
                    ["sudo", "apt-get", "install", "-y", "obs-studio"],
                    capture=False,
                )
                if obs_installed():
                    return StepResult(
                        "OBS Studio", True, "Installed via apt"
                    )
            return StepResult(
                "OBS Studio",
                False,
                "No automatic installer succeeded",
                f"Install Flatpak + Flathub, or download: {OBS_DOWNLOAD_URL}",
            )
    except FileNotFoundError as exc:
        return StepResult(
            "OBS Studio",
            False,
            f"Missing tool: {exc}",
            f"Download manually: {OBS_DOWNLOAD_URL}",
        )

    return StepResult(
        "OBS Studio",
        False,
        f"Unsupported OS: {platform.system()}",
        f"Download manually: {OBS_DOWNLOAD_URL}",
    )


# ---------------------------------------------------------------------------
# Homebrew (macOS prerequisite for OBS, ffmpeg, and the App Store CLI)
# ---------------------------------------------------------------------------
def prepend_path(directory: Path) -> None:
    """Put a directory at the front of PATH for later subprocess lookups."""
    rendered = str(directory)
    parts = os.environ.get("PATH", "").split(os.pathsep)
    if rendered not in parts:
        os.environ["PATH"] = rendered + os.pathsep + os.environ.get("PATH", "")


def locate_homebrew() -> Optional[str]:
    """
    Find brew on PATH or at the standard Apple Silicon / Intel prefixes.
    When found off PATH, prepend its bin directory so later steps can call it.
    """
    brew = which("brew")
    if not brew:
        for candidate in ("/opt/homebrew/bin/brew", "/usr/local/bin/brew"):
            path = Path(candidate)
            if path.is_file() and os.access(path, os.X_OK):
                brew = str(path)
                break
    if brew:
        prepend_path(Path(brew).resolve().parent)
    return brew


def prepare_homebrew() -> StepResult:
    """Install Homebrew when this Mac does not already have it."""
    if detect_os() != "macos":
        return StepResult("Homebrew", True, "Not used on this OS")

    brew = locate_homebrew()
    if brew:
        return StepResult("Homebrew", True, brew)

    print("\nInstalling Homebrew…")
    print("This downloads Homebrew's official install.sh and runs that file.")
    print("It may ask for your Mac password.")
    try:
        with tempfile.TemporaryDirectory() as raw:
            script = Path(raw) / "install.sh"
            download_file(HOMEBREW_INSTALL_URL, script)
            env = os.environ.copy()
            env["NONINTERACTIVE"] = "1"
            # Safety: official Homebrew script, saved to a file first (not piped).
            proc = subprocess.run(["/bin/bash", str(script)], check=False, env=env)
    except (OSError, urllib.error.URLError) as exc:
        return StepResult(
            "Homebrew",
            False,
            f"Could not download the Homebrew installer: {exc}",
            "Install Homebrew from https://brew.sh and re-run.",
        )

    brew = locate_homebrew()
    if proc.returncode == 0 and brew:
        return StepResult("Homebrew", True, f"Installed ({brew})")
    return StepResult(
        "Homebrew",
        False,
        "Homebrew install did not finish",
        "Install Homebrew from https://brew.sh and re-run.",
    )


def download_file(url: str, dest: Path) -> None:
    """Download url to dest. Raises URLError or OSError on failure."""
    request = urllib.request.Request(url, headers=DOWNLOAD_HEADERS)
    with urllib.request.urlopen(request, timeout=120) as response, dest.open("wb") as handle:
        shutil.copyfileobj(response, handle)


def fetch_json(url: str) -> dict:
    request = urllib.request.Request(url, headers={
        **DOWNLOAD_HEADERS,
        "Accept": "application/vnd.github+json",
    })
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = json.load(response)
    if not isinstance(payload, dict):
        raise RuntimeError(f"Unexpected JSON from {url}")
    return payload


# ---------------------------------------------------------------------------
# Source Record plugin
# ---------------------------------------------------------------------------
def obs_plugin_dirs() -> list[Path]:
    """Likely OBS plugin directories for the current user/OS."""
    home = Path.home()
    os_id = detect_os()
    dirs: list[Path] = []
    if os_id == "macos":
        dirs.append(home / "Library/Application Support/obs-studio/plugins")
    elif os_id == "windows":
        dirs.append(home / "AppData/Roaming/obs-studio/plugins")
        program = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        dirs.append(program / "obs-studio/obs-plugins")
    else:
        dirs.append(home / ".config/obs-studio/plugins")
        dirs.append(Path("/usr/lib/obs-plugins"))
        dirs.append(Path("/usr/lib64/obs-plugins"))
    return dirs


def source_record_installed() -> bool:
    """Heuristic: look for source-record plugin files under OBS plugin dirs."""
    needles = ("source-record", "source_record", "obs-source-record")
    for folder in obs_plugin_dirs():
        if not folder.exists():
            continue
        for path in folder.rglob("*"):
            name = path.name.lower()
            if any(n in name for n in needles):
                return True
    return False


def source_record_asset_url(assets: list[dict], predicate) -> str:
    matches = [item for item in assets if predicate(str(item.get("name", "")))]
    if not matches:
        raise RuntimeError("no matching Source Record download in the latest release")
    url = matches[-1].get("browser_download_url")
    if not url:
        raise RuntimeError("Source Record release asset has no download URL")
    return str(url)


def macos_source_record_url(assets: list[dict]) -> str:
    machine = platform.machine().lower()
    if machine in {"arm64", "aarch64"}:
        token = "macos-arm64.pkg"
    elif machine in {"x86_64", "amd64"}:
        token = "macos-x86_64.pkg"
    else:
        token = "macos-universal.pkg"
    try:
        return source_record_asset_url(assets, lambda name: name.endswith(token))
    except RuntimeError:
        return source_record_asset_url(
            assets, lambda name: name.endswith("macos-universal.pkg")
        )


def extract_macos_pkg(pkg: Path, dest: Path) -> None:
    """Expand a flat macOS pkg and unpack its gzip/cpio payload into dest."""
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as raw:
        expanded = Path(raw) / "expanded"
        subprocess.run(
            ["pkgutil", "--expand", str(pkg), str(expanded)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        payload = next(expanded.rglob("Payload"))
        gzip_proc = subprocess.Popen(
            ["gzip", "-dc", str(payload)],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        try:
            cpio_proc = subprocess.run(
                ["cpio", "-idm"],
                cwd=dest,
                stdin=gzip_proc.stdout,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
        finally:
            if gzip_proc.stdout is not None:
                gzip_proc.stdout.close()
            gzip_proc.wait()
        if gzip_proc.returncode != 0:
            raise RuntimeError("Could not decompress the Source Record package")
        if cpio_proc.returncode != 0:
            detail = (cpio_proc.stderr or "").strip() or "cpio failed"
            raise RuntimeError(detail)


def install_source_record_macos(assets: list[dict]) -> None:
    """Copy source-record.plugin into the current user's OBS plugin folder."""
    with tempfile.TemporaryDirectory() as raw:
        pkg = Path(raw) / "source-record.pkg"
        download_file(macos_source_record_url(assets), pkg)
        root = Path(raw) / "root"
        extract_macos_pkg(pkg, root)
        bundle = (
            root
            / "Library"
            / "Application Support"
            / "obs-studio"
            / "plugins"
            / "source-record.plugin"
        )
        if not bundle.is_dir():
            raise RuntimeError("Source Record package did not contain the plugin")
        dest_dir = obs_plugin_dirs()[0]
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / "source-record.plugin"
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(bundle, dest)
        if which("xattr"):
            subprocess.run(
                ["xattr", "-dr", "com.apple.quarantine", str(dest)],
                check=False,
            )


def install_source_record_linux(assets: list[dict]) -> None:
    """Unpack the Ubuntu build into ~/.config/obs-studio/plugins/."""
    url = source_record_asset_url(
        assets,
        lambda name: name.endswith(".tar.gz") and "ubuntu" in name,
    )
    dest_root = obs_plugin_dirs()[0]
    dest_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as raw:
        archive = Path(raw) / "source-record.tar.gz"
        download_file(url, archive)
        with tarfile.open(archive) as handle:
            for member in handle.getmembers():
                parts = Path(member.name).parts
                if not parts or member.name.startswith("/") or ".." in parts:
                    raise RuntimeError("Source Record archive has an unsafe path")
            extract_kwargs = {}
            if sys.version_info >= (3, 12):
                extract_kwargs["filter"] = "data"
            handle.extractall(dest_root, **extract_kwargs)


def install_source_record_windows(assets: list[dict]) -> None:
    """
    Place the 64-bit plugin in the per-user OBS plugin folder.
    The GitHub zip uses the OBS program-folder layout; OBS also loads
    %APPDATA%\\obs-studio\\plugins\\<name>\\bin and \\data.
    """
    url = source_record_asset_url(
        assets,
        lambda name: name.endswith("windows.zip") and "OBS" not in name,
    )
    plugin_root = obs_plugin_dirs()[0] / "source-record"
    with tempfile.TemporaryDirectory() as raw:
        archive = Path(raw) / "source-record.zip"
        download_file(url, archive)
        with zipfile.ZipFile(archive) as handle:
            for info in handle.infolist():
                name = info.filename.replace("\\", "/")
                if name.endswith("/") or name.endswith(".pdb") or ".." in Path(name).parts:
                    continue
                if name.startswith("obs-plugins/64bit/") and name.endswith(".dll"):
                    target = plugin_root / "bin" / "64bit" / Path(name).name
                elif name.startswith("data/obs-plugins/source-record/"):
                    relative = name[len("data/obs-plugins/source-record/") :]
                    if not relative:
                        continue
                    target = plugin_root / "data" / relative
                else:
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with handle.open(info) as src, target.open("wb") as out:
                    shutil.copyfileobj(src, out)


def install_source_record(*, skip_browser: bool) -> StepResult:
    """Download the latest Source Record build and install it for this user."""
    if source_record_installed():
        return StepResult("OBS Source Record", True, "Plugin files detected")

    print("\nInstalling OBS Source Record from the latest GitHub release…")
    plugin_hint = obs_plugin_dirs()[0]
    try:
        assets = fetch_json(SOURCE_RECORD_API).get("assets") or []
        if not isinstance(assets, list):
            raise RuntimeError("Source Record release has no assets")
        os_id = detect_os()
        if os_id == "macos":
            install_source_record_macos(assets)
        elif os_id == "linux":
            install_source_record_linux(assets)
        elif os_id == "windows":
            install_source_record_windows(assets)
        else:
            raise RuntimeError(f"Unsupported OS: {platform.system()}")
    except (
        OSError,
        urllib.error.URLError,
        json.JSONDecodeError,
        subprocess.CalledProcessError,
        RuntimeError,
        StopIteration,
        zipfile.BadZipFile,
        tarfile.TarError,
    ) as exc:
        print(f"  Automatic install failed: {exc}")
        print("Opening the official download pages…")
        open_url(OBS_SOURCE_RECORD_URL, skip_browser=skip_browser)
        open_url(SOURCE_RECORD_GITHUB, skip_browser=skip_browser)
        return StepResult(
            "OBS Source Record",
            False,
            f"Automatic install failed: {exc}",
            f"Install the plugin, restart OBS, re-run with --check-only. "
            f"Typical plugin folder: {plugin_hint}",
        )

    if source_record_installed():
        return StepResult(
            "OBS Source Record",
            True,
            f"Installed into {plugin_hint}",
        )

    open_url(OBS_SOURCE_RECORD_URL, skip_browser=skip_browser)
    open_url(SOURCE_RECORD_GITHUB, skip_browser=skip_browser)
    return StepResult(
        "OBS Source Record",
        False,
        "Download finished but the plugin was not detected",
        f"Typical plugin folder: {plugin_hint}",
    )


# ---------------------------------------------------------------------------
# DaVinci Resolve / VDO.Ninja / Discord
# ---------------------------------------------------------------------------
def resolve_installed() -> bool:
    """True if DaVinci Resolve looks installed."""
    os_id = detect_os()
    if os_id == "macos":
        # Direct Blackmagic installer uses a folder; the App Store app is one bundle.
        candidates = (
            Path("/Applications/DaVinci Resolve/DaVinci Resolve.app"),
            Path("/Applications/DaVinci Resolve.app"),
        )
        return any(path.exists() for path in candidates)
    if os_id == "windows":
        base = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        return (base / "Blackmagic Design/DaVinci Resolve").exists()
    if os_id == "linux":
        return bool(
            which("davinci-resolve")
            or Path("/opt/resolve").exists()
            or Path("/opt/DaVinciResolve").exists()
        )
    return False


def setup_resolve(*, skip_browser: bool) -> StepResult:
    """Install DaVinci Resolve free from the Mac App Store when possible."""
    if resolve_installed():
        return StepResult("DaVinci Resolve", True, "Already installed")

    os_id = detect_os()
    if os_id == "macos":
        print("\nInstalling DaVinci Resolve (free) from the Mac App Store…")
        brew_ready = prepare_homebrew()
        if not brew_ready.ok:
            open_url(RESOLVE_MAS_URL, skip_browser=skip_browser)
            open_url(RESOLVE_DOWNLOAD_URL, skip_browser=skip_browser)
            return StepResult(
                "DaVinci Resolve",
                False,
                "Homebrew is required to install the App Store command-line tool",
                f"Install from {RESOLVE_MAS_URL} or {RESOLVE_DOWNLOAD_URL}",
            )
        if not which("mas"):
            print("Installing mas (Mac App Store command-line tool)…")
            proc = run(["brew", "install", "mas"], capture=False)
            if proc.returncode != 0 or not which("mas"):
                open_url(RESOLVE_MAS_URL, skip_browser=skip_browser)
                open_url(RESOLVE_DOWNLOAD_URL, skip_browser=skip_browser)
                return StepResult(
                    "DaVinci Resolve",
                    False,
                    "Could not install the mas command",
                    f"Sign in to the App Store and install {RESOLVE_MAS_URL}",
                )
        print("The App Store may ask you to sign in. This is the free Resolve app.")
        proc = run(["mas", "install", RESOLVE_MAS_ID], capture=False)
        if proc.returncode == 0 or resolve_installed():
            return StepResult(
                "DaVinci Resolve",
                True,
                "Installed from the Mac App Store",
            )
        open_url(RESOLVE_MAS_URL, skip_browser=skip_browser)
        open_url(RESOLVE_DOWNLOAD_URL, skip_browser=skip_browser)
        return StepResult(
            "DaVinci Resolve",
            False,
            "Mac App Store install did not finish",
            "Sign in to the App Store and re-run, or download the free "
            f"edition from {RESOLVE_DOWNLOAD_URL}",
        )

    print("\nDaVinci Resolve (free) has no silent installer on this OS.")
    print("Opening the official download page…")
    open_url(RESOLVE_DOWNLOAD_URL, skip_browser=skip_browser)
    return StepResult(
        "DaVinci Resolve",
        False,
        "Download page opened — complete install manually",
        "Create a free Blackmagic account, download Resolve Free, install it.",
    )


def setup_live_destination(*, write: bool) -> StepResult:
    """
    Create live-stream/destination.json from the example when it is missing.
    A copied example is still unconfigured until website, ingest, and player
    are filled in. The stream key stays out of this file.
    """
    if write and not LIVE_DEST_FILE.exists() and LIVE_DEST_EXAMPLE.is_file():
        shutil.copyfile(LIVE_DEST_EXAMPLE, LIVE_DEST_FILE)
        created = True
    else:
        created = False

    if not LIVE_DEST_FILE.exists():
        return StepResult(
            "Live stream destination",
            False,
            "destination.json missing",
            "cp live-stream/destination.example.json live-stream/destination.json",
        )

    checker_path = REPO_ROOT / "live-stream" / "check_destination.py"
    spec = importlib.util.spec_from_file_location(
        "chudley_check_destination", checker_path
    )
    if spec is None or spec.loader is None:
        return StepResult(
            "Live stream destination",
            False,
            "Could not load live-stream/check_destination.py",
        )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        issues = module.check(module.load_json(LIVE_DEST_FILE))
    except json.JSONDecodeError as exc:
        return StepResult(
            "Live stream destination",
            False,
            f"destination.json is invalid JSON ({exc})",
            "Fix live-stream/destination.json",
        )

    detail = "Copied destination.example.json" if created else "destination.json present"
    if issues:
        return StepResult(
            "Live stream destination",
            False,
            f"{detail}; {len(issues)} field(s) still blank",
            "Edit live-stream/destination.json before going live. "
            "Keep the stream key in OBS, not in this file.",
        )
    return StepResult("Live stream destination", True, f"{detail}; ready")


def setup_vdo_ninja(*, skip_browser: bool) -> StepResult:
    """VDO.Ninja is browser-based — no local install, just open it."""
    print("\nOpening VDO.Ninja (browser-based; no install)…")
    open_url(VDO_NINJA_URL, skip_browser=skip_browser)
    open_url(VDO_NINJA_DOCS_URL, skip_browser=skip_browser)
    return StepResult(
        "VDO.Ninja",
        True,
        "Web app — no install required",
        "Director creates one guest link per person; add each in OBS.",
    )


def with_vendor_path() -> None:
    """Prefer ./vendor the same way datastuff scripts do."""
    if VENDOR_DIR.is_dir():
        rendered = str(VENDOR_DIR)
        if rendered not in sys.path:
            sys.path.insert(0, rendered)


def python_media_module_status() -> dict[str, bool]:
    with_vendor_path()
    found: dict[str, bool] = {}
    for module_name, _pip_name in PYTHON_MEDIA_MODULES:
        try:
            __import__(module_name)
            found[module_name] = True
        except ImportError:
            found[module_name] = False
    return found


def python_media_tools_installed() -> bool:
    return all(python_media_module_status().values())


def python_media_tools_detail() -> str:
    status = python_media_module_status()
    present = [pip for module, pip in PYTHON_MEDIA_MODULES if status.get(module)]
    missing = [pip for module, pip in PYTHON_MEDIA_MODULES if not status.get(module)]
    if not missing:
        return "pypdf, openpyxl, python-docx"
    if present:
        return "missing " + ", ".join(missing)
    return "Not installed"


def install_python_media_tools() -> StepResult:
    """Install pypdf / openpyxl / python-docx into vendor/ (datastuff pattern)."""
    if python_media_tools_installed():
        return StepResult("Python document tools", True, python_media_tools_detail())

    print("\nInstalling pypdf, openpyxl, python-docx into vendor/…")
    VENDOR_DIR.mkdir(parents=True, exist_ok=True)
    proc = run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "-r",
            str(REQUIREMENTS_FILE),
            "-t",
            str(VENDOR_DIR),
        ],
        capture=False,
    )
    if proc.returncode == 0 and python_media_tools_installed():
        return StepResult(
            "Python document tools",
            True,
            "Installed into vendor/",
        )
    return StepResult(
        "Python document tools",
        False,
        python_media_tools_detail(),
        "python3 -m pip install -r requirements.txt -t vendor",
    )


def ffmpeg_installed() -> bool:
    return bool(which("ffmpeg"))


def install_ffmpeg() -> StepResult:
    """Install ffmpeg for tools/convert_audio.py (same binary the SoundCloud helper used)."""
    if ffmpeg_installed():
        return StepResult("ffmpeg", True, "Already installed")

    os_id = detect_os()
    print("\nInstalling ffmpeg…")
    try:
        if os_id == "macos":
            brew_ready = prepare_homebrew()
            if not brew_ready.ok:
                return StepResult(
                    "ffmpeg",
                    False,
                    brew_ready.detail,
                    brew_ready.action_needed or "brew install ffmpeg",
                )
            proc = run(["brew", "install", "ffmpeg"], capture=False)
            if proc.returncode == 0 or ffmpeg_installed():
                return StepResult("ffmpeg", True, "Installed via Homebrew")
            return StepResult(
                "ffmpeg",
                False,
                "brew install failed",
                "brew install ffmpeg",
            )
        if os_id == "windows":
            if not which("winget"):
                return StepResult(
                    "ffmpeg",
                    False,
                    "winget not found",
                    "Install ffmpeg from https://ffmpeg.org/download.html",
                )
            proc = run(
                [
                    "winget",
                    "install",
                    "--id",
                    "Gyan.FFmpeg",
                    "-e",
                    "--accept-package-agreements",
                    "--accept-source-agreements",
                ],
                capture=False,
            )
            if proc.returncode == 0 or ffmpeg_installed():
                return StepResult("ffmpeg", True, "Installed via winget")
            return StepResult(
                "ffmpeg",
                False,
                "winget install failed",
                "Install ffmpeg from https://ffmpeg.org/download.html",
            )
        if os_id == "linux":
            if which("apt-get"):
                run(["sudo", "apt-get", "update"], capture=False)
                run(["sudo", "apt-get", "install", "-y", "ffmpeg"], capture=False)
                if ffmpeg_installed():
                    return StepResult("ffmpeg", True, "Installed via apt")
            return StepResult(
                "ffmpeg",
                False,
                "No automatic installer succeeded",
                "sudo apt install ffmpeg",
            )
    except FileNotFoundError as exc:
        return StepResult("ffmpeg", False, f"Missing tool: {exc}", "Install ffmpeg")

    return StepResult(
        "ffmpeg",
        False,
        f"Unsupported OS: {platform.system()}",
        "Install ffmpeg from https://ffmpeg.org/download.html",
    )


def setup_discord_optional(*, skip_browser: bool) -> StepResult:
    """Optional backup talk track if VDO.Ninja has issues."""
    print("\nOptional: Discord as a backup call (not the primary recorder).")
    open_url(DISCORD_URL, skip_browser=skip_browser)
    return StepResult(
        "Discord (optional)",
        True,
        "Download page opened if needed",
        "Use only as talkback/backup — record in OBS, not Discord.",
    )


def check_disk_space() -> StepResult:
    """Warn if free space is tight for ~1 hour × 3 video recordings."""
    # Rough target: encourage ≥40 GB free for comfort.
    target_gb = 40
    try:
        usage = shutil.disk_usage(Path.home())
        free_gb = usage.free / (1024**3)
        ok = free_gb >= target_gb
        return StepResult(
            "Disk space",
            ok,
            f"About {free_gb:.0f} GB free on home volume",
            None
            if ok
            else f"Free up space — aim for ≥{target_gb} GB before a 1-hour "
            "three-cam record.",
        )
    except OSError as exc:
        return StepResult("Disk space", False, f"Could not check: {exc}")


def check_headphones_note() -> StepResult:
    """Always surface the headphones requirement."""
    return StepResult(
        "Headphones",
        True,
        "Reminder only (cannot detect automatically)",
        "All three people should wear headphones before recording.",
    )


def write_status_json(report: Report, path: Path) -> None:
    """Write a machine-readable status file next to this script."""
    payload = [
        {
            "name": r.name,
            "ok": r.ok,
            "detail": r.detail,
            "action_needed": r.action_needed,
        }
        for r in report.results
    ]
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote status: {path}")


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Install/verify free tools for a three-stream podcast "
            "(OBS + VDO.Ninja + Source Record + Resolve)."
        )
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Do not install or open browsers; only report what is present.",
    )
    parser.add_argument(
        "--skip-browser",
        action="store_true",
        help="Print URLs instead of opening the default browser.",
    )
    parser.add_argument(
        "--skip-optional",
        action="store_true",
        help="Skip Discord download page.",
    )
    parser.add_argument(
        "--status-file",
        type=Path,
        default=Path(__file__).resolve().parent / "setup-status.json",
        help="Where to write JSON status (default: ./setup-status.json).",
    )
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)
    report = Report()

    print("The Chudley Do Right Podcast — dependency installer")
    print(f"OS: {platform.system()} {platform.release()} ({detect_os()})")
    print(f"Python: {sys.version.split()[0]}")

    if args.check_only:
        if detect_os() == "macos":
            brew = locate_homebrew()
            report.add(
                StepResult(
                    "Homebrew",
                    bool(brew),
                    brew or "Not found",
                    None
                    if brew
                    else "Re-run without --check-only to install Homebrew",
                )
            )
        report.add(
            StepResult(
                "OBS Studio",
                obs_installed(),
                "Found" if obs_installed() else "Not found",
                None if obs_installed() else f"Install from {OBS_DOWNLOAD_URL}",
            )
        )
        report.add(
            StepResult(
                "OBS Source Record",
                source_record_installed(),
                "Found" if source_record_installed() else "Not found",
                None
                if source_record_installed()
                else f"Install from {OBS_SOURCE_RECORD_URL}",
            )
        )
        report.add(
            StepResult(
                "DaVinci Resolve",
                resolve_installed(),
                "Found" if resolve_installed() else "Not found",
                None
                if resolve_installed()
                else (
                    f"Install free from {RESOLVE_MAS_URL}"
                    if detect_os() == "macos"
                    else f"Download from {RESOLVE_DOWNLOAD_URL}"
                ),
            )
        )
        report.add(
            StepResult(
                "VDO.Ninja",
                True,
                "Browser app — visit https://vdo.ninja when recording",
            )
        )
        report.add(
            StepResult(
                "Python document tools",
                python_media_tools_installed(),
                python_media_tools_detail(),
                None
                if python_media_tools_installed()
                else "python3 -m pip install -r requirements.txt -t vendor",
            )
        )
        report.add(
            StepResult(
                "ffmpeg",
                ffmpeg_installed(),
                "Found" if ffmpeg_installed() else "Not found",
                None if ffmpeg_installed() else "brew install ffmpeg",
            )
        )
        report.add(setup_live_destination(write=False))
    else:
        if detect_os() == "macos":
            report.add(prepare_homebrew())
        report.add(install_obs())
        report.add(install_source_record(skip_browser=args.skip_browser))
        report.add(setup_resolve(skip_browser=args.skip_browser))
        report.add(setup_vdo_ninja(skip_browser=args.skip_browser))
        report.add(install_python_media_tools())
        report.add(install_ffmpeg())
        report.add(setup_live_destination(write=True))
        if not args.skip_optional:
            report.add(setup_discord_optional(skip_browser=args.skip_browser))

    report.add(check_disk_space())
    report.add(check_headphones_note())
    write_status_json(report, args.status_file)
    report.print_summary()

    # Non-zero if required pieces are still missing after an install attempt.
    required = {"OBS Studio", "OBS Source Record", "DaVinci Resolve"}
    missing = [
        r for r in report.results if r.name in required and not r.ok
    ]
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
