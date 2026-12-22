"""Read the latest TOWR push checks, with bounded diagnostics for failed jobs."""
import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


REPO = "IPS277L/tow-encounter-balancer"
API = f"https://api.github.com/repos/{REPO}"
WEB = f"https://github.com/{REPO}/actions/runs"
WORKFLOWS = (".github/workflows/quality.yml", ".github/workflows/regression.yml")


class HttpsRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme != "https":
            raise ValueError("Unexpected GitHub redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def read(path, *, log=False):
    request = Request(API + path, headers={"User-Agent": "towr-ci"})
    token = os.environ.get("TOWR_ACTIONS_TOKEN")
    if token and path.startswith("/actions/"):
        # Signed download URLs are redirects to a different host.
        request.add_unredirected_header("Authorization", f"Bearer {token}")
    with build_opener(HttpsRedirect()).open(request, timeout=15) as response:
        if log:
            # Keep only the tail, even for long verbose unittest runs.
            tail = b""
            while chunk := response.read(65536):
                tail = tail[-65536:] + chunk
            return tail.decode("utf-8", errors="replace")
        return json.load(response)


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def failure_excerpt(log):
    lines = [re.sub(r"^\d{4}-\d\d-\d\dT\S+Z\s+", "", line) for line in log.splitlines()]
    failures = [i for i, line in enumerate(lines) if line.startswith(("FAIL: ", "ERROR: "))]
    if not failures:
        return "\n".join(lines[-14:])[-1800:]
    snippets = []
    for index in failures[:3]:
        end = next((i for i in range(index + 1, len(lines))
                    if lines[i].startswith(("======", "Ran "))), len(lines))
        snippets.append(lines[index][:200] + "\n" + "\n".join(lines[max(index + 1, end - 8):end])[-750:])
    return "\n".join(snippets)


def diagnostic(job):
    check = job.get("check_run_url", "").rsplit("/", 1)[-1]
    if check.isdecimal():
        try:
            annotations = read(f"/check-runs/{check}/annotations?per_page=100")
            messages = Counter()
            for row in annotations:
                message = row["message"]
                if row["annotation_level"] != "failure" or message.startswith("Process completed with exit code"):
                    continue
                if (row.get("path") or "").endswith(".py") and row.get("start_line"):
                    message = f"{row['path']}:{row['start_line']}: {message}"
                messages[message] += 1
            if messages:
                for message, count in list(messages.items())[:5]:
                    prefix = f"[{count}x] " if count > 1 else ""
                    print(prefix + message[:1300])
                if len(messages) > 5:
                    print(f"Additional annotations: {len(messages) - 5}")
                return
        except (URLError, OSError, ValueError):
            print("Annotations unavailable.")
    if not os.environ.get("TOWR_ACTIONS_TOKEN"):
        print("No detailed annotation. Job logs require TOWR_ACTIONS_TOKEN (Actions read).")
        return
    try:
        log = read(f"/actions/jobs/{int(job['id'])}/logs", log=True)
        print(failure_excerpt(log) or "Empty job log.")
    except (URLError, OSError, ValueError):
        print("Job log unavailable. Check Actions read permission and log retention.")


def report_run(run, *, summary=False, job_name=None):
    result = run["conclusion"] or run["status"]
    run_id = int(run["id"])
    print(f"{run['path'].split('/')[-1]}: {result}  {WEB}/{run_id}")
    if result == "success":
        return 0
    if result not in ("failure", "timed_out", "in_progress"):
        return 2
    try:
        jobs = read(f"/actions/runs/{run_id}/jobs?filter=latest&per_page=100")["jobs"]
    except (URLError, OSError, ValueError, KeyError):
        print("Job details unavailable.")
        return 2 if result == "in_progress" else 1
    failures = [job for job in jobs if job["conclusion"] in ("failure", "timed_out")]
    for job in failures:
        steps = [step["name"] for step in job.get("steps", []) if step["conclusion"] == "failure"]
        print(f"  {job['name']}  {', '.join(steps)}  {WEB}/{run_id}/job/{int(job['id'])}")
        if not summary and (job_name is None or job["name"] == job_name):
            diagnostic(job)
    if failures or result in ("failure", "timed_out"):
        return 1
    return 2


def report(head, branch, sha, *, summary=False, job_name=None):
    query = {"event": "push", "per_page": 100}
    if branch:
        query["branch"] = branch
    if sha:
        query["head_sha"] = sha
    runs = read("/actions/runs?" + urlencode(query))["workflow_runs"]
    runs = [r for r in runs if r["event"] == "push" and (not branch or r["head_branch"] == branch)
            and (not sha or r["head_sha"] == sha)]
    if not runs:
        print(f"No Actions push runs for {sha or branch}.")
        return 2
    latest = max(runs, key=lambda r: (r["created_at"], r["id"]))
    selected = latest["head_sha"]
    print(f"Push {latest['head_branch']} {selected}")
    if selected != head:
        print(f"Local HEAD differs: {head}")
    codes = []
    for path in WORKFLOWS:
        matching = [r for r in runs if r["head_sha"] == selected and r["path"] == path
                    and r["head_branch"] == latest["head_branch"]]
        if not matching:
            print(f"{path.split('/')[-1]}: no run for this push SHA")
            codes.append(2)
            continue
        newest = max(matching, key=lambda r: (r["created_at"], r["id"]))
        codes.append(report_run(newest, summary=summary, job_name=job_name))
    return 1 if 1 in codes else max(codes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sha", help="Full 40-character commit SHA, default latest recorded push on this branch")
    detail = parser.add_mutually_exclusive_group()
    detail.add_argument("--summary", action="store_true", help="List failures without fetching annotations or logs")
    detail.add_argument("--job", help="Fetch diagnostics only for this exact failed job name")
    args = parser.parse_args()
    if args.sha is not None and not re.fullmatch(r"[a-f0-9]{40}", args.sha):
        parser.error("Expected a complete lowercase commit SHA")
    try:
        head = git("rev-parse", "HEAD")
        branch = git("branch", "--show-current")
        sha = args.sha or (head if not branch else None)
        return report(head, "" if sha else branch, sha, summary=args.summary, job_name=args.job)
    except HTTPError as error:
        print(f"GitHub Actions unavailable (HTTP {error.code}).", file=sys.stderr)
    except (URLError, OSError, ValueError, KeyError, subprocess.CalledProcessError):
        print("Cannot read Git state or GitHub Actions response.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
