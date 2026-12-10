"""reelkit: the small library the shorts-reels skill builds reels with (1080x1920, 30 fps).

  ws()                              -> the workspace config (root, timezone, slots) written by shorts-setup
  text_png(name, rows, yc, size)    -> white text, thin stroke, soft shadow (TikTok Sans), a transparent full-frame PNG
  label_png(name, text, yc)         -> black box label (series titles)
  quote_png(name, rows, author)     -> yellow italic serif quote card
  card_png(name, head, sub, logo)   -> the list-reel card: white rounded card, logo tile (or a letter tile), head + sub
  music_plan(song, n_items, ...)    -> beat-aligned timing (beats.py): where the song enters, card boundaries on beats
  fetch_audio(query)                -> download a popular song / meme sound into Library/Music (yt-dlp)
  check_sheet(mp4)                  -> a jpg of 7 frames of the result: LOOK at it before showing anyone
Overlays are canvas-sized transparent PNGs, so shorts-edit's reellib puts them on the timeline unchanged."""
import hashlib, json, os, subprocess, sys, datetime as dt
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
W, H, FPS = 1080, 1920, 30
FONTS = REPO / "static/fonts"
YELLOW = (255, 214, 64)
CONF = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "shorts-studio"


def ws():
    f = CONF / "workspace.json"
    if not f.exists():
        sys.exit(f"No workspace yet ({f}). Run the shorts-setup skill first.")
    w = json.load(open(f)); w["root"] = Path(w["root"]).expanduser(); return w


def work_dir(slug):
    d = Path.home() / ".cache/shorts-reels" / dt.date.today().isoformat() / slug; d.mkdir(parents=True, exist_ok=True); return d


def run(cmd, **k):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **k)
    if r.returncode: sys.exit(r.stderr[-2000:])
    return r.stdout


def tt(size, weight=600):
    p = FONTS / "TikTokSans.ttf"
    fo = ImageFont.truetype(str(p), size)
    try: fo.set_variation_by_axes([min(36, max(12, size)), 100, weight, 0])
    except Exception: pass
    return fo


def inter(size, name="SemiBold"):
    fo = ImageFont.truetype(str(FONTS / "Inter.ttf"), size)
    try: fo.set_variation_by_name(name)
    except Exception: pass
    return fo


def _lines(path, lines, yc, col, stroke=2, shadow=220, blur=3, lh=1.18):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0)); sd = ImageDraw.Draw(sh)
    hs = [int(fo.size * lh) for _, fo in lines]; y = H * yc - sum(hs) / 2
    for (t, fo), h in zip(lines, hs):
        if t:
            tw = d.textlength(t, font=fo); assert tw <= W * 0.9, f"line too wide: {t!r} (split it or use fewer words)"
            x = W / 2 - tw / 2
            sd.text((x, y + 3), t, font=fo, fill=(0, 0, 0, shadow), stroke_width=stroke + 2, stroke_fill=(0, 0, 0, shadow))
            d.text((x, y), t, font=fo, fill=col, stroke_width=stroke, stroke_fill=(20, 20, 20))
        y += h
    Image.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)), img).save(path); return str(path)


def text_png(path, rows, yc, size=52, col="white", stroke=2):
    fo = tt(size); return _lines(path, [(r, fo) for r in rows], yc, col, stroke=stroke)


def quote_png(path, rows, author, yc=0.77, size=66):
    fi = ImageFont.truetype(str(FONTS / "InstrumentSerif-Italic.ttf"), size); f2 = ImageFont.truetype(str(FONTS / "InstrumentSerif-Italic.ttf"), int(size * 0.76))
    return _lines(path, [(r, fi) for r in rows] + [("", f2), (f"- {author}", f2)], yc, YELLOW, shadow=230, blur=4, stroke=1)


def label_png(path, text, yc=0.1, size=44):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img); fo = tt(size, 700)
    tw = d.textlength(text, font=fo); x0 = W / 2 - tw / 2; y0 = H * yc - size * 0.7
    d.rectangle((x0 - 24, y0 - 14, x0 + tw + 24, y0 + size * 1.25 + 14), fill=(0, 0, 0, 235)); d.text((x0, y0), text, font=fo, fill="white")
    img.save(path); return str(path)


def card_png(path, head, sub="", logo=None, yc=0.66):
    """940x250 white card at yc of the height, logo tile on the left (a coloured letter tile when there is no logo)."""
    S = 2; Wc, Hc = 940 * S, 250 * S
    c = Image.new("RGBA", (Wc, Hc), (0, 0, 0, 0)); d = ImageDraw.Draw(c)
    d.rounded_rectangle((0, 0, Wc - 1, Hc - 1), 44 * S, fill=(255, 255, 255, 250))
    t = 150 * S; tile = Image.new("RGB", (t, t), (255, 255, 255))
    if logo and Path(logo).expanduser().exists():
        im = Image.open(Path(logo).expanduser()).convert("RGBA"); bg = Image.new("RGBA", im.size, (255, 255, 255, 255)); bg.alpha_composite(im)
        im = bg.convert("RGB"); r = min(t * 0.8 / im.width, t * 0.8 / im.height)
        im = im.resize((int(im.width * r), int(im.height * r)), Image.LANCZOS); tile.paste(im, ((t - im.width) // 2, (t - im.height) // 2))
    else:
        hue = int(hashlib.md5(head.encode()).hexdigest()[:2], 16) / 255
        import colorsys; col = tuple(int(255 * v) for v in colorsys.hsv_to_rgb(hue, 0.55, 0.62))
        tile = Image.new("RGB", (t, t), col); td = ImageDraw.Draw(tile); lf = inter(int(t * 0.5), "Bold"); ch = head.strip()[:1].upper()
        td.text(((t - td.textlength(ch, font=lf)) / 2, t * 0.2), ch, font=lf, fill="white")
    m = Image.new("L", (t, t), 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, t - 1, t - 1), 34 * S, fill=255)
    c.paste(tile, (50 * S, 50 * S), m)
    fx = 235 * S; maxw = Wc - fx - 40 * S
    sz = 52; cf = inter(sz * S, "Bold")
    while d.textlength(head, font=cf) > maxw and sz > 36: sz -= 2; cf = inter(sz * S, "Bold")
    d.text((fx, 58 * S), head, font=cf, fill=(20, 20, 20))
    sz2 = 32; sf = inter(sz2 * S, "Medium")
    while d.textlength(sub, font=sf) > maxw and sz2 > 24: sz2 -= 2; sf = inter(sz2 * S, "Medium")
    d.text((fx, 134 * S), sub, font=sf, fill=(60, 60, 60))
    c = c.resize((Wc // S, Hc // S), Image.LANCZOS)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); sh = Image.new("RGBA", (W, H), (0, 0, 0, 0)); x0, y0 = (W - c.width) // 2, int(H * yc)
    ImageDraw.Draw(sh).rounded_rectangle((x0, y0 + 14, x0 + c.width, y0 + c.height + 14), 44, fill=(0, 0, 0, 120))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(18))); im.alpha_composite(c, (x0, y0)); im.save(path); return str(path)


def music_plan(song, n_items, **kw):
    sys.path.insert(0, str(HERE)); import beats; return beats.best_plan(str(Path(song).expanduser()), n_items, **kw)


def fetch_audio(query):
    music = ws()["root"] / "Library/Music"; before = set(music.glob("*.mp3"))
    run(["yt-dlp", "-q", "--no-warnings", "--no-playlist", "-x", "--audio-format", "mp3", "-o", str(music / "%(title)s.%(ext)s"), f"ytsearch1:{query}"], timeout=600)
    new = sorted(set(music.glob("*.mp3")) - before, key=lambda p: p.stat().st_mtime); return str(new[-1]) if new else None


def check_sheet(mp4):
    dur = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", mp4]))
    times = [0.1] + [round(dur * i / 6, 2) for i in range(1, 6)] + [max(0.1, dur - 0.15)]
    sheet = Image.new("RGB", (len(times) * 216, 384)); tmp = Path(mp4).with_suffix(".chk.png")
    for j, t in enumerate(times):
        run(["ffmpeg", "-v", "error", "-y", "-ss", t, "-i", mp4, "-frames:v", "1", "-vf", "scale=216:384", tmp]); sheet.paste(Image.open(tmp), (j * 216, 0))
    tmp.unlink(missing_ok=True); out = Path(mp4).with_suffix(".check.jpg"); sheet.save(out, quality=88); return str(out)
