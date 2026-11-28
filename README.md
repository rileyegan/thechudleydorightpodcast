# The Chudley Do Right Podcast

Free three-stream interview setup: two hosts + one remote guest, each with a
dedicated video feed and audio level in OBS.

## What you need (hardware)

- Webcam + microphone for each host (you already have these)
- Headphones for **everyone** (wired preferred — stops echo)
- Stable internet for the guest (Ethernet if possible)
- Roughly **40+ GB** free disk for a one-hour three-cam record

## Software this repo installs / opens

| Tool | Role | Cost |
| --- | --- | --- |
| [OBS Studio](https://obsproject.com) | Mix + record | Free |
| [VDO.Ninja](https://vdo.ninja) | Three separate remote A/V streams | Free |
| [Source Record](https://obsproject.com/forum/resources/source-record.1285/) | One file (video+audio) per person | Free |
| [DaVinci Resolve](https://www.blackmagicdesign.com/products/davinciresolve) | Sync, edit, export | Free tier |
| Discord (optional) | Backup talk track only | Free |
| pypdf / openpyxl / python-docx | PDF, Excel, Word helpers in `tools/` | Free |
| [ffmpeg](https://ffmpeg.org) | Convert/extract audio for publishing | Free |

## Quick start

```bash
# =============================================================================
# COMMAND GLOSSARY — tools used below
# -----
# cd       Change directory. Here: enter this repo folder.
# python3  Python interpreter. Here: run the installer script.
# =============================================================================

# Enter the podcast repo folder (adjust the path if yours differs).
# Safety: only changes the shell's working directory.
cd thechudleydorightpodcast

# Install/verify OBS, Source Record, Resolve, ffmpeg, and Python helpers.
# Safety: may call brew/winget/flatpak/apt/mas (can ask for your password
# or App Store sign-in). Homebrew's install.sh is saved to a file, not piped.
python3 install_podcast_stack.py
```

Check-only mode (no installs, no browser):

```bash
# Report what is already installed. Changes nothing.
python3 install_podcast_stack.py --check-only
```

## Mac package for Bobby

A zip Bobby can unzip and run in Terminal (or double-click `install.command`):

```bash
# Rebuild the zip (writes dist/ and copies to Desktop when possible).
chmod +x mac-setup/pack-for-bobby.sh
./mac-setup/pack-for-bobby.sh
```

Bobby's steps are in `mac-setup/START-HERE.txt`. A sendable blurb is
`mac-setup/MESSAGE-TO-BOBBY.txt`.

## Session flow

1. One host is **director** in OBS.
2. Open VDO.Ninja; create **one guest link per person** (Host A, Host B, Guest).
3. In OBS, add three **Browser Sources** (one per person).
4. Set **per-person levels** in the OBS audio mixer (aim about −12 to −6 dB).
5. Turn on **Source Record** for each source so you get three separate files.
6. Everyone wears headphones. Clap once on camera for sync.
7. Record the hour. Later, sync the three clips in DaVinci Resolve.

## Live stream (optional)

Public viewers are not on VDO.Ninja. OBS can send the same mixed program to
YouTube, Twitch, or a custom RTMP host, then either website embeds that
player. The destination is still unchosen — fill in the blanks later:

- Playbook: [`live-stream/README.md`](live-stream/README.md)
- The installer copies [`live-stream/destination.example.json`](live-stream/destination.example.json)
  to `live-stream/destination.json` (gitignored) when that file is missing.
  Fill it in once you pick Riley's site or Bobby's, plus an ingest host
- Drop [`live-stream/embed.example.html`](live-stream/embed.example.html) on
  that site
- `python3 live-stream/check_destination.py` reports what is still blank

You can record and stream at the same time. Keep Source Record running even
when live, so the edit in Resolve is unchanged.

## Document and audio helpers (from datastuff)

PDF / Word / Excel readers and ffmpeg convert — without the bank, job, or
rebate pipelines. Details: [`tools/README.md`](tools/README.md).

```bash
python3 -m pip install -r requirements.txt -t vendor
python3 tools/check_tools.py --self-test
python3 tools/pdf_text.py guest-bio.pdf
python3 tools/convert_audio.py mix.mkv -o episode.mp3
```

## Publish this folder as its own GitHub repo

This cloud agent cannot create `rileyegan/thechudleydorightpodcast` (token is
scoped to other repos). On your Mac/PC, after cloning or copying this folder:

```bash
# =============================================================================
# COMMAND GLOSSARY
# -----
# cd     Enter the project folder.
# python3  Run the publisher. Here: gh repo create + git push.
# =============================================================================

# Create github.com/rileyegan/thechudleydorightpodcast and push these files.
# Safety: needs your logged-in `gh` CLI; creates a NEW public repo; pushes main.
python3 publish_github_repo.py
```

Or do it by hand with `gh repo create` (see comments inside that script).

## License

Setup scripts and docs in this folder are for the podcast project. Third-party
apps keep their own licenses (OBS GPL, etc.).
