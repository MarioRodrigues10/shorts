---
name: shorts-schedule
description: Schedule finished reels so they post with the laptop off: a small queue on the user's own AWS account (S3 + EventBridge Scheduler + Lambda) that publishes Instagram Reels and Trial Reels at the chosen time, plus how to schedule YouTube Shorts (publish_at) and TikTok. Use when the user asks to schedule, queue, "post these", fill the posting slots, check what is queued or posted, or set up the AWS side.
---

# Shorts schedule: Ready/ -> posted

Third step of **Setup -> Build reels -> Schedule -> Out**. Needs the workspace from `shorts-setup`. `scripts/shortsq.py`
queues Instagram Reels (normal and Trial) on **the user's own AWS account**: the video sits in a private S3 bucket,
EventBridge Scheduler fires the `shorts-ig-post` Lambda at the time, the Lambda publishes through the Instagram API.
About $0 a month at this volume. Nothing is posted until `add` runs, and **never run `add`, `plan --go` or `setup` without the user's OK**:
posting is public, and `setup` creates things in their AWS account.

## One-time setup (walk them through it)
1. **AWS CLI** configured for an IAM user (`aws configure`, or SSO). `shortsq.py doctor` checks everything below.
2. `shortsq.py policy` prints the minimal IAM policy for that user (their account id filled in); attach it, then
   `shortsq.py setup` creates the bucket, the two roles, the Lambda, the schedule group and a weekly token refresh.
   Region and bucket default to the CLI region and `shorts-queue-<account id>`; override in `workspace.json`
   (`"schedule": {"region": "...", "bucket": "..."}`).
3. **Instagram token.** The Lambda needs an Instagram professional account (Business or Creator) and a long-lived token:
   create a Meta developer app, add the Instagram API product with the `instagram_business_basic` and
   `instagram_business_content_publish` permissions, add the account as a tester, generate a token and exchange it for
   a long-lived one (60 days). Save it as `~/.config/shorts-studio/instagram_token.json` (`{"access_token": "..."}`), then
   `shortsq.py push-token` stores it encrypted in Parameter Store. The weekly refresh keeps it alive.
   Never paste the token into the chat or a repo.
4. Slots and timezone: `workspace.json` -> `"timezone"` and `"slots"` (`{"time": "18:00", "kind": "normal"|"trial"}`).

## Every time
```
shortsq.py plan --days 3          # lays the Ready folders onto the free slots and shows the table (queues nothing)
shortsq.py plan --days 3 --go     # after the user's OK: queues them all
shortsq.py add "<folder>" "2026-12-12 18:00" [--trial auto|manual] [--dry-run]
shortsq.py list                   # queued, POSTED (with links), FAILED (with the error)
shortsq.py cancel <id>
```
- Always show the exact caption and time (`add --dry-run` prints them) and wait for their OK.
- `add` converts a huge export to a smaller copy if it is over Instagram's limit, uploads it, creates the schedule, and moves
  the folder to `Ready/Scheduled/` (or `Ready/On trial/` for a trial) with a `status.md` line.
- Trial Reels show to non-followers first. `--trial auto` lets Instagram graduate a winner by itself; `manual` leaves it to them.
- After a reel is live: `shorts-flow posted "<folder>" --where "Instagram" --link <permalink from list>`. Move it to Posted
  when it is on the platforms they care about, and check `list` for FAILED ones (a failed post is retried twice, then reported).
- A time in the past, or under 5 minutes away, is refused.

## Other platforms
- **YouTube Shorts:** upload with `publish_at` (YouTube publishes it, the laptop can be off). Use the YouTube Data API
  or YouTube Studio's schedule. Titles under 70 characters.
- **TikTok:** the API cannot post publicly for a personal app. Schedule in TikTok Studio (web) or the app.
- Keep `post.json` captions per platform; `shorts-reels` writes them next to the video.

## What can go wrong
- Instagram "processing failed": the video was too big or in a format it dislikes; `add` re-encodes big ones, re-export otherwise.
- Token expired (60 days without a refresh): create a new long-lived token and `push-token`.
