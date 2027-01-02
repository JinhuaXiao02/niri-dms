#!/usr/bin/env bash
# The candidate runs without network, tokens, a session bus or write access to
# source, the NiriFlow checkout, the candidate diff or the dependency archive.
set -euo pipefail
case "$1" in
    build) access=rw ;;
    test) access=ro ;;
    *) exit 2 ;;
esac
docker run --rm --network none --read-only --cap-drop ALL --security-opt=no-new-privileges \
    --user "$(id -u):$(id -g)" --tmpfs /tmp:rw,exec,nosuid,nodev,size=2g \
    -e HOME=/tmp -e CARGO_HOME=/tmp/cargo -e CARGO_BUILD_JOBS=3 \
    -v "$PWD:/src:ro" -v "$WORK/tree:/work/tree:ro" -v "$WORK/deps:/work/deps:ro" \
    -v "$WORK/metadata.json:/work/metadata.json:ro" -v "$WORK/target:/work/tree/target:$access" \
    -w /src niri-probe python3 -IB tests/probe_niri.py "$1" /work
