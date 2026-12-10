#!/usr/bin/env python3
"""shortsq: a cloud queue for Instagram Reels (normal and Trial) on YOUR AWS account, so posts go out with the laptop off.

S3 holds the video until it is posted, EventBridge Scheduler fires a small Lambda at the time, the Lambda publishes
through the Instagram API. Cost is about $0 a month at this volume. It posts nothing without you running `add`.

  shortsq.py doctor                            checks the AWS CLI, your account, the workspace and the Instagram token
  shortsq.py policy                            prints the IAM policy to attach to the AWS user that runs setup
  shortsq.py setup                             creates the bucket, roles, Lambda, schedule group, weekly token refresh (idempotent)
  shortsq.py push-token                        copies ~/.config/shorts-studio/instagram_token.json into Parameter Store
  shortsq.py add "<folder>" "YYYY-MM-DD HH:MM" [--trial manual|auto] [--dry-run]
                                               queue one reel (workspace timezone); the folder moves to Ready/Scheduled/
  shortsq.py slots [--days 3]                  the free posting slots (workspace.json "slots") for the next days
  shortsq.py plan [--days 3] [--go]            lay the Ready folders onto the free slots (shows the table; --go queues them)
  shortsq.py list                              queued + posted (links) + failed (errors)
  shortsq.py cancel <id>

Config lives in ~/.config/shorts-studio/workspace.json: "timezone", "slots", optional "schedule": {"region", "bucket"}.
YouTube Shorts: upload with publish_at (YouTube schedules it itself). TikTok: schedule in TikTok Studio. See SKILL.md."""
import argparse, datetime as dt, io, json, os, re, subprocess, sys, tempfile, time, zipfile
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
CONF = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "shorts-studio"
IG_MAX = 280 << 20            # the Graph API refuses Reels over ~300 MB
FN, LROLE, SROLE, GROUP, PARAM = "shorts-ig-post", "shorts-ig-post-lambda", "shorts-scheduler-invoke", "shorts-posts", "/shorts/ig_token"


def cfg():
    f = CONF / "workspace.json"
    if not f.exists(): sys.exit(f"No workspace yet ({f}). Run the shorts-setup skill first.")
    w = json.load(open(f)); w["root"] = Path(w["root"]).expanduser(); return w


def sh(*a, ok=False, text=True):
    r = subprocess.run(a, capture_output=True, text=text)
    if r.returncode and not ok: sys.exit(f"{' '.join(a[:4])}: {r.stderr.strip()[:500]}")
    return r


class AWS:
    def __init__(self):
        w = cfg(); s = w.get("schedule", {})
        r = sh("aws", "sts", "get-caller-identity", "--output", "json", ok=True)
        if r.returncode: sys.exit("The AWS CLI is not set up (`aws configure`, or `aws sso login`): " + r.stderr.strip()[:200])
        self.acct = json.loads(r.stdout)["Account"]
        self.region = s.get("region") or sh("aws", "configure", "get", "region", ok=True).stdout.strip() or "us-east-1"
        self.bucket = s.get("bucket") or f"shorts-queue-{self.acct}"
        self.tz = ZoneInfo(w.get("timezone", "UTC")); self.w = w

    def __call__(self, *a, ok=False):
        r = sh("aws", *a, "--region", self.region, "--output", "json", ok=ok)
        return json.loads(r.stdout) if r.stdout.strip() else {}

    def arn(self, kind, name): return f"arn:aws:{kind}:{self.region}:{self.acct}:{name}"


def policy():
    a = AWS()
    pol = {"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Action": ["s3:CreateBucket", "s3:PutBucketPublicAccessBlock", "s3:PutLifecycleConfiguration", "s3:ListBucket", "s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
         "Resource": [f"arn:aws:s3:::{a.bucket}", f"arn:aws:s3:::{a.bucket}/*"]},
        {"Effect": "Allow", "Action": ["lambda:CreateFunction", "lambda:UpdateFunctionCode", "lambda:UpdateFunctionConfiguration", "lambda:GetFunction", "lambda:InvokeFunction"], "Resource": a.arn("lambda", f"function:{FN}")},
        {"Effect": "Allow", "Action": ["iam:CreateRole", "iam:GetRole", "iam:PutRolePolicy", "iam:PassRole"], "Resource": [f"arn:aws:iam::{a.acct}:role/{LROLE}", f"arn:aws:iam::{a.acct}:role/{SROLE}"]},
        {"Effect": "Allow", "Action": ["scheduler:CreateSchedule", "scheduler:UpdateSchedule", "scheduler:DeleteSchedule", "scheduler:GetSchedule", "scheduler:CreateScheduleGroup", "scheduler:GetScheduleGroup"],
         "Resource": [a.arn("scheduler", f"schedule/{GROUP}/*"), a.arn("scheduler", f"schedule-group/{GROUP}")]},
        {"Effect": "Allow", "Action": "scheduler:ListSchedules", "Resource": "*"},
        {"Effect": "Allow", "Action": ["ssm:PutParameter", "ssm:GetParameter"], "Resource": a.arn("ssm", "parameter/shorts/*")},
        {"Effect": "Allow", "Action": ["kms:Encrypt", "kms:Decrypt"], "Resource": "*", "Condition": {"StringEquals": {"kms:ViaService": f"ssm.{a.region}.amazonaws.com"}}}]}
    print(json.dumps(pol, indent=2))


def doctor():
    ok = lambda b, t: print(f"  {'ok     ' if b else 'MISSING'}  {t}")
    w = cfg(); ok(True, f"workspace {w['root']}  timezone {w.get('timezone')}")
    ok(bool(sh("which", "aws", ok=True).stdout.strip()), "aws CLI")
    r = sh("aws", "sts", "get-caller-identity", "--output", "json", ok=True); ok(r.returncode == 0, "AWS credentials")
    if r.returncode == 0:
        a = AWS(); print(f"          account {a.acct}, region {a.region}, bucket {a.bucket}")
        ok(sh("aws", "lambda", "get-function", "--function-name", FN, "--region", a.region, ok=True).returncode == 0, f"Lambda {FN} (run `setup` if missing)")
    ok((CONF / "instagram_token.json").exists(), "Instagram token file (see SKILL.md, then `push-token`)")


def setup():
    a = AWS(); trust = lambda svc: json.dumps({"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Principal": {"Service": svc}, "Action": "sts:AssumeRole"}]})
    if sh("aws", "s3api", "head-bucket", "--bucket", a.bucket, ok=True).returncode:
        cb = ["aws", "s3api", "create-bucket", "--bucket", a.bucket, "--region", a.region]
        if a.region != "us-east-1": cb += ["--create-bucket-configuration", f"LocationConstraint={a.region}"]
        sh(*cb)
    sh("aws", "s3api", "put-public-access-block", "--bucket", a.bucket, "--public-access-block-configuration", "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true")
    sh("aws", "s3api", "put-bucket-lifecycle-configuration", "--bucket", a.bucket, "--lifecycle-configuration",
       json.dumps({"Rules": [{"ID": "expire-queue", "Status": "Enabled", "Filter": {"Prefix": "queue/"}, "Expiration": {"Days": 30}}]}))
    if not a("iam", "get-role", "--role-name", LROLE, ok=True):
        a("iam", "create-role", "--role-name", LROLE, "--assume-role-policy-document", trust("lambda.amazonaws.com"))
    a("iam", "put-role-policy", "--role-name", LROLE, "--policy-name", "shorts-ig-post", "--policy-document", json.dumps({"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"], "Resource": [f"arn:aws:s3:::{a.bucket}/queue/*", f"arn:aws:s3:::{a.bucket}/results/*"]},
        {"Effect": "Allow", "Action": ["ssm:GetParameter", "ssm:PutParameter"], "Resource": a.arn("ssm", "parameter/shorts/*")},
        {"Effect": "Allow", "Action": ["kms:Decrypt", "kms:Encrypt"], "Resource": "*", "Condition": {"StringEquals": {"kms:ViaService": f"ssm.{a.region}.amazonaws.com"}}},
        {"Effect": "Allow", "Action": ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"], "Resource": "*"}]}))
    if not a("iam", "get-role", "--role-name", SROLE, ok=True):
        a("iam", "create-role", "--role-name", SROLE, "--assume-role-policy-document", trust("scheduler.amazonaws.com"))
    a("iam", "put-role-policy", "--role-name", SROLE, "--policy-name", "invoke", "--policy-document", json.dumps({"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Action": "lambda:InvokeFunction", "Resource": a.arn("lambda", f"function:{FN}")}]}))
    z = io.BytesIO(); zf = zipfile.ZipFile(z, "w"); zf.write(HERE / "lambda_ig.py", "lambda_ig.py"); zf.close()
    zp = Path(tempfile.mkdtemp()) / "lambda.zip"; zp.write_bytes(z.getvalue())
    env = f"Variables={{BUCKET={a.bucket},TOKEN_PARAM={PARAM}}}"
    if a("lambda", "get-function", "--function-name", FN, ok=True):
        a("lambda", "update-function-code", "--function-name", FN, "--zip-file", f"fileb://{zp}")
    else:
        for _ in range(10):                                    # a new role takes a few seconds to be usable
            r = sh("aws", "lambda", "create-function", "--region", a.region, "--function-name", FN, "--runtime", "python3.12", "--handler", "lambda_ig.handler",
                   "--role", f"arn:aws:iam::{a.acct}:role/{LROLE}", "--timeout", "900", "--memory-size", "256", "--zip-file", f"fileb://{zp}", "--environment", env, ok=True)
            if not r.returncode: break
            time.sleep(8)
        else: sys.exit(r.stderr)
    a("scheduler", "create-schedule-group", "--name", GROUP, ok=True)
    tgt = json.dumps({"Arn": a.arn("lambda", f"function:{FN}"), "RoleArn": f"arn:aws:iam::{a.acct}:role/{SROLE}", "Input": json.dumps({"action": "refresh"})})
    if not a("scheduler", "get-schedule", "--name", "shorts-ig-token-refresh", "--group-name", GROUP, ok=True):
        a("scheduler", "create-schedule", "--name", "shorts-ig-token-refresh", "--group-name", GROUP, "--schedule-expression", "rate(7 days)", "--flexible-time-window", '{"Mode":"OFF"}', "--target", tgt)
    print(f"ok: bucket {a.bucket}, roles, Lambda {FN} and the weekly token refresh are in place in {a.region}")


def push_token():
    a = AWS(); f = CONF / "instagram_token.json"
    if not f.exists(): sys.exit(f"Save your Instagram long-lived token as {f}: {{\"access_token\": \"...\"}} (SKILL.md, 'Instagram token').")
    a("ssm", "put-parameter", "--name", PARAM, "--type", "SecureString", "--overwrite", "--value", json.load(open(f))["access_token"])
    print(f"ok: token stored in Parameter Store {PARAM} (SecureString)")


def ig_sized(video):
    """Shorts exports run at a high bitrate; Instagram re-encodes anyway, so over the API limit send an x264 copy at ~12 Mbps."""
    if video.stat().st_size <= IG_MAX: return video
    out = Path(tempfile.mkdtemp(prefix="shorts-ig-")) / (video.stem + " IG.mp4")
    print(f"  {video.stat().st_size >> 20} MB is over the Instagram API limit, making a smaller copy...")
    sh("nice", "ffmpeg", "-v", "error", "-y", "-i", str(video), "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-maxrate", "14M", "-bufsize", "28M", "-pix_fmt", "yuv420p",
       "-profile:v", "high", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(out)); return out


def find(folder, root):
    d = Path(folder).expanduser()
    if d.is_dir(): return d
    hits = [p for p in (root / "Ready").iterdir() if p.is_dir() and p.name not in ("Scheduled", "On trial") and folder.lower() in p.name.lower()]
    if len(hits) != 1: sys.exit(f"no single Ready folder matches {folder!r}: {[h.name for h in hits]}")
    return hits[0]


def stage(d, kind, note, root):
    dest = root / "Ready" / ("On trial" if kind == "trial" else "Scheduled") / d.name
    if d != dest and d.parent != dest.parent:
        dest.parent.mkdir(parents=True, exist_ok=True); d.rename(dest)
    with open(dest / "status.md", "a") as f: f.write(f"- {time.strftime('%Y-%m-%d %H:%M')} {note}\n")
    return dest


def add(folder, when, trial=None, dry=False):
    a = AWS(); root = a.w["root"]; d = find(folder, root)
    spec = json.load(open(d / "post.json")); ig = spec["instagram"]
    local = dt.datetime.strptime(when, "%Y-%m-%d %H:%M").replace(tzinfo=a.tz)
    if local < dt.datetime.now(a.tz) + dt.timedelta(minutes=5): sys.exit("that time is in the past (or under 5 minutes away)")
    pid = re.sub(r"[^a-z0-9]+", "-", f"{local:%m%d-%H%M}-{d.name[11:]}".lower()).strip("-")[:60]
    trial = trial if trial is not None else ig.get("trial")
    print(f"{'DRY RUN: ' if dry else ''}{when} {a.w.get('timezone')}  {'TRIAL ' + trial if trial else 'normal'}  {d.name}\n  caption: {ig.get('caption', '')}")
    if dry: return
    video = ig_sized(d / spec["file"]); key = f"queue/{pid}/video.mp4"
    sh("aws", "s3", "cp", str(video), f"s3://{a.bucket}/{key}", "--region", a.region, "--only-show-errors")
    ev = {"action": "post", "id": pid, "key": key, "caption": ig.get("caption", ""), "trial": trial, "share_to_feed": ig.get("share_to_feed", True), "title": d.name[11:]}
    tgt = json.dumps({"Arn": a.arn("lambda", f"function:{FN}"), "RoleArn": f"arn:aws:iam::{a.acct}:role/{SROLE}", "Input": json.dumps(ev),
                      "RetryPolicy": {"MaximumRetryAttempts": 2, "MaximumEventAgeInSeconds": 3600}})
    a("scheduler", "create-schedule", "--name", pid, "--group-name", GROUP, "--schedule-expression", f"at({local:%Y-%m-%dT%H:%M:%S})", "--schedule-expression-timezone", a.w.get("timezone", "UTC"),
      "--flexible-time-window", '{"Mode":"OFF"}', "--action-after-completion", "DELETE", "--target", tgt)
    dest = stage(d, "trial" if trial else "scheduled", f"queued on AWS for {when}, Instagram{' trial' if trial else ''} (id {pid})", root)
    print(f"queued {pid}; folder now {dest.relative_to(root)}")


def queued(a):
    out = []
    for s in a("scheduler", "list-schedules", "--group-name", GROUP, ok=True).get("Schedules", []):
        if s["Name"] == "shorts-ig-token-refresh": continue
        g = a("scheduler", "get-schedule", "--name", s["Name"], "--group-name", GROUP); ev = json.loads(g["Target"]["Input"])
        out.append((g["ScheduleExpression"][3:-1].replace("T", " ")[:16], ev.get("trial"), ev.get("title"), s["Name"]))
    return sorted(out)


def lst():
    a = AWS()
    for t, tr, title, pid in queued(a): print(f"QUEUED  {t} {a.w.get('timezone')}  {'trial' if tr else 'normal'}  {title}  [{pid}]")
    r = sh("aws", "s3", "ls", f"s3://{a.bucket}/results/", "--region", a.region, ok=True).stdout.split()
    for k in [x for x in r if x.endswith(".json")]:
        j = json.loads(sh("aws", "s3", "cp", f"s3://{a.bucket}/results/{k}", "-", "--region", a.region).stdout)
        print(f"{'POSTED' if j.get('ok') else 'FAILED'}  {j['at']}  {j.get('title')}  {j.get('link') or j.get('error')}")


def free_slots(a, days):
    taken = {t for t, *_ in queued(a)}; now = dt.datetime.now(a.tz); out = []
    for i in range(days + 1):
        day = (now + dt.timedelta(days=i)).date()
        for s in a.w.get("slots", []):
            h, m = map(int, s["time"].split(":")); t = dt.datetime(day.year, day.month, day.day, h, m, tzinfo=a.tz)
            if t > now + dt.timedelta(minutes=10) and f"{t:%Y-%m-%d %H:%M}" not in taken: out.append((f"{t:%Y-%m-%d %H:%M}", s["kind"]))
    return out


def plan(days, go):
    a = AWS(); root = a.w["root"]; slots = free_slots(a, days)
    ready = [p for p in sorted((root / "Ready").iterdir()) if p.is_dir() and p.name not in ("Scheduled", "On trial") and (p / "post.json").exists()]
    print(f"{len(ready)} reel(s) ready, {len(slots)} free slot(s) in the next {days} day(s)\n")
    pairs = list(zip(ready, slots))
    for d, (t, kind) in pairs: print(f"  {t}  {kind:<6}  {d.name}")
    for d in ready[len(slots):]: print(f"  (no slot)            {d.name}")
    if go:
        for d, (t, kind) in pairs: add(str(d), t, "auto" if kind == "trial" else None)
    elif pairs: print("\nLooks right? Re-run with --go to queue them.")


def cancel(pid):
    a = AWS(); a("scheduler", "delete-schedule", "--name", pid, "--group-name", GROUP)
    sh("aws", "s3", "rm", f"s3://{a.bucket}/queue/{pid}/", "--recursive", "--region", a.region, ok=True); print("cancelled", pid)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    for n in ("doctor", "policy", "setup", "push-token", "list"): sp.add_parser(n)
    x = sp.add_parser("add"); x.add_argument("folder"); x.add_argument("when"); x.add_argument("--trial", choices=["manual", "auto"]); x.add_argument("--dry-run", action="store_true")
    x = sp.add_parser("slots"); x.add_argument("--days", type=int, default=3)
    x = sp.add_parser("plan"); x.add_argument("--days", type=int, default=3); x.add_argument("--go", action="store_true")
    x = sp.add_parser("cancel"); x.add_argument("id"); r = ap.parse_args()
    if r.cmd == "add": add(r.folder, r.when, r.trial, r.dry_run)
    elif r.cmd == "slots":
        for t, k in free_slots(AWS(), r.days): print(t, k)
    elif r.cmd == "plan": plan(r.days, r.go)
    elif r.cmd == "cancel": cancel(r.id)
    else: {"doctor": doctor, "policy": policy, "setup": setup, "push-token": push_token, "list": lst}[r.cmd]()
