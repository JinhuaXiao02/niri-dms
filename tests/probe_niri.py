"""CI-only compatibility probe. Never install a candidate or edit the pinned inputs."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from modules.rdp.dpms import build

TAG = re.compile(r"v[0-9]+\.[0-9]+(?:\.[0-9]+)?")
SHA = re.compile("[a-f0-9]{40}")


def metadata(release, revision):
    tag = release["tag_name"]
    if not TAG.fullmatch(tag) or release["draft"] or release["prerelease"] or not SHA.fullmatch(revision):
        raise ValueError("Expected a stable Niri release and an exact commit")
    asset = f"niri-{tag[1:]}-vendored-dependencies.tar.xz"
    deps = [a for a in release["assets"] if a["name"] == asset]
    checksum = (deps[0].get("digest") or "") if len(deps) == 1 else ""
    return dict(tag=tag, revision=revision, vendor=asset, digest=checksum,
                release=release["id"], project=os.environ.get("GITHUB_SHA", ""))


def git(tree, *args):
    return subprocess.check_output(["git", "-c", "core.hooksPath=/dev/null", *args],
                                   cwd=tree, text=True, stderr=subprocess.STDOUT)


def prepare(work, info):
    tree = work / "tree"
    with tarfile.open(work / "source.tar.gz") as archive:
        if archive.pax_headers.get("comment") != info["revision"]:
            raise ValueError("Source archive does not match the resolved tag")
        archive.extractall(work / "source", filter="data")
    root, = (work / "source").iterdir()
    root.rename(tree)
    version = tomllib.loads((tree / "Cargo.toml").read_text())["workspace"]["package"]["version"]
    if version not in (info["tag"][1:], info["tag"][1:] + ".0"):
        raise ValueError("Version in Cargo.toml differs from the release")
    git(tree, "init", "--quiet", "--template=")
    git(tree, "add", "-f", "--", "src")
    git(tree, "-c", "user.name=Probe", "-c", "user.email=probe@localhost",
        "commit", "-qm", "Upstream source snapshot")


def apply_patch(work, index):
    tree = work / "tree"
    patch = build.HERE / build.PATCHES[index]
    try:
        git(tree, "apply", "--check", "--index", "--whitespace=error", str(patch))
        git(tree, "apply", "--index", "--whitespace=error", str(patch))
    except subprocess.CalledProcessError as exc:
        report = patch.name + "\n" + exc.output
        (work / "report/conflict.txt").write_text(report)
        print(report, file=sys.stderr)
        raise SystemExit(1) from exc


def dependencies(work, info):
    digest = info["digest"]
    archive = work / "vendor.tar.xz"
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError("Missing official vendor archive or SHA-256 digest")
    with archive.open("rb") as data:
        if hashlib.file_digest(data, "sha256").hexdigest() != digest[7:]:
            raise ValueError("Dependency verification failed")
    with tarfile.open(archive) as tar:
        tar.extractall(work / "deps", filter="data")
    vendor = work / "deps/vendor"
    if not vendor.is_dir():
        raise ValueError("Unexpected vendor layout")
    # Keep the release lockfile and resolve git dependencies from its vendor tree.
    from urllib.parse import parse_qs
    tree = work / "tree"
    packages = tomllib.loads((tree / "Cargo.lock").read_text())["package"]
    lines = ['[source.crates-io]', 'replace-with="vendored"', '[source.vendored]',
             'directory="../deps/vendor"']
    for source in sorted({p.get("source", "").split("#")[0] for p in packages}):
        if source.startswith("git+"):
            url, _, query = source[4:].partition("?")
            lines.extend([f"[source.{json.dumps(source)}]", f"git={json.dumps(url)}",
                          'replace-with="vendored"'])
            for k, v in parse_qs(query).items():
                if k in ("rev", "tag", "branch"):
                    lines.append(f"{k}={json.dumps(v[0])}")
    (tree / ".cargo").mkdir(exist_ok=True)
    (tree / ".cargo/config.toml").write_text("\n".join(lines) + "\n")


def package(work, info):
    # Capture only changes to the source tree, before the compiler runs.
    tree = work / "tree"
    git(tree, "add", "-f", "--", "src")
    diff = git(tree, "diff", "--cached", "--full-index", "--", "src")
    if not diff:
        raise ValueError("No changes to test")
    (work / "report/niriflow.patch").write_text(diff)
    data = dict(info, patches={name: build.resources.digest(build.HERE / name) for name in build.PATCHES},
                source_sha256=build.resources.digest(work / "source.tar.gz"),
                patch_sha256=build.resources.digest(work / "report/niriflow.patch"))
    (work / "report/manifest.json").write_text(json.dumps(data, indent=2) + "\n")


def main(action, work):
    if action == "resolve":
        release = json.loads((work / "release.json").read_text())
        info = metadata(release, (work / "revision").read_text().strip())
        (work / "metadata.json").write_text(json.dumps(info))
        print(info["tag"])
        return
    info = json.loads((work / "metadata.json").read_text())
    if action == "prepare":
        prepare(work, info)
    elif action in ("display", "input"):
        apply_patch(work, int(action == "input"))
    elif action == "dependencies":
        dependencies(work, info)
        package(work, info)
    elif action == "build":
        env = dict(os.environ, NIRI_BUILD_COMMIT="probe-" + info["revision"][:7],
                   CARGO_PROFILE_RELEASE_LTO="false", CARGO_PROFILE_RELEASE_CODEGEN_UNITS="16",
                   CARGO_PROFILE_RELEASE_OPT_LEVEL="2", CARGO_PROFILE_RELEASE_DEBUG="0")
        subprocess.run(["cargo", "build", "--frozen", "--release", "--bin", "niri"],
                       cwd=work / "tree", env=env, check=True)
    elif action == "test":
        exe = work / "tree/target/release/niri"
        version = subprocess.check_output([exe, "--version"], text=True, timeout=10).strip()
        if version != f"niri {info['tag'][1:]} (probe-{info['revision'][:7]})":
            raise ValueError("Unexpected candidate version: " + version)
        subprocess.run([exe, "validate", "-c", ROOT / ".config/niri/config.kdl"],
                       check=True, timeout=30)
        print(version, "configuration check passed")
    else:
        raise ValueError("Unknown probe action")


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]).resolve())
