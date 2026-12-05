#!/usr/bin/env bash
# Run from a checkout with the build module installed, e.g. pip install -e '.[dev]'.
set -euo pipefail

root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"
tag="${1:?usage: bash scripts/build-release.sh vX.Y.Z}"
version="$(python -c 'import tomllib; print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"])')"
if [[ "$tag" != "v$version" || ! "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ || ! -f "docs/releases/$tag.md" ]]; then
    echo "Tag, package version and release notes must agree." >&2
    exit 2
fi
mkdir release-artifacts
python -m build --outdir release-artifacts
python -m edgepulse.agent_bundle --output release-artifacts/edgepulse-agent.pyz
cp docs/examples/release-report.md release-artifacts/edgepulse-validation-example.md
python -IS release-artifacts/edgepulse-agent.pyz --help >/dev/null

wheel="$root/release-artifacts/edgepulse_lab-$version-py3-none-any.whl"
smoke="$(mktemp -d)"
trap 'rm -rf -- "$smoke"' EXIT
(
    cd "$smoke"
    python -m venv .venv
    .venv/bin/python -m pip install "$wheel"
    .venv/bin/python - <<'PY'
from urllib.request import urlopen
from edgepulse.drill import local_lab

with local_lab(token="", demo=True) as client:
    for path, snippet in (("/", b"EdgePulse"), ("/app.js", b"/api/fleet"), ("/style.css", b"--")):
        with urlopen(f"http://127.0.0.1:{client.port}{path}", timeout=5) as response:
            assert response.status == 200 and snippet in response.read(), path
PY
)
(
    cd release-artifacts
    sha256sum -- *.whl *.tar.gz *.pyz edgepulse-validation-example.md > SHA256SUMS
    sha256sum -c SHA256SUMS
)
