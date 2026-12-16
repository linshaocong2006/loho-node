#!/usr/bin/env bash
# Read-only release checks; optionally use an extracted official Xray binary.
set -euo pipefail
cd "$(dirname "$0")/.."
test_dir=$(mktemp -d -t loho-test.XXXXXXXX)
trap 'rm -rf -- "$test_dir"' EXIT
bash -n install.sh
bash -n loho-node-onekey.sh
grep -E '  (loho-node-onekey|install)\.sh$' SHA256SUMS | sha256sum -c -
digest=$(sha256sum loho-node-onekey.sh | cut -d ' ' -f1)
grep -Fxq "loho_payload_sha256='$digest'" install.sh
bash loho-node-onekey.sh --check
bash loho-node-onekey.sh --extract-source "$test_dir/src"
python3 node-view-src/test_fresh_prompts.py "$test_dir/src"
python3 node-view-src/test_reality_security.py "$test_dir/src"
if [[ -n "${1:-}" ]]; then
    python3 node-view-src/test_reality_transport.py "$test_dir/src" "$1"
fi
