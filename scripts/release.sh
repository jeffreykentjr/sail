#!/usr/bin/env bash
# Builds Sail's release tarballs and uploads them to a DRAFT GitHub release
# (docs/releasing.md), then starts the attest-release workflow for it. Local
# only: CI never builds or publishes releases.
#
#   scripts/release.sh VERSION       build both platforms, package, draft release
#   scripts/release.sh package VERSION LINUX_STAGE MACOS_STAGE
#                                    package already qualified stages, no rebuild or upload
#   scripts/release.sh stage OUT ENGINE_BUILD
#                                    copy this checkout's release binaries
#                                    (target/release) and Sail's Verus (the
#                                    validated fork runtime, which is also the
#                                    repair engine) into OUT, then self-check it
#
# VERSION must start with the workspace version in Cargo.toml (for example
# 0.1.0 or 0.1.0-rc.1); the binaries are built with SAIL_VERSION=VERSION so
# `sail --version` reports it exactly. Run on an Apple-silicon Mac with a clean checkout
# of a commit already on origin. The Linux build runs on a native x86-64 host
# (scripts/perf-host.py, lane $SAIL_RELEASE_LANE, default `release`), inside
# the CI image, whose engine runtime is the pinned artifact
# (engine/verus/artifact-linux.json). The macOS engine is the pinned runtime
# in engine/verus/artifact-macos.json (built locally from the pinned fork
# commit, qualified per docs/validation/macos-engine.md, and published on the
# public fork's releases). Every archive ships the runtime: Sail runs no other
# Verus (ADR 0043).
#
# The draft's body is scripts/release-notes.py VERSION: the curated
# docs/release-notes/X.Y.Z.md with links to the tagged source, then the assets.
#
# Never publishes: the release stays a draft until the owner publishes it.
set -euo pipefail
umask 022

# Factory/smoke tooling only; installed Sail does not invoke Python.
release_python="${SAIL_RELEASE_PYTHON:-python3}"
"$release_python" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else "release tooling requires Python 3.12 or newer; set SAIL_RELEASE_PYTHON")'
cd "$(dirname "$0")/.."

repo="jeffreykentjr/sail"
die() { echo "release: $*" >&2; exit 1; }

# The runtime variant directory a sail binary looks for beside itself
# (sail_verus::engine::bundled_dir), checked through the binary's own
# discovery with an empty cache and no SAIL_VERUS_BUILD, so nothing else can
# satisfy it.
self_check() {
  local out="$1" scratch status
  local reported
  reported="$("$out/bin/sail" --version)"
  if [ -n "${SAIL_VERSION:-}" ] && [ "$reported" != "sail $SAIL_VERSION" ]; then
    die "sail reports \"$reported\", not \"sail $SAIL_VERSION\""
  fi
  # Reports state the same version (sail_api::VERSION); the MCP server's
  # serverInfo is the cheapest one to read.
  case "$(printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"release","version":"0"}}}' \
    | "$out/bin/sail" mcp 2>/dev/null)" in
    *"\"version\":\"${reported#sail }\"}"*) ;;
    *) die "sail mcp does not report version ${reported#sail }" ;;
  esac
  [ -x "$out/bin/sail-z3" ] || die "sail-z3 missing from $out"
  # `sail kani` runs CBMC through the supervisor installed beside sail
  # (ADR 0182); called by its own name it refuses with SAIL6344.
  [ -x "$out/bin/sail-kani-supervise" ] || die "sail-kani-supervise missing from $out"
  case "$("$out/bin/sail-kani-supervise" 2>&1 >/dev/null; echo "exit $?")" in
    *"error[SAIL6344]"*"exit 2") ;;
    *) die "sail-kani-supervise in $out is not Sail's Kani tool supervisor" ;;
  esac
  # Native temporal checking ships in every archive (ADR 0172): the linked
  # backend must authenticate the staged worker against its manifest.
  scratch="$(mktemp -d)"
  status="$(SAIL_CACHE_DIR="$scratch" "$out/bin/sail" runtime capabilities --cache "$scratch")" \
    || { rm -rf "$scratch"; die "sail runtime capabilities failed in $out"; }
  rm -rf "$scratch"
  "$release_python" -c 'import json, sys; t = json.loads(sys.argv[1])["temporal"]; sys.exit(0 if t["installed"] and t["worker_sha256"] else "native temporal worker not installed: " + json.dumps(t))' "$status" \
    || die "the native temporal worker in $out is not installed"
  scratch="$(mktemp -d)"
  status="$(env -u SAIL_VERUS_BUILD SAIL_CACHE_DIR="$scratch" "$out/bin/sail" engine status --output json)" \
    || { rm -rf "$scratch"; die "the bundled Verus runtime in $out failed validation"; }
  rm -rf "$scratch"
  case "$status" in
    *"\"build\":\"$(cd "$out/engine" && pwd -P)/"*) ;;
    *) die "sail did not select the bundled engine: $status" ;;
  esac
  echo "$status"
}

# stage OUT ENGINE_BUILD: bin/{sail,sail-z3}, the Kani tool supervisor
# bin/sail-kani-supervise (ADR 0182), the native temporal worker
# bin/sail-runtime-worker with its installation manifest (ADR 0172), and
# engine/<variant>/ holding exactly the runtime files the manifest binds
# (sail-build.json and verus/source/target-verus/release/*). The variant name
# is the build's own (resolved) directory name, which sail requires to match
# its host and pins.
stage() {
  local out="${1:?usage: scripts/release.sh stage OUT ENGINE_BUILD}"
  local build="${2:?stage needs ENGINE_BUILD: every archive ships the Sail Verus runtime, ADR 0043}"
  local runtime=verus/source/target-verus/release variant
  [ -x target/release/sail-runtime-worker ] \
    || die "target/release/sail-runtime-worker is missing: build the sail-solve package's binaries"
  [ -x target/release/sail-kani-supervise ] \
    || die "target/release/sail-kani-supervise is missing: build the sail-solve package's binaries"
  rm -rf "$out"
  mkdir -p "$out/bin"
  # Sail's licence and the notices for everything else the archive
  # redistributes. Stale notices fail the release: the check regenerates them
  # from the locks and the pinned fork (scripts/third-party-notices.py).
  local notices
  notices="$(mktemp -d)"
  "$release_python" -B scripts/third-party-notices.py --check --work "$notices/work" \
    || die "THIRD-PARTY-NOTICES is stale: regenerate it with scripts/third-party-notices.py"
  rm -rf "$notices"
  cp LICENSE THIRD-PARTY-NOTICES "$out/"
  cp target/release/sail target/release/sail-z3 target/release/sail-runtime-worker \
    target/release/sail-kani-supervise "$out/bin/"
  chmod 755 "$out/bin/sail" "$out/bin/sail-z3" "$out/bin/sail-runtime-worker" "$out/bin/sail-kani-supervise"
  # Drop the release profile's line tables from the shipped binaries (symbols
  # stay, so backtraces still name functions). Only Sail's own binaries: the
  # engine runtime files are bound to their manifest digests.
  strip -S "$out/bin/sail" "$out/bin/sail-z3" "$out/bin/sail-runtime-worker" "$out/bin/sail-kani-supervise"
  # The manifest binds the final stripped worker bytes.
  "$release_python" -B scripts/stage-temporal-worker.py "$out/bin/sail-runtime-worker" "$out/bin"
  build="$(cd "$build" && pwd -P)"
  variant="$(basename "$build")"
  mkdir -p "$out/engine/$variant/$runtime"
  cp "$build/sail-build.json" "$out/engine/$variant/"
  find "$build/$runtime/" -maxdepth 1 \( -type f -o -type l \) -exec cp -L {} "$out/engine/$variant/$runtime/" \;
  self_check "$out"
  # Record with the final stripped bodies; only a complete Current proof is
  # atomically installed into the adjacent dependency bundle.
  "$release_python" -B scripts/release-shipped.py record "$out" --evidence "$out-proof-evidence"
  "$release_python" -B scripts/release-shipped.py verify "$out"
}

# package DIR NAME: NAME.tar.gz (top directory NAME, root-owned entries) and
# NAME.tar.gz.sha256 in `shasum -a 256` format, in dist/.
package() {
  local dir="$1" name="$2" parent
  "$release_python" -B scripts/release-shipped.py verify "$dir"
  parent="$(mktemp -d)"
  cp -R "$dir" "$parent/$name"
  tar -C "$parent" --uid 0 --gid 0 --uname root --gname root -czf "dist/$name.tar.gz" "$name"
  rm -rf "$parent"
  (cd dist && shasum -a 256 "$name.tar.gz" >"$name.tar.gz.sha256")
}

# Preserve the exact bodies used by native qualification. Each stage has
# already passed native self-checks and its recorded version was checked there.
package_stages() {
  [ "$#" = 3 ] || die "usage: scripts/release.sh package VERSION LINUX_STAGE MACOS_STAGE"
  local version="$1" linux="$2" macos="$3" workspace target
  [ "$(uname -s)-$(uname -m)" = Darwin-arm64 ] || die "package on an Apple-silicon Mac"
  linux="$(cd "$linux" && pwd -P)" || die "cannot open Linux stage"
  macos="$(cd "$macos" && pwd -P)" || die "cannot open macOS stage"
  workspace="$(sed -n 's/^version = "\(.*\)"/\1/p' Cargo.toml | head -n1)"
  [ "$version" = "$workspace" ] || die "VERSION must equal the workspace version $workspace for matching crate publication"
  python3 scripts/crate-resources.py check
  case "$version" in *[!a-zA-Z0-9.+-]*) die "invalid package version" ;; esac
  # Verify both complete indexes before creating either archive, and refuse
  # platform swaps by the pinned runtime manifest, never by directory names.
  "$release_python" -B scripts/release-shipped.py verify "$linux" >/dev/null
  "$release_python" -B scripts/release-shipped.py verify "$macos" >/dev/null
  "$release_python" - "$linux" "$macos" <<'PYCODE'
import json, sys
from pathlib import Path
for platform, stage in zip(('linux', 'macos'), sys.argv[1:]):
    pin = json.loads(Path(f'engine/verus/artifact-{platform}.json').read_bytes())
    index = json.loads((Path(stage)/'release-files.json').read_bytes())
    assert index['proof']['runtime_manifest_sha256'] == pin['manifest_sha256'], f'{platform} runtime mismatch'
PYCODE
  for target in x86_64-unknown-linux-gnu aarch64-apple-darwin; do
    [ ! -e "dist/sail-$version-$target.tar.gz" ] && [ ! -e "dist/sail-$version-$target.tar.gz.sha256" ] \
      || die "package already exists for $target"
  done
  mkdir -p dist
  package "$linux" "sail-$version-x86_64-unknown-linux-gnu"
  package "$macos" "sail-$version-aarch64-apple-darwin"
}

release() {
  local version="$1" workspace commit lane remote
  workspace="$(sed -n 's/^version = "\(.*\)"/\1/p' Cargo.toml | head -n1)"
  case "$version" in "$workspace"|"$workspace"-*) ;; *) die "VERSION must start with the workspace version $workspace" ;; esac
  [ "$(uname -s)-$(uname -m)" = Darwin-arm64 ] || die "run on an Apple-silicon Mac (it builds aarch64-apple-darwin locally)"
  [ -z "$(git status --porcelain)" ] || die "the checkout is not clean"
  commit="$(git rev-parse HEAD)"
  git fetch -q origin
  remote="$(git branch -r --contains "$commit")" || die "cannot list the remote branches containing $commit"
  [ -n "$remote" ] || die "commit $commit is not on origin"
  if gh release view "v$version" --repo "$repo" >/dev/null 2>&1; then
    die "release v$version already exists"
  fi
  rm -rf dist && mkdir -p dist
  # The release body is the curated docs/release-notes file; refuse before
  # building when it is missing.
  "$release_python" scripts/release-notes.py "$version" "$commit" >dist/release-notes.md
  # The binaries report the exact release version (`sail --version`), and
  # self_check requires it.
  export SAIL_VERSION="$version"

  # Linux: build and stage inside the CI image on a native host.
  lane="${SAIL_RELEASE_LANE:-release}"
  case "$lane" in ""|*[!a-z0-9-]*) die "SAIL_RELEASE_LANE must be [a-z0-9-]" ;; esac
  if ! [ -f "$HOME/.sail-perf/$lane.env" ]; then
    # A host this script starts is torn down however it exits. The trap
    # outlives this function, so it carries the lane's value, not the local.
    # shellcheck disable=SC2064
    trap "scripts/perf-host.py down $lane" EXIT
    scripts/perf-host.py up "$lane"
  fi
  scripts/perf-host.py sync "$lane"
  scripts/perf-host.py run "$lane" env SAIL_RELEASE_OUT=release-out SAIL_VERSION="$version" ci/local.py release
  mkdir -p dist/stage/linux
  scripts/perf-host.py ssh "$lane" tar -C sail/release-out -cf - . | tar -C dist/stage/linux -xf -
  package dist/stage/linux "sail-$version-x86_64-unknown-linux-gnu"

  # macOS: build and stage here.
  cargo build --release --locked -p sail-solve -p sail-shim
  # The pinned, qualified runtime (engine/verus/artifact-macos.json) from the
  # fork's public release; install checks its digest and every file.
  local build
  build="$(python3 ci/engine-artifact.py fetch --pin engine/verus/artifact-macos.json --cache dist/engine)"
  stage dist/stage/macos "$build"
  rm -rf dist/engine
  package dist/stage/macos "sail-$version-aarch64-apple-darwin"
  rm -rf dist/stage

  gh release create "v$version" --repo "$repo" --draft --target "$commit" \
    --title "Sail $version" \
    --notes-file dist/release-notes.md \
    dist/*.tar.gz dist/*.tar.gz.sha256
  gh release view "v$version" --repo "$repo" --json url,isDraft,assets \
    --jq '"\(.url) draft=\(.isDraft)", (.assets[] | "  \(.name) \(.size)")'
  # Provenance for scripts/install.py: the attest-release workflow signs each
  # draft archive's digest for this repository. Check it before publishing.
  gh workflow run attest-release.yml --repo "$repo" -f tag="v$version"
  echo "Started the attest-release workflow. Before publishing, check each archive:"
  for target in x86_64-unknown-linux-gnu aarch64-apple-darwin; do
    echo "  gh attestation verify dist/sail-$version-$target.tar.gz --repo $repo"
  done
}

case "${1:-}" in
  stage) shift; stage "$@" ;;
  package) shift; package_stages "$@" ;;
  ""|-h|--help) sed -n '2,30p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
  *) release "$1" ;;
esac
