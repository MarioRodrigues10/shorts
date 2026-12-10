#!/usr/bin/env python3
"""Study a reel from its URL and write the brief to remake it with your own footage.

  remake.py URL [--out DIR]

Downloads the reel (yt-dlp, local study only: never repost, never commit it), makes an 8-frame contact sheet, a
transcript when faster-whisper is installed in the Shorts venv, and writes <id>.remake.md next to them with the
facts (uploader, caption, sound, views, length) and the checklist Claude fills in. LOOK at the sheet: the hook in
the first 2 s, the number of shots, who is on screen, the sound, the payoff. Then write a spec
(references/specs.md) and run build_reel.py."""
import json, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import reelkit as K


def main():
    a = sys.argv[1:]
    if not a: sys.exit(__doc__)
    url = a[0]; root = K.ws()["root"]
    out = Path(a[a.index("--out") + 1]).expanduser() if "--out" in a else root / "References"
    out.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["yt-dlp", "--no-playlist", "-q", "--no-warnings", "-f", "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b", "--merge-output-format", "mp4",
                        "-o", str(out / "%(id)s.%(ext)s"), "--write-info-json", "--print", "after_move:filepath", url], capture_output=True, text=True)
    if r.returncode: sys.exit(f"yt-dlp failed: {r.stderr[-600:]}")
    mp4 = Path(r.stdout.strip().splitlines()[-1]); meta = {}
    ij = mp4.with_suffix(".info.json")
    if ij.exists():
        m = json.load(open(ij)); meta = {k: m.get(k) for k in ("title", "description", "uploader", "track", "artist", "view_count", "like_count", "comment_count", "duration", "upload_date")}
    dur = float(K.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", mp4]))
    ts = [0.3, 1.5] + [round(dur * i / 7, 2) for i in range(1, 7)]
    sel = "+".join(f"eq(n\\,{int(t * 30)})" for t in ts); sheet = out / f"{mp4.stem}_sheet.jpg"
    K.run(["ffmpeg", "-v", "error", "-y", "-i", mp4, "-vf", f"fps=30,select='{sel}',scale=270:-2,tile=4x2", "-frames:v", "1", sheet])
    txt = out / f"{mp4.stem}.txt"; py = K.REPO / ".venv/bin/python"
    if py.exists() and not txt.exists():
        code = ("import sys,subprocess,numpy as np;from faster_whisper import WhisperModel;m=WhisperModel('base',device='cpu',compute_type='int8',cpu_threads=4);"
                "raw=subprocess.run(['ffmpeg','-v','error','-i',sys.argv[1],'-ac','1','-ar','16000','-f','s16le','-'],capture_output=True).stdout;"
                "s,_=m.transcribe(np.frombuffer(raw,np.int16).astype(np.float32)/32768);print('\\n'.join(f'[{x.start:.1f}-{x.end:.1f}] {x.text.strip()}' for x in s))")
        p = subprocess.run(["nice", "-n", "15", str(py), "-c", code, str(mp4)], capture_output=True, text=True)
        txt.write_text(p.stdout if p.returncode == 0 else "(no transcript)")
    sound = " - ".join(x for x in (meta.get("track"), meta.get("artist")) if x) or "(none listed: listen to it, then K.fetch_audio('<song name>'))"
    brief = out / f"{mp4.stem}.remake.md"
    brief.write_text(f"""# Remake: {meta.get('title') or mp4.stem}

Source: {url}  (study only)
Uploader: {meta.get('uploader')}  |  length {dur:.1f}s  |  views {meta.get('view_count')}  likes {meta.get('like_count')}  comments {meta.get('comment_count')}
Sound: {sound}
Caption: {(meta.get('description') or '')[:300]}

Contact sheet: {sheet}  (open it and look)
Transcript: {txt if txt.exists() else '(none: install the Shorts venv for faster-whisper)'}

## Fill in (one line each)
- Format: list over one clip | one-line text over footage | skit | label over action | other
- Why it works (the twist, the relatable pain, the contrast with the shot):
- Hook (first 2 s) and where it sits on screen:
- Shots: how many, what kind (deadpan look, typing, walking, screen):
- Sound and where it enters (a downbeat? the drop?):
- What changes in the remake (YOUR topic, YOUR footage, a true detail of yours; never copy the original text):

Then write a spec (references/specs.md) and run: build_reel.py <spec.json>
""")
    print(json.dumps({"brief": str(brief), "sheet": str(sheet), "video": str(mp4), "sound": sound, "views": meta.get("view_count")}, indent=1))


if __name__ == "__main__":
    main()
