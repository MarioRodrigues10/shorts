"""Beat tracking and music timing for reels (numpy + scipy only, CPU, ~2 s per song).

  g = grid(path)                       # tempo, beat times, downbeats, energy per bar (cached)
  plan = music_plan(path, n_items, hook=2.2, per=1.9, end=2.0)
        -> start (a downbeat on an energetic bar, so the music hits at frame 0), hook/per/end snapped to whole
           beats, total D that ends on a beat, fade_out. Cards land ON beats.
"""
import json, subprocess, hashlib
from pathlib import Path
import numpy as np

CACHE = Path.home() / ".cache/shorts-reels/beats"; CACHE.mkdir(parents=True, exist_ok=True)
SR, HOP, NFFT = 22050, 512, 1024

def _decode(path, seconds):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-t", str(seconds), "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
                         capture_output=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768

def _spec(y):
    n = 1 + (len(y) - NFFT) // HOP
    idx = np.arange(NFFT)[None, :] + HOP * np.arange(n)[:, None]
    return np.abs(np.fft.rfft(y[idx] * np.hanning(NFFT), axis=1))

def _onset(S):
    L = np.log1p(100 * S); d = np.maximum(0, np.diff(L, axis=0, prepend=L[:1]))
    env = d.sum(1); env = env - np.convolve(env, np.ones(43) / 43, "same")
    env = np.maximum(env, 0); return env / (env.max() + 1e-9), np.maximum(0, np.diff(np.log1p(100 * S[:, :12]), axis=0, prepend=0)).sum(1)

def _tempo(env, fps, hint=None):
    """Autocorrelation with metrical support (the beat's 2x and 4x lags, its half), so 3:2 artefacts lose."""
    ac = np.correlate(env, env, "full")[len(env) - 1:]; ac = ac / (ac[0] + 1e-9)
    at = lambda l: ac[int(round(l))] if 0 < int(round(l)) < len(ac) else 0.0
    lags = np.arange(int(fps * 60 / 190), int(fps * 60 / 70))
    if hint: lags = np.arange(int(fps * 60 / (hint * 1.1)), int(fps * 60 / (hint * 0.9)) + 1)
    sc = []
    for l in lags:
        bpm = 60 * fps / l; prior = np.exp(-0.5 * (np.log2(bpm / 120) / 0.8) ** 2)
        sc.append((at(l) + 0.6 * at(2 * l) + 0.4 * at(4 * l) + 0.5 * at(l / 2) + 0.3 * at(3 * l / 2)) * prior)
    return float(lags[int(np.argmax(sc))])

def _track(env, P, tight=8.0):
    """Ellis dynamic-programming beat tracker."""
    n = len(env); C = env.copy(); back = np.full(n, -1)
    for t in range(n):
        lo, hi = int(t - 2 * P), int(t - P / 2)
        if hi <= 0: continue
        w = np.arange(max(lo, 0), hi)
        if len(w) == 0: continue
        sc = C[w] - tight * np.log((t - w) / P) ** 2
        k = int(np.argmax(sc)); C[t] = env[t] + sc[k]; back[t] = w[k]
    t = int(np.argmax(C[-int(2 * P):]) + n - int(2 * P)); out = [t]
    while back[t] >= 0: t = back[t]; out.append(t)
    return np.array(out[::-1])

def grid(path, seconds=240, hint=None):
    key = hashlib.md5(f"{path}{Path(path).stat().st_mtime}{hint}".encode()).hexdigest()[:12]; cf = CACHE / f"{key}.json"
    if cf.exists(): return json.loads(cf.read_text())
    y = _decode(path, seconds); S = _spec(y); fps = SR / HOP
    env, low = _onset(S); P = _tempo(env, fps, hint); bt = _track(env, P)
    rms = np.sqrt((S ** 2).mean(1))
    beats = (bt * HOP / SR).tolist(); period = float(np.median(np.diff(beats)))
    # downbeat phase: of the 4 positions in a bar, the one whose beats carry most bass onset
    sc = [low[bt[o::4]].mean() if len(bt[o::4]) else 0 for o in range(4)]; ph = int(np.argmax(sc))
    down = beats[ph::4]
    bar_e = []
    for i, d in enumerate(down):
        a, b = int(d * fps), int((down[i + 1] if i + 1 < len(down) else d + 4 * period) * fps)
        bar_e.append(float(rms[a:b].mean()) if b > a else 0.0)
    g = dict(bpm=round(60 / period, 1), period=period, beats=beats, down=down, bar_energy=bar_e,
             onset_at_beats=float(env[bt].mean()), onset_random=float(env.mean()), duration=len(y) / SR)
    cf.write_text(json.dumps(g)); return g

def music_plan(path, n_items, hook=2.2, per=1.9, end=2.0, max_start=150, hint=None):
    """Start on a downbeat that begins a loud stretch; hook/per/end become whole beats; D ends on a beat."""
    g = grid(path, hint=hint); b = g["period"]; down = np.array(g["down"]); e = np.array(g["bar_energy"])
    def nb(t, floor=0.92, even_tol=0.3):
        """Half-beat count closest to t seconds, never shorter than floor*t (cards must stay readable). Tries the beat
        and the half beat (half-time grids: the real pulse is b/2); an even count wins if it is close."""
        best = None
        for u, m in ((b, 2), (b / 2, 1)):
            n = max(1, int(np.ceil(t * floor / u - 1e-9)))
            while abs((n + 1) * u - t) < abs(n * u - t): n += 1
            if n % 2 and abs((n + 1) * u - t) < abs(n * u - t) + even_tol: n += 1
            err = abs(n * u - t)
            if best is None or err < best[0] - 0.12: best = (err, n * m)
        return best[1]
    hn, pn, en = nb(hook), nb(per, even_tol=0.0), nb(end)
    halves = [hn] + [pn] * n_items + [en]; cum = np.cumsum([0] + halves)
    D = float(cum[-1] * b / 2)
    bars = int(np.ceil(D / (4 * b))) + 1
    best, bs = None, -1
    for i, d in enumerate(down):
        if d > max_start or i + bars >= len(e): continue
        loud = e[i:i + bars].mean(); before = e[max(0, i - 4):i].mean() if i else loud
        score = loud * (1 + 0.5 * max(0, loud / (before + 1e-9) - 1))          # a loud stretch that hits after a quieter one = a drop
        if score > bs: best, bs = float(d), score
    if best is None: best = float(down[0])
    # boundaries on the TRACKED beats (a fixed-tempo grid drifts 150-300 ms off by the end of a reel)
    bt = np.array(g["beats"]); i0 = int(np.argmin(np.abs(bt - best))); best = float(bt[i0])
    th = []
    for i in range(len(bt) - 1): th += [bt[i], (bt[i] + bt[i + 1]) / 2]
    th = np.array(th); times = [round(float(th[2 * i0 + c] - best), 3) for c in cum if 2 * i0 + c < len(th)]
    if len(times) != len(cum): times = [round(float(c * b / 2), 3) for c in cum]
    D = times[-1]
    return dict(start=round(best, 3), times=times, hook=times[1], per=round(times[2] - times[1], 3), end=round(times[-1] - times[-2], 3),
                D=round(D, 3), bpm=g["bpm"], fade_out=round(min(0.6, (times[-1] - times[-2]) * 0.5), 3))


def best_plan(path, n_items, **kw):
    """music_plan with the tempo level checked: tries the found tempo's half, 2/3, 3/2 and double as hints and keeps the plan whose
    card boundaries land on the strongest onsets (vs random times). Fixes the 3:2 and half/double-time lock-ons."""
    fps = SR / HOP; y = _decode(path, 240); env, _ = _onset(_spec(y)); rng = np.random.default_rng(0)
    forced = kw.pop("hint", None)       # an explicit hint pins the tempo; otherwise try the alternatives
    base = grid(path)["bpm"]; cands = [forced] if forced else [None] + [round(base * m) for m in (0.5, 2 / 3, 1.5, 2) if 65 <= base * m <= 190]
    best = None
    for h in cands:
        try: p = music_plan(path, n_items, hint=h, **kw)
        except Exception: continue
        at = lambda x: env[max(0, int(round(x * fps)) - 2):int(round(x * fps)) + 3].max()
        on = np.mean([at(p["start"] + x) for x in p["times"]]); r = np.mean([at(p["start"] + rng.random() * p["D"]) for _ in range(300)])
        score = on / (r + 1e-9); p["hint"] = h; p["align"] = round(float(score), 2)
        if best is None or score > best["align"]: best = p
    return best
