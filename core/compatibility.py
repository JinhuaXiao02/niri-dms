"""Release policy and read-only queries for the next desktop package versions."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from core.i18n import tr

MATRIX = Path(__file__).resolve().parents[1] / "compatibility/versions.json"
ARCH = ("arch", "cachyos", "endeavouros")
CHANNELS = ("stable", "experimental")


def matrix():
    return json.loads(MATRIX.read_text(encoding="utf-8"))


def number(text):
    # The patch component matters. In particular, reject prereleases of a tested pair.
    text = text.strip()
    match = re.search(r"(?<![\w.])v?(\d+\.\d+(?:\.\d+)?)(?=$|[\s+)-])", text)
    if not match or re.match(r"-(?:rc|alpha|beta|pre|dev)", text[match.end():], re.I):
        raise ValueError(tr("Unrecognized release version: {0}").format(text[:70]))
    return match[1]


def validate_dms(version, policy=None):
    policy = matrix() if policy is None else policy
    dms = number(version)
    if tuple(map(int, dms.split("."))) < tuple(map(int, policy["minimum_dms"].split("."))):
        raise ValueError(tr("DMS must be at least {0}").format(policy['minimum_dms']))
    return dms


def assess(lines, channel, *, enforce=True, policy=None):
    policy = matrix() if policy is None else policy
    niri, dms = number(lines[0]), validate_dms(lines[1], policy)
    tested = [row["environment"] for row in policy["tested"]
              if (niri, dms) == (row["niri"], row["dms"])]
    print(f"NiriFlow {policy['version']} [{channel}]  Niri {niri} + DMS {dms}  " +
          (tr("Verified on ") + ", ".join(tested) if tested else tr("Not yet verified")), flush=True)
    if not tested and channel == "stable" and enforce:
        raise ValueError(tr("Untested version pair on the stable channel. Check the compatibility matrix or test --channel experimental in a VM first."))
    return bool(tested)


def probe_components():
    for cmd, spec in matrix()["components"].items():
        program = shutil.which(cmd)
        if cmd == "starship" and not program:
            local = Path.home() / ".local/lib/niriflow/shell/starship"
            if local.is_file() and os.access(local, os.X_OK):
                program = str(local)
        if not program:
            continue
        try:
            flag = {"ghostty": "+version", "xwayland-satellite": "-version"}.get(cmd, "--version")
            result = subprocess.run([program, flag],
                                    capture_output=True, text=True, timeout=6, check=True)
            first = result.stdout.splitlines()[0]
            if cmd == "vmware-toolbox-cmd":
                first = ".".join(first.split(".")[:3])
            actual = number(first)
        except (ValueError, OSError, IndexError, subprocess.SubprocessError):
            print(tr("Cannot read the version of {0}. Check it manually.").format(cmd))
            continue
        note = tr("Matched") if actual == spec["version"] else (
            tr("Patch may not apply") if spec["policy"] == "exact" else tr("Needs verification"))
        print(tr("{0} {1}  {2}  {3} (baseline {4})").format(cmd, actual, tr(spec['feature']), note, spec['version']))


def query(args, allowed=(0,)):
    result = subprocess.run(args, text=True, stdout=subprocess.PIPE,
                            env={**os.environ, "LC_ALL": "C"}, timeout=120)
    if result.returncode not in allowed:
        raise ValueError(tr("Cannot verify candidate versions. {0} returned {1}").format(args[0], result.returncode))
    return result.stdout


def candidates(distro, current, *, pending=None):
    if distro in ARCH:
        if not shutil.which("checkupdates"):
            raise ValueError(tr("Install pacman-contrib to check repositories with checkupdates in isolation."))
        # checkupdates syncs a separate database. Never run pacman -Sy here.
        output = query(["checkupdates", "--nocolor"], (0, 2))
        if pending is not None:
            pending.extend(sorted(line for line in output.splitlines() if " -> " in line))
        next_versions = dict(zip(("niri", "dux-shell"), map(number, current)))
        for line in output.splitlines():
            fields = line.split()
            if fields and fields[0] in next_versions:
                if len(fields) != 4 or fields[2] != "->":
                    raise ValueError(tr("Cannot parse checkupdates output"))
                next_versions[fields[0]] = number(fields[3].split(":")[-1])
        return list(next_versions.values())
    if distro == "fedora":
        result = query(["dnf", "-q", "--refresh", "repoquery", "--available", "--latest-limit=1",
                        "--arch=" + os.uname().machine + ",noarch", "--queryformat",
                        "%{name} %{version}\\n", "niri", "dms"])
        packages = {"niri": set(), "dms": set()}
        for line in result.splitlines():
            name, _, version = line.partition(" ")
            if name in packages:
                packages[name].add(number(version))
        if any(len(values) != 1 for values in packages.values()):
            raise ValueError(tr("Missing or ambiguous DNF candidates. Check the Niri and DMS repositories."))
        # dnf upgrade doesn't downgrade packages installed from a newer repo.
        return [max((number(old), next(iter(found))), key=lambda v: tuple(map(int, v.split("."))))
                for old, found in zip(current, packages.values())]
    if distro in ("debian", "ubuntu"):
        result = []
        for name in ("niri", "dms"):
            output = query(["apt-cache", "policy", name])
            candidate = re.search(r"(?m)^\s*Candidate:\s*(\S+)", output)
            if not candidate:
                raise ValueError(tr("APT cannot find {0}").format(name))
            result.append(number(candidate[1].split(":")[-1]))
        return result
    raise ValueError(tr("Version preview is unavailable for {0}").format(distro))


def baselines():
    policy = matrix()
    result = {cmd: spec["version"] for cmd, spec in policy["components"].items()}
    result.update(policy["assets"])
    for key in ("niri", "dms"):
        result[key] = max((row[key] for row in policy["tested"]),
                          key=lambda v: tuple(map(int, v.split("."))))
    return result


def release_version(repo):
    """Query release metadata only. It must never select a patch or a binary."""
    from urllib.request import Request, urlopen

    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise ValueError(tr("Invalid upstream repository"))
    project = f"https://github.com/{repo}"
    # Ghostty publishes version tags alongside separate vt-* library tags.
    if repo == "ghostty-org/ghostty":
        refs = subprocess.check_output(
            ["git", "ls-remote", "--tags", "--refs", project + ".git", "v[0-9]*"],
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_ALLOW_PROTOCOL": "https"},
            text=True, stderr=subprocess.DEVNULL, timeout=20)
        versions = re.findall(r"refs/tags/v(\d+\.\d+\.\d+)$", refs, re.M)
        return max(versions, key=lambda v: tuple(map(int, v.split("."))))
    # Follow the public stable release redirect without requiring an API token.
    with urlopen(Request(project + "/releases/latest", method="HEAD"), timeout=12) as response:
        tag = response.geturl()
    prefix = project + "/releases/tag/"
    if not tag.startswith(prefix):
        raise ValueError(tr("No stable release found"))
    return number(tag[len(prefix):].removeprefix("stable-"))


def check_upstream():
    from concurrent.futures import ThreadPoolExecutor

    versions = baselines()

    def check(item):
        name, repo = item
        base = versions[name]
        try:
            latest = release_version(repo)
        except (OSError, ValueError, subprocess.SubprocessError):
            return tr("{0}  baseline {1}  upstream unavailable").format(name, base), True
        changed = tuple(map(int, latest.split("."))) > tuple(map(int, base.split(".")))
        status = tr("New release needs verification") if changed else tr("No newer release found")
        return tr("{0}  baseline {1}  upstream {2}  {3}").format(name, base, latest, status), changed

    with ThreadPoolExecutor(max_workers=4) as pool:
        for message, warn in pool.map(check, matrix()["upstream"].items()):
            print(("::warning::" if warn and os.getenv("GITHUB_ACTIONS") else "") + message)
