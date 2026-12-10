---
name: shorts-setup
description: Set up a Shorts workspace for making and posting short-form video: the folder layout (Footage, Library, Ready, Scheduled, On trial, Posted, Archive, References), a README that explains it, the config the other skills read (timezone, posting slots, edit notes), and the `shorts-flow` command that keeps folders tidy. Use when the user is starting out, asks to "set up", "organise my videos", "create the folders", "where do things go", or before the first run of shorts-reels or shorts-schedule.
---

# Shorts setup

The first step of the flow **Setup -> Build reels -> Schedule -> Out**. It creates one folder that every other
skill reads and writes, so nothing is ever "somewhere in Downloads".

## 1. Run it
```
python3 <repo>/.claude/skills/shorts-setup/scripts/setup_workspace.py [~/Videos/Shorts] [--timezone Europe/Lisbon]
```
Ask the user where the folder should live (default `~/Videos/Shorts`) and their timezone first (it is the
timezone of their posting slots; it is guessed from the system if they do not say). Safe to run again: it only
creates what is missing and never touches files. It prints a doctor table; install what is missing for the
skills they want (`ffmpeg` and `python3` for everything, `yt-dlp` for remaking from a URL, `aws` for scheduling,
`adb` for pulling footage from an Android phone, `bun` to build the app: `scripts/setup.sh` in the repo does that).

What it creates in the workspace:

| Folder | What goes there |
|---|---|
| `Footage/YYYY-MM/` | raw recordings, never renamed or moved (Shorts projects link to them) |
| `References/` | reels they study or remake, local only |
| `Library/` | `Music`, `SFX`, `Stickers`, `Logos`, `Graphics`, `Images`, `Clips`, `Faces` |
| `Ready/<date> <name>/` | finished, not posted: the video, `post.json` (captions per platform), thumbnail, `drafts/` |
| `Ready/Scheduled/`, `Ready/On trial/` | queued on a platform, not live yet / Instagram Trial Reels not graduated |
| `Posted/YYYY-MM/` + `index.md` | live: date, where, link |
| `Archive/` | `Not posted YYYY-MM/` (kept on purpose), `Throwback` |

Plus `README.md` in the folder (the table above and the commands), `~/.config/shorts-studio/workspace.json`
(root, timezone, posting `slots`), `~/.config/shorts-studio/edit-notes.md` (a template: channel, look, what they
never post, words the transcriber gets wrong), and Shorts' export folder pointed at `Ready/` when none is set.

## 2. Fill in the edit notes with them
Open `edit-notes.md` and ask what goes in it: the channel and audience, brand colours, anything they never
post (every other skill treats these as hard rules), words the transcriber mishears. Keep their words.

## 3. Daily upkeep: `shorts-flow`
```
shorts-flow status                           what is in Ready / Scheduled / On trial; loose files to tidy
shorts-flow tidy                             file loose exports from Shorts into Ready/<date> <name>/
shorts-flow stage "<folder>" scheduled|trial move it once it is queued on a platform
shorts-flow posted "<folder>" --where "Instagram, TikTok" --link URL     it is live
shorts-flow archive "<folder>" --why "..."   never posted, kept on purpose
```
Folders are found by a part of their name. Moving a folder also repoints the Shorts project that exported it.
Posting slots are edited in `workspace.json` (`{"time": "18:00", "kind": "normal"|"trial"}`).

Next: `shorts-reels` to build, `shorts-schedule` to queue.
