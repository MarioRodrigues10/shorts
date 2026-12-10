# Reel specs

Paths are relative to the workspace (`Footage/` for footage, `Library/Music/` for songs, `Library/Logos/` for logos) or absolute.

## list: one continuous clip, a hook, one card per item, an end line, on the beat
```json
{"format": "list", "title": "Tech words and where they came from",
 "footage": {"path": "2026-12/clip.mp4", "start": 8.0},
 "song": "Some Song.mp3",
 "hook": ["tech words", "and where they came from"],
 "items": [{"head": "Bug", "sub": "Grace Hopper, 1947", "logo": "bug.png"},
           {"head": "Cloud", "sub": "named in a 1996 memo"}],
 "end": ["follow for more", "tech facts"],
 "caption": "tech words and where they came from", "tags": "#tech #startup #fyp"}
```
- 3 to 6 items. Each line is at most ~90% of the width: split long text into two rows.
- A card without `logo` gets a coloured letter tile. Real logos make the reel look made, so add them to `Library/Logos`.
- No `song`: fixed 1.9 s per card. With a song: timing comes from `music_plan` (the song enters on a downbeat, cards on beats).
- Hook and end are two short rows each, lower case reads like a person, not a brand.

## text: one line over footage (the meme format)
```json
{"format": "text", "title": "One more prompt",
 "footage": {"path": "2026-12/stare.mp4", "start": 3.0},
 "song": "Meme Sound.mp3", "song_start": null,
 "rows": ["me: one more prompt", "also me: 3 hours later"],
 "duration": 6.5, "y": 0.64, "size": 50,
 "caption": "...", "tags": "..."}
```
- 5 to 7 seconds. The line is on screen from frame 0 and readable in about a second.
- `song_start`: seconds into the song where it enters (find the hook; never guess), `null` = on a downbeat at a loud stretch.

Optional in any spec: `"trial": "manual"|"auto"` (Instagram Trial Reel), `"youtube_title"`.
