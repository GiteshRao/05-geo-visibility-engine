"""GitHub Actions only. Execute one weekly job, then persist a public checkpoint."""
import base64
import json
import os
import time
from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

SITE = "https://pilgrim-geo-visibility-veq6.onrender.com"
API = "https://api.github.com/repos/GiteshRao/05-geo-visibility-engine"
BRANCH = "codex/weekly-data"


def request(url, token=None, method="GET", data=None, workflow=False):
    headers = {"Accept":"application/json", "User-Agent":"pilgrim-weekly"}
    if workflow:
        issuer = os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"]
        issued = request(issuer + "&audience=" + quote(SITE+"/weekly",safe=""),
                         os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"])
        headers["X-Workflow-Token"] = issued["value"]
    if token:
        headers["Authorization"] = "Bearer " + token
    body = json.dumps(data).encode() if data is not None else None
    if body:
        headers["Content-Type"] = "application/json"
    with urlopen(Request(url, data=body, method=method, headers=headers),timeout=100) as r:
        return json.load(r)


def run():
    # Wait for the first deployment if the workflow and server changed together.
    for _ in range(30):
        try:
            health = request(SITE+"/health")
            if health.get("weekly_revision")==2 and health.get("archive") in ("initial","restored"):
                break
        except OSError:
            pass
        time.sleep(10)
    else:
        raise RuntimeError("Render archive is not ready")
    token = os.environ["GH_TOKEN"]
    contents = API + "/contents/weekly.json"
    try:
        previous = request(contents+"?ref="+BRANCH,token)
    except HTTPError as exc:
        if exc.code != 404:
            raise
        previous = None
    if previous and health["archive"] != "restored" and not health.get("weekly"):
        raise RuntimeError("Existing archive was not restored. Refusing to overwrite history.")
    job = request(SITE+"/weekly",method="POST",workflow=True)
    if "id" in job:
        for _ in range(150):
            time.sleep(8)
            status = request(SITE+"/run/"+job["id"])
            print(status["stage"],flush=True)
            if status["status"] == "failed":
                raise RuntimeError("Pipeline failed")
            if status["status"] == "done":
                break
        else:
            raise RuntimeError("Pipeline timed out")
    payload = request(SITE+"/weekly/archive",workflow=True)
    today = datetime.now(timezone.utc).date().isoformat()
    result = payload["history"][today]["weekly"]
    print("Scheduled result", result)
    if result["status"]=="failed" or not result["fresh"]:
        raise RuntimeError("No new answers. Keeping the last good checkpoint.")
    if previous:
        old = request(API+"/git/blobs/"+previous["sha"],token)
        original = json.loads(base64.b64decode(old["content"]))
        if not original["history"].keys() <= payload["history"].keys():
            raise RuntimeError("Previous measurements missing")
    else:
        try:
            request(API+"/git/ref/heads/"+BRANCH,token)
        except HTTPError as exc:
            if exc.code != 404:
                raise
            request(API+"/git/refs",token,"POST",{"ref":"refs/heads/"+BRANCH,"sha":os.environ["GITHUB_SHA"]})
    encoded = base64.b64encode(json.dumps(payload,ensure_ascii=False).encode()).decode()
    change = dict(branch=BRANCH,message="Weekly public assessment "+today,content=encoded)
    if previous:
        change["sha"] = previous["sha"]
    saved = request(contents,token,"PUT",change)
    print("Archived",saved["commit"]["sha"])
    if result["status"]!="complete":
        raise RuntimeError("Incomplete coverage. Review the archived warnings.")


if __name__ == "__main__":
    run()
