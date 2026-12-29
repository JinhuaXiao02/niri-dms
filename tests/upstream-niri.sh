#!/usr/bin/env bash
# CI only. Use the release's own parser, vendored dependencies and Cargo.lock.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp" || exit 1
gh api repos/niri-wm/niri/releases/latest > release.json
unset GH_TOKEN
tag=$(jq -er '.tag_name' release.json)
[[ "$tag" =~ ^v[0-9]+\.[0-9]+(\.[0-9]+)?$ ]]
archive="niri-${tag#v}-vendored-dependencies.tar.xz"
digest=$(jq -er --arg name "$archive" '.assets[] | select(.name == $name) | .digest' release.json)
[[ "$digest" =~ ^sha256:[a-f0-9]{64}$ ]]
echo "Validating with niri-config $tag"
curl --retry 3 -fsSL "https://codeload.github.com/niri-wm/niri/tar.gz/refs/tags/$tag" |
    tar xz --strip-components=1
curl --retry 3 -fsSL "https://github.com/niri-wm/niri/releases/download/$tag/$archive" -o vendor.tar.xz
echo "${digest#sha256:}  vendor.tar.xz" | sha256sum --check -
tar xf vendor.tar.xz
mkdir -p .cargo niri-config/src/bin
python3 - <<'PY'
import json, tomllib
from pathlib import Path
from urllib.parse import parse_qs

config = ['[source.crates-io]', 'replace-with = "vendored"',
          '[source.vendored]', 'directory = "vendor"']
deps = tomllib.loads(Path('Cargo.lock').read_text())['package']
for source in sorted({p.get('source', '').split('#')[0] for p in deps}):
    if source.startswith('git+'):
        url, _, query = source[4:].partition('?')
        config.extend([f'[source.{json.dumps(source)}]', f'git = {json.dumps(url)}',
                       'replace-with = "vendored"'])
        for key, values in parse_qs(query).items():
            if key in ('rev', 'tag', 'branch'):
                config.append(f'{key} = {json.dumps(values[0])}')
Path('.cargo/config.toml').write_text('\n'.join(config) + '\n')
PY
cat > niri-config/src/bin/check-dotfiles.rs <<'RS'
fn main() -> Result<(), miette::Report> {
    tracy_client::Client::start();
    let path = std::env::args_os().nth(1).unwrap();
    niri_config::Config::load(std::path::Path::new(&path)).config?;
    Ok(())
}
RS
CARGO_PROFILE_DEV_DEBUG=0 cargo run --frozen -p niri-config --bin check-dotfiles -- "$root/.config/niri/config.kdl"
echo "niri-config $tag passed"
