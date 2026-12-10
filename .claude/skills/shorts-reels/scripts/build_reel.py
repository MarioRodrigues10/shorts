#!/usr/bin/env python3
"""Build reels from a spec file: footage + timed cards/text + a song -> a Shorts project -> an exported mp4 in Ready/.

  build_reel.py spec.json [spec2.json ...] [--app] [--no-export] [--keep]

  default      builds on a throwaway Shorts instance (:7378), exports, files the mp4 + post.json into
               <workspace>/Ready/<date> <title>/, stops the instance. Your app and projects are never touched.
  --app        creates the project in your running app (:7377) instead and does not export: open it, tweak it
               by hand, export it from the UI (shorts-flow tidy files the result).
  --no-export  stops after saving the project on the instance (prints its id).
  --keep       leave the instance running (several builds in a row: pass all specs in one call instead).

A spec is JSON (see references/specs.md):
  list : {"format":"list","title":"Tech words","footage":{"path":"2026-12/clip.mp4","start":8.0},"song":"Library/Music/x.mp3",
          "hook":["tech words","and where they came from"],
          "items":[{"head":"Bug","sub":"Grace Hopper, 1947","logo":"Library/Logos/x.png"}],
          "end":["follow for more","tech facts"],"caption":"tech words and where they came from","tags":"#tech #startup"}
  text : {"format":"text","title":"...","footage":{...},"song":"...","song_start":null,"rows":["line one","line two"],
          "duration":6.5,"caption":"...","tags":"..."}
Paths are relative to the workspace (Footage/ for footage, Library/Music for songs) or absolute."""
import json, shutil, subprocess, sys, time, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
SK = HERE.parents[1] / "shorts-edit/scripts"
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(SK))
import reelkit as K
from reellib import Reel

APP, INST = "http://127.0.0.1:7377", "http://127.0.0.1:7378"


def resolve(p, *bases):
    q = Path(p).expanduser()
    if q.is_absolute() and q.exists(): return q
    for b in bases:
        if (b / p).exists(): return b / p
    sys.exit(f"missing file: {p} (looked in {[str(b) for b in bases]})")


def build(spec, api, wsc):
    root = wsc["root"]; title = spec["title"]; slug = "".join(c if c.isalnum() else "-" for c in title.lower()).strip("-")[:40]
    wd = K.work_dir(slug); fmt = spec.get("format", "list")
    clip = resolve(spec["footage"]["path"], root / "Footage", root); start = float(spec["footage"].get("start", 0))
    song = resolve(spec["song"], root / "Library/Music", root) if spec.get("song") else None
    r = Reel(api, title)
    if fmt == "list":
        items = spec["items"]; assert items, "a list reel needs items"
        if song:
            mp = K.music_plan(song, len(items)); T, D = mp["times"], mp["D"]; ss, fo = mp["start"], mp["fade_out"]
            print(f"  {title}: {mp['bpm']} bpm, song enters at {ss}s, length {D:.1f}s, beat alignment {mp.get('align')} (>1.5 is good)")
        else:
            D = 2.2 + 1.9 * len(items) + 2.0; T = [0, 2.2] + [round(2.2 + 1.9 * (i + 1), 3) for i in range(len(items))] + [D]; ss = fo = 0
        r.footage(clip, start, D)
        r.image(K.text_png(wd / "hook.png", spec["hook"], 0.54, size=58), 0, T[1])
        for i, it in enumerate(items):
            logo = resolve(it["logo"], root / "Library/Logos", root) if it.get("logo") else None
            r.image(K.card_png(wd / f"card{i}.png", it["head"], it.get("sub", ""), logo), T[1 + i], T[2 + i])
        r.image(K.text_png(wd / "end.png", spec.get("end", ["follow for more"]), 0.54, size=62), T[-2], D)
    elif fmt == "text":
        D = float(spec.get("duration", 6.5)); ss = spec.get("song_start"); fo = 0.3
        if song and ss is None:
            mp = K.music_plan(song, 1); ss = mp["start"]
        r.footage(clip, start, D)
        r.image(K.text_png(wd / "text.png", spec["rows"], spec.get("y", 0.64), size=spec.get("size", 50)), 0, D)
    else:
        sys.exit(f"unknown format {fmt!r} (list | text)")
    if song: r.music(song, at=0, start=ss or 0, dur=D, fade_out=fo)
    pid, _ = r.save()
    return pid, D


def ensure_instance():
    try: urllib.request.urlopen(INST + "/api/ping", timeout=2); return False
    except Exception: pass
    subprocess.run(["bash", str(SK / "instance.sh"), "start"], check=True, capture_output=True); return True


def export(pid, title, wsc, spec):
    subprocess.run([sys.executable, str(SK / "export.py"), pid, "--port", "7378"], check=True)
    out = Path.home() / ".cache/shorts-edit-instance/out" / f"{title}.mp4"
    day = time.strftime("%Y-%m-%d"); dest = wsc["root"] / "Ready" / f"{day} {title}"; dest.mkdir(parents=True, exist_ok=True)
    shutil.move(str(out), dest / f"{title}.mp4")
    cap = (spec.get("caption", title) + "  " + spec.get("tags", "")).strip()
    post = {"file": f"{title}.mp4", "instagram": {"caption": cap, "share_to_feed": True, "trial": spec.get("trial")},
            "youtube": {"title": (spec.get("youtube_title") or title)[:95], "description": cap, "privacy": "public", "publish_at": None},
            "tiktok": {"caption": cap}}
    (dest / "post.json").write_text(json.dumps(post, indent=1, ensure_ascii=False))
    print("  ->", K.check_sheet(str(dest / f"{title}.mp4"))); return dest


if __name__ == "__main__":
    a = sys.argv[1:]; specs = [x for x in a if not x.startswith("--")]
    if not specs: sys.exit(__doc__)
    wsc = K.ws(); use_app = "--app" in a
    started = False if use_app else ensure_instance()
    try:
        for s in specs:
            spec = json.load(open(s)); print(f"building {spec['title']!r}")
            pid, D = build(spec, APP if use_app else INST, wsc)
            if use_app: print(f"  project {pid} is in your app: {APP}/#/p/{pid}")
            elif "--no-export" in a: print(f"  project {pid} saved on the instance")
            else: print(f"  filed in {export(pid, spec['title'], wsc, spec)}")
    finally:
        if started and "--keep" not in a:
            subprocess.run(["bash", str(SK / "instance.sh"), "stop"], capture_output=True)
            shutil.rmtree(Path.home() / ".cache/shorts-edit-instance", ignore_errors=True)
