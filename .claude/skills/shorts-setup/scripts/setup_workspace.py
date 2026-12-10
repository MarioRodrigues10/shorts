#!/usr/bin/env python3
"""Create a Shorts workspace: the folder layout, README, config and the `shorts-flow` command.

  setup_workspace.py [ROOT] [--timezone Europe/Lisbon] [--no-link]

ROOT defaults to ~/Videos/Shorts. Safe to run again: it only creates what is missing and never touches files.
Writes ~/.config/shorts-studio/workspace.json (root, timezone, posting slots), points Shorts' export folder at
ROOT/Ready when none is set, creates edit-notes.md if missing, links `shorts-flow` into ~/.local/bin and prints a
doctor table of the tools the other skills use."""
import argparse, json, os, shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONF = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "shorts-studio"
DIRS = ["Footage", "References", "Library/Music", "Library/SFX", "Library/Stickers", "Library/Logos", "Library/Graphics",
        "Library/Images", "Library/Clips", "Library/Faces", "Ready/Scheduled", "Ready/On trial", "Posted", "Archive/Throwback"]
README = """# Shorts workspace

Everything the Shorts skills read and write lives here. One flow: **Setup -> Build reels -> Schedule -> Out**.

| Folder | What is in it | Rule |
|---|---|---|
| `Footage/YYYY-MM/` | Raw recordings (phone, OBS, voice memos) by recording date | Never rename or move: Shorts projects link to them. |
| `References/` | Reels you study or remake (downloaded by `remake.py`) | Local study only. Never repost, never commit. |
| `Library/` | `Music`, `SFX`, `Stickers`, `Logos`, `Graphics`, `Images`, `Clips`, `Faces` | Reusable in any video. |
| `Ready/<date> <name>/` | Finished, not posted: the video, `post.json` (captions per platform), thumbnail, `drafts/` | `shorts-flow tidy` files new exports into their own folder. |
| `Ready/Scheduled/` | Queued on a platform (the AWS queue, an app, YouTube `publish_at`), not live yet | `shorts-flow stage "<folder>" scheduled`; `status.md` says where and when. |
| `Ready/On trial/` | Instagram Trial Reels that have not graduated | `shorts-flow stage "<folder>" trial`. |
| `Posted/YYYY-MM/` | Live. `Posted/index.md` lists date, where and link | `shorts-flow posted "<folder>" --where "Instagram, TikTok" --link URL`. |
| `Archive/` | `Not posted YYYY-MM/` (kept on purpose), `Throwback`, old projects | `shorts-flow archive "<folder>" --why "..."`. |

## The commands
- `shorts-flow status | tidy | stage | posted | archive` keeps the folders honest (`shorts-flow --help`).
- **Build:** ask Claude Code for "N reels", or "remake <reel URL>". See the `shorts-reels` skill.
- **Schedule:** `shortsq.py add "<folder>" "YYYY-MM-DD HH:MM"` queues an Instagram Reel on your own AWS account
  so it posts with the laptop off. See the `shorts-schedule` skill.

Your preferences (brand, words your voice gets wrong, what you never post) go in
`~/.config/shorts-studio/edit-notes.md`; every skill reads it first.
"""
NOTES = """# My edit notes (every Shorts skill reads this first)

## Channel
- Name / handle:
- What I post about:
- Audience and language:

## Look
- Brand colours:
- Fonts / caption style I like:
- Logos and stickers live in: Library/Stickers, Library/Logos

## Rules (things I never post)
-

## Words the transcriber gets wrong for my voice
-
"""
DEFAULT_SLOTS = [{"time": "12:00", "kind": "normal"}, {"time": "18:00", "kind": "normal"}, {"time": "21:00", "kind": "trial"}]


def tz_guess():
    if os.environ.get("TZ"): return os.environ["TZ"]
    try:
        r = subprocess.run(["timedatectl", "show", "-p", "Timezone", "--value"], capture_output=True, text=True).stdout.strip()
        if r: return r
    except Exception: pass
    return "UTC"


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("root", nargs="?", default="~/Videos/Shorts")
    ap.add_argument("--timezone"); ap.add_argument("--no-link", action="store_true"); a = ap.parse_args()
    root = Path(a.root).expanduser().resolve(); made = []
    for d in DIRS:
        p = root / d
        if not p.exists(): p.mkdir(parents=True); made.append(d)
    for name, text in (("README.md", README), ("Posted/index.md", "# Posted\n\n| Date | Video | Where | Link |\n|---|---|---|---|\n")):
        if not (root / name).exists(): (root / name).write_text(text); made.append(name)
    CONF.mkdir(parents=True, exist_ok=True)
    wf = CONF / "workspace.json"; w = json.load(open(wf)) if wf.exists() else {}
    w.update(root=str(root)); w.setdefault("timezone", a.timezone or tz_guess()); w.setdefault("slots", DEFAULT_SLOTS)
    if a.timezone: w["timezone"] = a.timezone
    json.dump(w, open(wf, "w"), indent=1)
    if not (CONF / "edit-notes.md").exists(): (CONF / "edit-notes.md").write_text(NOTES); made.append("~/.config/shorts-studio/edit-notes.md")
    cf = CONF / "config.json"; c = json.load(open(cf)) if cf.exists() else {}
    if not c.get("export_dir"):
        c["export_dir"] = str(root / "Ready"); json.dump(c, open(cf, "w"), indent=1); made.append("Shorts export folder -> Ready/")
    linked = ""
    if not a.no_link:
        bindir = Path.home() / ".local/bin"; bindir.mkdir(parents=True, exist_ok=True); link = bindir / "shorts-flow"
        if not link.exists() and not link.is_symlink():
            link.symlink_to(HERE / "flow.py"); (HERE / "flow.py").chmod(0o755); linked = f"linked {link}"
    print(f"Workspace: {root}")
    print("Created:", ", ".join(made) if made else "nothing (already complete)")
    if linked: print(linked, "(make sure ~/.local/bin is on your PATH)")
    print(f"Timezone for scheduling: {w['timezone']}   slots: {w['slots']}  (edit {wf})\n")
    print("Doctor (what each skill needs):")
    for tool, why, need in (("ffmpeg", "everything", True), ("python3", "everything", True), ("yt-dlp", "remake from a URL, popular songs", False),
                            ("aws", "scheduling on your AWS account", False), ("adb", "pulling footage from an Android phone", False),
                            ("bun", "building the Shorts web app (setup.sh)", False)):
        print(f"  {'ok     ' if shutil.which(tool) else ('MISSING' if need else 'missing')}  {tool:<8} {why}")


if __name__ == "__main__":
    main()
