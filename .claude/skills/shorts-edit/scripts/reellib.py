"""Build a Shorts project for a REEL: footage + timed overlays (PNG cards, text layers) + a music track.

shortslib.Edit builds a project from a TRANSCRIPT cut plan (talking head). Reels (list reels, text
cards, meme templates) have no transcript: one or a few clips, things that appear on beats, a song.
This is the same project format, so the result opens in the Shorts app (move a card, retime a line,
swap the song) and exports with export.py like any other project.

    import sys; sys.path.insert(0, "<repo>/.claude/skills/shorts-edit/scripts")
    from reellib import Reel
    r = Reel("http://127.0.0.1:7378", "Internships at companies you know")
    r.footage("~/Videos/clip.mp4", start=8.0, dur=14.1)          # muted: the song carries the sound
    r.image("hook.png", 0, 2.4)                                   # full-frame transparent PNG
    r.image("card1.png", 2.4, 4.4)
    r.text("*Never* apologise", 0, 3, preset="minimal", y=0.6)    # a real, editable text layer
    r.music("song.mp3", at=0, start=98.8, dur=14.1, fade_out=0.3) # start = where in the song it enters
    pid, project = r.save()                                       # then: export.py <pid>

Times are TIMELINE seconds. Image overlays are canvas-sized PNGs by default (scale 1); pass x/y/scale
for a sticker-sized one.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from shortslib import FPS, TEXT_PRESETS, Edit, api, snap, uid


class Reel:
    def __init__(self, api_base, name, canvas=(1080, 1920)):
        self.api, self.name, self.canvas = api_base.rstrip("/"), name, canvas
        self.clips, self.overlays, self.texts, self.audio = [], [], [], []
        self.media_ids = {}
        self.t = 0.0

    def _media(self, path):
        path = str(Path(path).expanduser().resolve())
        if path not in self.media_ids:
            self.media_ids[path] = api(self.api, "/api/media/import", {"path": path})["id"]
        return self.media_ids[path]

    def _duration(self, mid):
        return api(self.api, f"/api/media?ids={mid}")[0]["duration"]

    def footage(self, path, start, dur, zoom=1.0, x=0.0, y=0.0, mute=True, fit="fill"):
        """Next clip on the main track (they play back to back). Muted by default."""
        mid = self._media(path)
        c = {"id": uid(), "mid": mid, "in": round(start, 3), "out": round(start + dur, 3), "speed": 1, "volume": 1,
             "mute": mute, "afadeIn": 0, "afadeOut": 0, "fit": fit, "zoom": zoom, "zoomEnd": None, "x": x, "y": y,
             "effect": "none", "gap": 0, "start": round(self.t, 3)}
        self.t += dur
        self.clips.append(c)
        return c

    def image(self, path, start, until, x=0.5, y=0.5, scale=1.0, fade=(0.0, 0.0), rotate=0):
        o = {"id": uid(), "mid": self._media(path), "start": snap(start), "in": 0, "out": round(until - start, 3), "speed": 1,
             "volume": 1, "mute": False, "x": x, "y": y, "scale": scale, "opacity": 1, "cover": False,
             "fadeIn": fade[0], "fadeOut": fade[1], "rotate": rotate}
        self.overlays.append(o)
        return o

    def text(self, text, start, until, preset="minimal", y=0.6, x=0.5, size=None, anim="fade", style=None):
        st = dict(TEXT_PRESETS[preset], maxWidth=0.86, lineHeight=1.2, **(style or {}))
        if size:
            st["size"] = size
        t = {"id": uid(), "start": snap(start), "dur": round(until - start, 3), "text": text, "style": st, "preset": preset,
             "x": x, "y": y, "anim": anim, "animOut": "none", "opacity": 1}
        self.texts.append(t)
        return t

    def music(self, path, at=0.0, start=0.0, dur=None, volume=1.0, fade_out=0.3):
        """A song on its own audio track: it enters at timeline `at`, taken from `start` seconds into the file."""
        mid = self._media(path)
        dur = dur if dur is not None else self.t - at
        a = {"id": uid(), "mid": mid, "start": snap(at), "in": round(start, 3), "out": round(start + dur, 3), "speed": 1,
             "volume": volume, "mute": False, "fadeIn": 0, "fadeOut": fade_out, "duck": False}
        self.audio.append(a)
        return a

    def save(self, pid=None, audio=None):
        tracks = [{"id": "main", "kind": "main", "clips": self.clips, "name": "Main"}]
        vlen = lambda c: c["out"] - c["in"]
        tracks += [{"id": uid(), "kind": "video", "clips": r, "name": f"Video {i + 1}"} for i, r in enumerate(Edit._rows(self.overlays, vlen))]
        tracks += [{"id": uid(), "kind": "text", "clips": r, "name": f"Text {i + 1}"} for i, r in enumerate(Edit._rows(self.texts, lambda c: c["dur"]))]
        tracks += [{"id": uid(), "kind": "audio", "clips": r, "name": f"Audio {i + 1}"} for i, r in enumerate(Edit._rows(self.audio, vlen))]
        pid = pid or api(self.api, "/api/projects", {"name": self.name})["id"]
        p = {"version": 2, "id": pid, "name": self.name, "canvas": {"w": self.canvas[0], "h": self.canvas[1], "fps": FPS, "bg": "blur"},
             "media": sorted({c["mid"] for c in self.clips} | set(self.media_ids.values())), "tracks": tracks,
             "captions": {"enabled": False}, "wordEdits": {},
             "audio": dict({"normalize": True, "lufs": -14, "enhance": False, "repair": False, "breaths": False}, **(audio or {})),
             "markers": [], "magnet": True}
        api(self.api, f"/api/projects/{pid}", p)
        return pid, p
