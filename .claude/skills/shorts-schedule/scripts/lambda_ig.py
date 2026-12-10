"""shorts-ig-post: publish one scheduled Instagram Reel (normal or Trial Reel) at the time EventBridge Scheduler fires it.
The laptop and phone can be off. Same API calls as post.py ig_upload(), but the video comes from a presigned S3 link
instead of the ngrok tunnel.

event {"action": "post", "id": "...", "key": "queue/<id>/video.mp4", "caption": "...", "trial": null|"manual"|"auto",
       "share_to_feed": true, "thumb_offset_ms": null}
event {"action": "refresh"}   weekly: refresh the 60-day Instagram token and store it back
Results go to s3://BUCKET/results/<id>.json (shortsq.py list reads them). The video is deleted after a successful post."""
import json, os, time, urllib.parse, urllib.request
import boto3

BUCKET = os.environ["BUCKET"]
PARAM = os.environ.get("TOKEN_PARAM", "/shorts/ig_token")
API = "https://graph.instagram.com/v23.0"
s3, ssm = boto3.client("s3"), boto3.client("ssm")


def req(url, data=None):
    body = urllib.parse.urlencode(data).encode() if data else None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body), timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{e.code} {e.read()[:400]!r}")


def token():
    return ssm.get_parameter(Name=PARAM, WithDecryption=True)["Parameter"]["Value"]


def result(i, **kw):
    kw.update(id=i, at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    s3.put_object(Bucket=BUCKET, Key=f"results/{i}.json", Body=json.dumps(kw).encode(), ContentType="application/json")
    return kw


def post(ev, publish=True):
    t = token()
    uid = req(f"{API}/me?fields=user_id,username&access_token={t}")["user_id"]
    url = s3.generate_presigned_url("get_object", Params={"Bucket": BUCKET, "Key": ev["key"]}, ExpiresIn=3600)
    p = {"media_type": "REELS", "video_url": url, "caption": ev.get("caption", ""), "access_token": t}
    if ev.get("share_to_feed") is not None: p["share_to_feed"] = "true" if ev["share_to_feed"] else "false"
    if ev.get("thumb_offset_ms"): p["thumb_offset"] = str(int(ev["thumb_offset_ms"]))
    if ev.get("trial"): p["trial_params"] = json.dumps({"graduation_strategy": "SS_PERFORMANCE" if ev["trial"] == "auto" else "MANUAL"})
    cid = req(f"{API}/{uid}/media", p)["id"]
    for _ in range(150):                                    # Instagram fetches + processes the video first
        s = req(f"{API}/{cid}?fields=status_code,status&access_token={t}")
        if s.get("status_code") == "FINISHED": break
        if s.get("status_code") in ("ERROR", "EXPIRED"): raise RuntimeError(f"processing failed: {s.get('status')}")
        time.sleep(5)
    else:
        raise RuntimeError("still processing after 12.5 minutes")
    if not publish:                                         # test mode: Instagram fetched + processed it, nothing goes live
        s3.delete_object(Bucket=BUCKET, Key=ev["key"])
        return {"check": "ok", "container": cid, "status": "FINISHED (not published)"}
    m = req(f"{API}/{uid}/media_publish", {"creation_id": cid, "access_token": t})
    link = req(f"{API}/{m['id']}?fields=permalink&access_token={t}").get("permalink")
    s3.delete_object(Bucket=BUCKET, Key=ev["key"])
    return result(ev["id"], ok=True, media=m["id"], link=link, trial=ev.get("trial"), title=ev.get("title"))


def handler(ev, ctx):
    if ev.get("action") == "refresh":
        r = req(f"https://graph.instagram.com/refresh_access_token?grant_type=ig_refresh_token&access_token={token()}")
        ssm.put_parameter(Name=PARAM, Value=r["access_token"], Type="SecureString", Overwrite=True)
        return {"refreshed": True, "expires_in": r.get("expires_in")}
    if ev.get("action") == "check":
        return post(ev, publish=False)
    # a done-marker makes retries safe: never post the same reel twice
    try:
        prev = json.loads(s3.get_object(Bucket=BUCKET, Key=f"results/{ev['id']}.json")["Body"].read())
        if prev.get("ok"): return prev
    except s3.exceptions.NoSuchKey:
        pass
    try:
        return post(ev)
    except Exception as e:
        result(ev["id"], ok=False, error=str(e)[:800], title=ev.get("title"))
        raise
