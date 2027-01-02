"""Build a private Niri from pinned upstream sources and the two reviewed patches."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile

from core import resources

HERE = Path(__file__).resolve().parent
PATCHES = ("niri-26.12-dpms.patch", "local-control.patch")
VERSION = "niri 26.12 (nf-control-916ab0a)"


def inputs():
    return {p: resources.digest(HERE / p) for p in PATCHES} | {
        k: resources.catalog()[k].sha256 for k in ("niri-source", "smithay-source")
    }


def extract(key, path):
    with tarfile.open(resources.fetch(key)) as tar:
        tar.extractall(path, filter="data")
    root, = path.iterdir()
    return root


def compile_binary(stage, lib):
    # Keep the upstream lockfile. Replace only its git dependency with a
    # verified source directory to avoid an unbounded git clone.
    tree = extract("niri-source", stage / "upstream")
    smithay = extract("smithay-source", stage / "smithay")
    vendor = stage / "vendor"
    vendor.mkdir()
    for name, source in (("smithay", smithay), ("smithay-drm-extras", smithay / "smithay-drm-extras")):
        shutil.copytree(source, vendor / name)
        (vendor / name / ".cargo-checksum.json").write_text('{"files":{},"package":null}')
    rev = smithay.name.removeprefix("smithay-")
    if rev not in (tree / "Cargo.lock").read_text():
        raise ValueError("Smithay revision differs from Cargo.lock")
    conf = tree / ".cargo"
    conf.mkdir(exist_ok=True)
    (conf / "config.toml").write_text(
        '[source.smithay]\ngit = "https://github.com/Smithay/smithay.git"\n'
        f'rev = "{rev}"\nreplace-with = "smithay-vendor"\n'
        '[source.smithay-vendor]\ndirectory = "../../vendor"\n'
    )
    for patch in PATCHES:
        subprocess.run(["git", "apply", "--whitespace=error", HERE / patch], cwd=tree, check=True)
    env = dict(os.environ, NIRI_BUILD_COMMIT="nf-control-916ab0a",
               CARGO_TARGET_DIR=str(stage / "target"), CARGO_PROFILE_RELEASE_LTO="false",
               CARGO_PROFILE_RELEASE_DEBUG="0", CARGO_PROFILE_RELEASE_OPT_LEVEL="2",
               CARGO_PROFILE_RELEASE_CODEGEN_UNITS="16")
    env.setdefault("CARGO_BUILD_JOBS", "4")
    if env.get("NIRIFLOW_DOWNLOADS_OFFLINE") == "1":
        env["CARGO_NET_OFFLINE"] = "true"
    subprocess.run(["cargo", "build", "--locked", "--release", "--bin", "niri"],
                   cwd=tree, env=env, check=True)
    binary = lib / "niri-dpms"
    shutil.copyfile(stage / "target/release/niri", binary)
    binary.chmod(0o700)
    shutil.copyfile(tree / "LICENSE", lib / "LICENSE.niri")
    (lib / "dpms.json").write_text(json.dumps(
        dict(inputs=inputs(), sha256=resources.digest(binary)), sort_keys=True))


def current(folder):
    try:
        data = json.loads((folder / "dpms.json").read_text())
        return (data["inputs"] == inputs() and (folder / "LICENSE.niri").is_file()
                and resources.valid(folder / "niri-dpms", data["sha256"]))
    except (OSError, ValueError, KeyError, TypeError):
        return False
