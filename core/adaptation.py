"""Map the dedicated upstream probe's GitHub jobs to read-only desktop status."""
import json
import re
from urllib.request import Request, urlopen

from core import compatibility
from modules.rdp.dpms import build

API = "https://api.github.com/repos/JinhuaXiao02/niriflow/actions"
FLOW = ".github/workflows/adaptation.yml"
JOB = re.compile(r"Niri v([0-9]+\.[0-9]+(?:\.[0-9]+)?) @ ([0-9a-f]{40})")
STEPS = {
    "Verify upstream source": "source",
    "Apply display patch": "display",
    "Apply input patch": "input",
    "Verify locked dependencies": "dependencies",
    "Prepare build container": "environment",
    "Build candidate": "build",
    "Validate candidate": "test",
    "Upload candidate for manual review": "publish",
}


def request(path):
    req = Request(f"{API}/{path}", headers={"User-Agent": "NiriFlow-update"})
    with urlopen(req, timeout=10) as response:
        return json.load(response)


def fetch(commit):
    if not re.fullmatch("[0-9a-f]{40}", commit):
        return {}
    result = request(f"workflows/adaptation.yml/runs?branch=main&head_sha={commit}&per_page=1")
    if not result["workflow_runs"]:
        return {"state": "missing"}
    run = result["workflow_runs"][0]
    if (run["head_sha"] != commit or run["head_branch"] != "main" or run["path"] != FLOW
            or run["event"] not in ("push", "schedule", "workflow_dispatch")
            or type(run["id"]) is not int or run["id"] <= 0):
        return {}
    data = dict(run=run["id"], state="incomplete", date=run["updated_at"])
    running = run["status"] != "completed"
    jobs = request(f'runs/{run["id"]}/attempts/{int(run["run_attempt"])}/jobs')["jobs"]
    for job in jobs:
        match = JOB.fullmatch(job["name"])
        if not match or job["head_sha"] != commit:
            continue
        data.update(version=match[1], revision=match[2][:7])
        steps = {step["name"]: step.get("conclusion") for step in job["steps"]}
        if running:
            return dict(data, state="running")
        if (run["conclusion"] == "success" and job["conclusion"] == "success"
                and all(steps.get(name) == "success" for name in STEPS)):
            return dict(data, state="passed")
        if run["conclusion"] == "failure":
            for name, key in STEPS.items():
                if steps.get(name) == "failure":
                    return dict(data, state="failed", step=key)
        return data
    if running:
        return dict(data, state="running")
    if any(j["name"] == "release" and j["conclusion"] == "failure" for j in jobs):
        return dict(data, state="failed", step="source")
    return data


def status(latest):
    baseline = compatibility.number(build.VERSION)
    report = latest.get("adaptation") or {}
    current = latest.get("niri")
    state = report.get("state", "unavailable")
    version = report.get("version", "")
    if version and current and version != current:
        state = "outdated"
    elif state == "passed":
        if not current or not version:
            state = "unconfirmed"
        elif version == baseline:
            state = "baseline"
        elif tuple(map(int, version.split("."))) > tuple(map(int, baseline.split("."))):
            state = "candidate"
        else:
            state = "outdated"
    return dict(report, state=state, baseline=baseline, upstream=current or "")
