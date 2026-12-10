#!/bin/sh
# =============================================================================
# COMMAND GLOSSARY — tools this script may invoke
# -----
# uname           Reports the OS. Here: refuse to run on non-Mac.
# xcode-select    Apple command-line tools. Here: required before Homebrew/Python.
# brew            Homebrew. Here: installs Python when the system Python is too old.
# curl            Downloads Homebrew's install.sh to a file when brew is missing.
# python3         Interpreter. Here: runs install_podcast_stack.py.
# chmod           Marks the installer executable.
# =============================================================================
#
# Mac bootstrap for The Chudley Do Right Podcast.
# Run from Terminal after unzipping the package:
#
#   chmod +x mac-setup/install-mac.sh
#   ./mac-setup/install-mac.sh
#
# Extra flags are forwarded to install_podcast_stack.py, for example:
#   ./mac-setup/install-mac.sh --check-only
#   ./mac-setup/install-mac.sh --skip-browser
#
set -e

ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "The Chudley Do Right Podcast — Mac installer"
echo "Folder: $ROOT"
echo

if [ "$(uname -s)" != "Darwin" ]; then
    echo "This package is for Mac. This computer reports: $(uname -s)"
    exit 1
fi

if ! xcode-select -p >/dev/null 2>&1; then
    echo "Apple's Command Line Tools are missing (needed once for Python/Homebrew)."
    echo "A system dialog should appear. Install them, then run this script again."
    xcode-select --install || true
    exit 1
fi

add_brew_path() {
    if [ -x /opt/homebrew/bin/brew ]; then
        eval "$(/opt/homebrew/bin/brew shellenv)"
    elif [ -x /usr/local/bin/brew ]; then
        eval "$(/usr/local/bin/brew shellenv)"
    fi
}

install_homebrew() {
    echo "Installing Homebrew…"
    echo "Downloading the official install.sh, then running that file."
    echo "It may ask for your Mac password."
    script="$(mktemp)"
    # Safety: save the script, then run the file. Does not pipe curl into bash.
    curl -fsSL -o "$script" https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh
    NONINTERACTIVE=1 /bin/bash "$script"
    rm -f "$script"
    add_brew_path
}

python_ok() {
    command -v python3 >/dev/null 2>&1 || return 1
    python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)'
}

add_brew_path

if ! python_ok; then
    if ! command -v brew >/dev/null 2>&1; then
        install_homebrew
    fi
    if ! command -v brew >/dev/null 2>&1; then
        echo "Python 3.9+ is missing, and Homebrew did not install."
        echo "Install Homebrew from https://brew.sh and run this script again."
        exit 1
    fi
    echo "Installing Python 3 with Homebrew…"
    # Safety: official brew formula name.
    brew install python
fi

if ! python_ok; then
    echo "python3 is still missing or older than 3.9. Open a new Terminal and retry."
    exit 1
fi

echo "Using: $(command -v python3) ($(python3 -c 'import sys; print(sys.version.split()[0])'))"
echo

# Default: skip Discord download. OBS, ffmpeg, Python libs, VDO.Ninja,
# Source Record, Resolve, and the live-stream destination file still run.
if [ "$#" -eq 0 ]; then
    set -- --skip-optional
fi

# Safety: argv only. Homebrew's installer, when needed, is a downloaded file.
exec python3 "$ROOT/install_podcast_stack.py" "$@"
