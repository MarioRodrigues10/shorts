#!/usr/bin/env python3
"""shorts-flow: keep your Shorts workspace tidy (the layout is in <workspace>/README.md).

  shorts-flow status                         what is in Ready / Scheduled / On trial, loose files to tidy
  shorts-flow tidy                           file loose exports in Ready/ into Ready/<date> <name>/ (newest on top,
                                             older versions and thumbnail experiments into drafts/), and tell Shorts
                                             where its exports went
  shorts-flow stage "<folder>" scheduled|trial [--note "..."]
                                             move a Ready folder to Ready/Scheduled/ (queued on a platform, not live)
                                             or Ready/On trial/ (an Instagram Trial Reel that has not graduated)
  shorts-flow posted "<folder>" --where "Instagram, TikTok" [--link URL] [--date YYYY-MM-DD]
                                             move a folder to Posted/YYYY-MM/ and add it to Posted/index.md
  shorts-flow archive "<folder>" [--why "..."]
                                             move a folder to Archive/Not posted YYYY-MM/ (never posted, kept on purpose)

The workspace root comes from ~/.config/shorts-studio/workspace.json (written by shorts-setup)."""
import json, os, re, sys, time
from pathlib import Path

CFG = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "shorts-studio" / "workspace.json"
if not CFG.exists():
    sys.exit(f"No workspace yet ({CFG}). Run: python3 <repo>/.claude/skills/shorts-setup/scripts/setup_workspace.py")
ROOT = Path(json.load(open(CFG))["root"]).expanduser()
READY, POSTED, ARCHIVE = ROOT / "Ready", ROOT / "Posted", ROOT / "Archive"
STAGES = {"scheduled": READY / "Scheduled", "trial": READY / "On trial"}
STAGE_DIRS = {d.name for d in STAGES.values()}
SHORTS = [Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "shorts-studio"]
VID = {".mp4", ".mov", ".mkv", ".webm"}


def base_name(p):
    """'My video v3.1 (Claude edit).srt' -> 'My video'; 'Ep1 - THUMBNAIL.jpg' -> 'Ep1'."""
    s = p.stem
    s = re.sub(r"\s+-\s+(THUMBNAIL|thumb_\d+|YouTube package|package)$", "", s, flags=re.I)
    s = re.sub(r"\s*\((Claude|my) edit\)$", "", s, flags=re.I)
    s = re.sub(r"\s+v\d+(\.\d+)?$", "", s)
    return s.strip()


def shorts_relink(mapping):
    """Shorts projects remember where their exports went: point them at the new place."""
    for base in SHORTS:
        for f in base.glob("projects2/*.json"):
            s = f.read_text()
            if not any(k in s for k in mapping):
                continue
            j = json.loads(s)
            for e in j.get("exports", []) or []:
                if e.get("path") in mapping:
                    e["path"] = mapping[e["path"]]
            tmp = f.with_suffix(".tmp"); tmp.write_text(json.dumps(j)); os.replace(tmp, f)


def folders(*bases):
    return [d for b in bases if b.is_dir() for d in sorted(b.iterdir()) if d.is_dir() and d.name not in STAGE_DIRS and not d.name.startswith(".")]


def find(folder):
    src = Path(folder).expanduser()
    if src.is_dir():
        return src
    hits = [d for d in folders(READY, *STAGES.values()) if folder.lower() in d.name.lower()]
    if len(hits) != 1:
        sys.exit(f"no single folder matches {folder!r}: {[h.name for h in hits]}")
    return hits[0]


def move(src, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        dest = dest.with_name(dest.name + time.strftime(" (%H%M%S)"))
    mapping = {str(p): str(dest / p.relative_to(src)) for p in src.rglob("*") if p.is_file()}
    src.rename(dest); shorts_relink(mapping)
    return dest


def tidy():
    loose = [p for p in READY.iterdir() if p.is_file() and not p.name.startswith(".")]
    groups = {}
    for p in loose:
        groups.setdefault(base_name(p), []).append(p)
    mapping = {}
    for name, files in groups.items():
        existing = [d for d in folders(READY) if d.name[11:] == name]
        vids = sorted([p for p in files if p.suffix.lower() in VID], key=lambda p: p.stat().st_mtime)
        first = min(p.stat().st_mtime for p in files)
        folder = existing[0] if existing else READY / f"{time.strftime('%Y-%m-%d', time.localtime(first))} {name}"
        folder.mkdir(exist_ok=True)
        main = vids[-1].stem if vids else None
        if vids:  # the newest video is the one to post; older ones already on top go to drafts
            for old in [q for q in folder.iterdir() if q.is_file() and q.suffix.lower() in VID | {".srt", ".txt"}]:
                if old.stat().st_mtime < vids[-1].stat().st_mtime and "(Claude edit)" in old.stem:
                    d = folder / "drafts"; d.mkdir(exist_ok=True)
                    mapping[str(old)] = str(d / old.name); old.rename(d / old.name)
        for p in files:
            n = p.name
            if re.search(r" - THUMBNAIL", n, re.I):
                dest = folder / ("Thumbnail" + p.suffix)
            elif re.search(r" - thumb_\d+", n, re.I):
                dest = folder / "drafts/thumbnails" / n
            elif re.search(r"package", n, re.I):
                dest = folder / re.sub(r"^.*? - ", "", n)
            elif p.suffix.lower() in VID | {".srt", ".txt"} and p.stem != main:
                dest = folder / "drafts" / n
            else:
                dest = folder / n
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists():
                dest = dest.with_name(f"{dest.stem} ({time.strftime('%H%M%S')}){dest.suffix}")
            mapping[str(p)] = str(dest); p.rename(dest)
            print(f"{p.name}  ->  {dest.relative_to(ROOT)}")
    shorts_relink(mapping)
    if not mapping:
        print("Ready/ is tidy.")


def stage(folder, kind, note=""):
    src = find(folder); dest = STAGES[kind] / src.name
    if src != dest:
        dest = move(src, dest)
    if note:
        with open(dest / "status.md", "a") as f:
            f.write(f"- {time.strftime('%Y-%m-%d %H:%M')} {note}\n")
    print(f"{src.name}  ->  {dest.relative_to(ROOT)}")


def posted(folder, where, link="", date=None):
    src = find(folder); today = date or time.strftime("%Y-%m-%d")
    dest = move(src, POSTED / today[:7] / src.name)
    idx = POSTED / "index.md"
    lines = idx.read_text().splitlines() if idx.exists() else ["# Posted", "", "| Date | Video | Where | Link |", "|---|---|---|---|"]
    at = next(i for i, l in enumerate(lines) if l.startswith("|---")) + 1
    while at < len(lines) and lines[at].startswith("| ") and lines[at][2:12] > today:  # newest first
        at += 1
    lines.insert(at, f"| {today} | [{src.name[11:]}](<{dest.relative_to(POSTED)}>) | {where} | {link} |")
    idx.write_text("\n".join(lines) + "\n")
    print(f"{src.name}  ->  {dest.relative_to(ROOT)}  ({where})")


def archive(folder, why=""):
    src = find(folder); dest = move(src, ARCHIVE / f"Not posted {time.strftime('%Y-%m')}" / src.name)
    if why:
        with open(dest / "status.md", "a") as f:
            f.write(f"- {time.strftime('%Y-%m-%d %H:%M')} archived: {why}\n")
    print(f"{src.name}  ->  {dest.relative_to(ROOT)}")


def status():
    for title, base in (("Ready", READY), ("Scheduled", STAGES["scheduled"]), ("On trial", STAGES["trial"])):
        ds = folders(base)
        print(f"{title} ({len(ds)})")
        for d in ds:
            v = [p.name for p in d.iterdir() if p.suffix.lower() in VID]
            print(f"  {d.name:<44} {', '.join(v)}")
    loose = [p.name for p in READY.iterdir() if p.is_file() and not p.name.startswith(".")]
    if loose:
        print(f"\n{len(loose)} loose file(s) in Ready/: run `shorts-flow tidy`")


if __name__ == "__main__":
    a = sys.argv[1:]
    opt = lambda k, d="": a[a.index(k) + 1] if k in a else d
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
    elif a[0] == "tidy":
        tidy()
    elif a[0] == "status":
        status()
    elif a[0] == "stage" and len(a) >= 3 and a[2] in STAGES:
        stage(a[1], a[2], opt("--note"))
    elif a[0] == "posted" and len(a) >= 2:
        posted(a[1], opt("--where", "not recorded"), opt("--link"), opt("--date") or None)
    elif a[0] == "archive" and len(a) >= 2:
        archive(a[1], opt("--why"))
    else:
        print(__doc__)
