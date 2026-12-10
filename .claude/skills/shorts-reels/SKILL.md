---
name: shorts-reels
description: Build short-form reels in batches, or remake a reel from its URL, as editable Shorts projects: study a reference (download, contact sheet, transcript, sound), then build list reels (one clip with cards that land on the beat) and one-line text reels from the user's own footage and a song, export them into Ready/ with captions per platform. Use when the user asks for "N reels", "remake this reel" with a link, "make reels from my footage", "a list reel", "a text reel", or "what should I post".
---

# Shorts reels: URL or idea -> reels in Ready/

Second step of **Setup -> Build reels -> Schedule -> Out**. Needs the workspace from `shorts-setup`. Every reel is a
Shorts **project** (footage + timed cards/text + a song), so it can be opened in the app and hand-tuned, and it
exports with the same exporter as everything else. Scripts are in `scripts/` (run with `python3`).

**First read** `~/.config/shorts-studio/edit-notes.md`: the user's channel, look and what they never post. Those
are hard rules for every reel. Also never put business numbers (users, revenue) in a reel unless they say so, never
invent personal stories, and never use footage that is not theirs or a clip they chose to borrow.

## A. Remake a reel from a URL
```
python3 scripts/remake.py <reel URL>
```
Downloads it into `References/` (local study only: never repost, never commit it), makes an 8-frame sheet, a
transcript when the Shorts venv is installed, and writes `<id>.remake.md` with the facts and a checklist.
1. **Open the sheet and look.** Hook in the first 2 s, number of shots, who is on screen, text placement, the sound,
   the payoff. OCR and transcripts miss styled text; your eyes are the check.
2. Fill the checklist: format, why it works, hook, shots, sound, **what changes** (their topic, their footage, a true
   detail of theirs; never copy the original text).
3. Sound: if the brief lists a track, `reelkit.fetch_audio("<artist> <track>")` downloads it into `Library/Music`.
4. Write a spec (`references/specs.md`), then build (below).

## B. Build N reels
1. **Plan with them.** Propose N ideas, each = a format they can see working x a true detail of theirs. Formats and
   what makes them work: `references/formats.md`. Mix: some with them in it, some lists, no more than 2-3 plain text cards.
2. **Footage.** Pick calm clips from `Footage/` (look at contact sheets: mouth closed, nothing in hand that breaks their
   rules, text will not cover the face). A different clip per reel. If nothing fits, tell them the exact shot to record.
3. **Facts.** Every number, date and name on a card is checked against a source before it is built. If you are
   unsure, leave it out or say so.
4. **Write one spec per reel**, then build them in one call (one instance, one export each):
```
python3 scripts/build_reel.py spec1.json spec2.json ...        # exports into Ready/<date> <title>/ with post.json
python3 scripts/build_reel.py spec.json --app                   # puts the project in the user's running app instead
```
5. **Look at every result.** The build prints a `.check.jpg` contact sheet next to each mp4: text off the face,
   nothing cut, the payoff visible, cards on the beat (the build prints the beat alignment; above 1.5 is good).
6. Show a table (reel, format, sound, length, caption) and wait for their OK. Posting and scheduling are
   `shorts-schedule`, never part of building.

## How it is built (so you can fix things)
- `reelkit.py`: text, quote, label and card PNGs (canvas-sized, transparent), `music_plan` (beats), `fetch_audio`,
  `check_sheet`. `beats.py`: beat tracking (numpy only); it starts the song on a downbeat at a loud stretch and puts
  hook/cards/end on whole beats. If the alignment is under 1.5 the tempo locked wrong (a 3:2 slip): pass
  `hint=<bpm>` in `music_plan` (half or double the found tempo, or the song's real tempo).
- `shorts-edit/scripts/reellib.py` turns the pieces into a project; `instance.sh`/`export.py` render it on a throwaway
  instance on :7378, so the user's app and projects are never touched.
- One heavy job at a time: the build waits for any running ffmpeg. Do not start two builds in parallel.
