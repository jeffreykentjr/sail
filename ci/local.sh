#!/usr/bin/env bash
# Runs a CI step (see ci/run.sh) locally, in the same image CI uses.
#
#   ci/local.sh gate
#   ci/local.sh solver
#   ci/local.sh e2e
#   ci/local.sh conformance fast pr
#   ci/local.sh conformance kani fast
#
# The image is linux/amd64 (the reference platform; Verus publishes no Linux
# arm64 build), so on Apple silicon it runs under emulation: correct, but
# slower than CI. The build directory and sail's cache live in Docker
# volumes, so they never mix with the host's own `target/`.
set -euo pipefail
cd "$(dirname "$0")/.."
sail_target_volume="$(ci/target-volume.sh)"
if [ "${1:-}" = target-volume ]; then
  [ "$#" -eq 1 ] || { echo 'usage: ci/local.sh target-volume' >&2; exit 2; }
  echo "$sail_target_volume"
  exit 0
fi
# Only these phases invoke the real external MCP client. The core target keeps
# every pinned Rust, verifier, solver and corpus tool unchanged.
sail_image_target=core
if [ "${1:-}" = e2e ]; then
  case "${2:-full}" in full|managed) sail_image_target=mcp ;; esac
fi
image="sail-ci:$(python3 ci/image-tag.py "$sail_image_target")"
if ! docker image inspect "$image" >/dev/null 2>&1; then
  docker buildx build --platform linux/amd64 -f ci/Dockerfile \
    --target "$sail_image_target" -t "$image" --load .
fi
sail_runtime_env=()
for sail_env_name in CI SAIL_UNIT_TIMEOUT SAIL_VERUS_RELEASE SAIL_CONFORMANCE_OUT SAIL_KANI_ROUNDS SAIL_KANI_JOBS SAIL_RELEASE_OUT SAIL_VERSION SAIL_BUILD_JOBS SAIL_BENCH_LABEL SAIL_E2E_OUTPUT_OUT SAIL_CARGO_RANGE_TOOLCHAINS SAIL_CARGO_RANGE_DIVERGENT SAIL_CARGO_RANGE_CANDIDATES SAIL_CARGO_RANGE_E2E SAIL_CARGO_RANGE_E2E_UNQUALIFIED SAIL_MANAGED_SOURCE_DIGEST_MEMO SAIL_MANAGED_TARGET_DIGEST_MEMO SAIL_MANAGED_FILE_TARGET_DIGEST_MEMO; do
  if sail_env_value="$(printenv "$sail_env_name")"; then
    sail_runtime_env+=(-e "$sail_env_name=$sail_env_value")
  fi
done
tty=()
[ -t 1 ] && tty=(-t)
sail_fault_options=()
# Match the one CI job whose real fault control needs a private mount namespace.
if [ "${1:-}" = solver ]; then
  sail_fault_options=(--cap-add SYS_ADMIN --security-opt seccomp=unconfined --security-opt apparmor=unconfined)
fi
docker run --rm ${tty[@]+"${tty[@]}"} ${sail_runtime_env[@]+"${sail_runtime_env[@]}"} ${sail_fault_options[@]+"${sail_fault_options[@]}"} --platform linux/amd64 \
  -v "$PWD:/work" -w /work \
  -v "$sail_target_volume:/work/target" \
  -v sail-ci-cache:/root/.cache/sail \
  "$image" ci/run.sh "$@"
