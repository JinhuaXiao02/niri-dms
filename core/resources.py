"""Pinned HTTPS inputs shared by installers, isolated builds and prefetch."""
import argparse
from contextlib import contextmanager
from dataclasses import dataclass
import fcntl
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.i18n import tr
from core import compatibility, plugins

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "compatibility/downloads.json"
THEME = "Bibata-Modern-Ice"


@dataclass(frozen=True)
class Asset:
    group: str
    url: str
    sha256: str


def catalog():
    versions = compatibility.baselines()
    groups = json.loads(MANIFEST.read_text())
    files = {}
    for name, group in groups.items():
        version = versions.get(name)
        revision = group.get("revision")
        if name == "plugin-tools":
            revision = plugins.revision(json.loads((ROOT / plugins.LOCK).read_text()))
        if version and not re.fullmatch(r"\d+(?:\.\d+){1,2}", version):
            raise ValueError(tr("Invalid version for {0}").format(name))
        if revision and not re.fullmatch("[a-f0-9]{40}", revision):
            raise ValueError(tr("Invalid commit for {0}").format(name))
        params = {k: v for k, v in (("version", version), ("revision", revision)) if v}
        for key, entry in group["files"].items():
            url = (group["base"] + entry["path"]).format(**params)
            digest = entry["sha256"]
            parts = urlsplit(url)
            if (key in files or parts.scheme != "https" or not parts.hostname or parts.username
                    or not re.fullmatch("[a-f0-9]{64}", digest)):
                raise ValueError(tr("Invalid download entry: {0}").format(key))
            files[key] = Asset(name, url, digest)
    return files


def cache_root():
    base = os.getenv("XDG_CACHE_HOME")
    return (Path(base) if base and Path(base).is_absolute() else Path.home() / ".cache") / "niriflow/downloads"


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def valid(path, expected):
    return not path.is_symlink() and path.is_file() and digest(path) == expected


@contextmanager
def temporary(parent):
    with tempfile.NamedTemporaryFile(dir=parent, prefix=".partial-", delete=False) as stream:
        path = Path(stream.name)
    try:
        yield path
    finally:
        path.unlink(missing_ok=True)


def transfer(url, path):
    subprocess.run(["curl", "-q", "-fsSL", "--retry", "2", "--connect-timeout", "20",
                    "--max-time", "900", "--proto", "=https", "--proto-redir", "=https",
                    "-o", str(path), url], check=True)


def fetch(key, destination=None, local=None):
    """Lock by digest, verify before publication, never expose a mutable cache hardlink."""
    asset = catalog().get(key)
    if not asset:
        raise ValueError(tr("No registered version or architecture for {0}").format(key))
    root = cache_root()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if root.is_symlink() or root.stat().st_uid != os.getuid():
        raise ValueError(tr("Check cache ownership and links: {0}").format(root))
    target = root / asset.sha256
    with target.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not valid(target, asset.sha256):
            with temporary(root) as part:
                if local and valid(local, asset.sha256):
                    shutil.copyfile(local, part)
                elif os.getenv("NIRIFLOW_DOWNLOADS_OFFLINE") == "1":
                    raise ValueError(tr("Missing or invalid cache for {0}. Run ./niriflow deps --fetch {0} online.").format(key))
                else:
                    print(tr("Downloading {0} · {1}").format(key, asset.url), file=sys.stderr, flush=True)
                    transfer(asset.url, part)
                if not valid(part, asset.sha256):
                    raise ValueError(tr("SHA-256 verification failed for {0}. File rejected.").format(key))
                os.replace(part, target)
        if destination is not None:
            with temporary(destination.parent) as part:
                shutil.copyfile(target, part)
                if not valid(part, asset.sha256):
                    raise ValueError(tr("Verification failed after copying {0}").format(key))
                os.replace(part, destination)
    return target


def unpack_cursor(archive, dest):
    """Allow only theme metadata, regular Xcursor files and sibling aliases."""
    cursors = dest / "cursors"
    cursors.mkdir(parents=True)
    total = 0
    aliases = {}
    with tarfile.open(archive, "r:xz") as tar:
        for index, member in enumerate(tar):
            parts = PurePosixPath(member.name).parts
            total += member.size
            if (index >= 1024 or total > 64 << 20 or not parts or parts[0] != THEME
                    or ".." in parts):
                raise ValueError(tr("Invalid cursor archive path or size"))
            if member.isdir() and parts in ((THEME,), (THEME, "cursors")):
                continue
            cursor = len(parts) == 3 and parts[1] == "cursors"
            if not cursor and not (len(parts) == 2 and parts[1] in ("cursor.theme", "index.theme")):
                raise ValueError(tr("Unexpected file in cursor archive"))
            path = dest.joinpath(*parts[1:])
            if member.issym() and cursor and re.fullmatch(r"[A-Za-z0-9_-]+", member.linkname):
                if path in aliases:
                    raise ValueError(tr("Duplicate cursor alias"))
                aliases[path] = member.linkname
            elif member.isfile():
                with tar.extractfile(member) as source, path.open("xb") as output:
                    shutil.copyfileobj(source, output)
            else:
                raise ValueError(tr("Unsafe cursor archive entry"))
    for path, name in aliases.items():
        path.symlink_to(name)
    if not (cursors / "default").is_file() or not (dest / "index.theme").is_file():
        raise ValueError(tr("Incomplete cursor archive"))
    for path in cursors.iterdir():
        if path.resolve(strict=True).parent != cursors.resolve():
            raise ValueError(tr("Cursor link outside the target directory"))
        with path.open("rb") as f:
            if f.read(4) != b"Xcur":
                raise ValueError(tr("Damaged cursor file: {0}").format(path.name))


def stage_cursor(dest):
    try:
        unpack_cursor(fetch("bibata"), dest)
        shutil.copyfile(ROOT / "docs/Bibata-LICENSE.txt", dest / "LICENSE")
    except (tarfile.TarError, EOFError, RuntimeError) as error:
        raise ValueError(tr("Invalid Bibata archive")) from error


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(prog="niriflow deps", description=tr("Dependencies, upstream versions and verified downloads"))
    opts = parser.add_mutually_exclusive_group()
    opts.add_argument("--fetch", nargs="+", metavar="KEY", help=tr("Prefetch a registered asset"))
    opts.add_argument("--upstream", action="store_true", help=tr("Check upstream releases without installing"))
    opts.add_argument("--version-of", metavar="NAME", help=tr("Print the compatibility baseline"))
    opts.add_argument("--copy", nargs=2, help=argparse.SUPPRESS)
    opts.add_argument("--fingerprint", nargs="+", help=argparse.SUPPRESS)
    parser.add_argument("--local", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.version_of:
        print(compatibility.baselines()[args.version_of])
    elif args.upstream:
        compatibility.check_upstream()
    elif args.copy:
        fetch(args.copy[0], Path(args.copy[1]), args.local)
    elif args.fetch:
        for key in args.fetch:
            print(key, fetch(key))
    elif args.fingerprint:
        print(fingerprint(*args.fingerprint))
    else:
        compatibility.probe_components()
        print(tr("Bibata Modern Ice · Release archive"), compatibility.baselines()["bibata"])
        print(tr("Download cache"), cache_root())
        for key, spec in catalog().items():
            cached = cache_root() / spec.sha256
            state = tr("Verified") if valid(cached, spec.sha256) else (
                tr("Verification failed") if cached.exists() or cached.is_symlink() else tr("Not cached"))
            print(state, key)


def fingerprint(*groups):
    pins = [(key, value.url, value.sha256) for key, value in catalog().items() if value.group in groups]
    if not pins:
        raise ValueError(tr("Missing build dependencies"))
    return hashlib.sha256(json.dumps(sorted(pins)).encode()).hexdigest()


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        sys.exit(tr("Dependency setup failed: {0}").format(error))
