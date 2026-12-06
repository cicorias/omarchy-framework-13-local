#!/usr/bin/env bash
# Helper for the PyTorch-on-ROCm project; normally called through `mise run <task>`.
# Usage: ./run.sh {sync|check|info|docker-build|docker-check|docker-shell|docker-run CMD...}
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

# .env wins over these defaults. mise already loads .env; load it here too for runs without mise.
if [[ -f .env ]]; then
  set -a; source .env; set +a
fi

PYTHON_VERSION="$(tr -d '[:space:]' < .python-version)"
: "${IMAGE:=torch-rocm:py${PYTHON_VERSION}}"
: "${MIOPEN_CACHE:=$HOME/.cache/miopen}"
: "${PYTORCH_HIP_ALLOC_CONF:=expandable_segments:True}"
export PYTORCH_HIP_ALLOC_CONF

gpu_note() {
  echo "Note: this runs on the 890M, which also draws the desktop. Save open work first." >&2
}

docker_run() {
  local env_file=()
  [[ -f .env ]] && env_file=(--env-file .env)
  mkdir -p "$MIOPEN_CACHE"   # create it as you, or Docker creates it as root
  docker run --rm -it \
    --device=/dev/kfd --device=/dev/dri \
    --ipc=host --shm-size=8g \
    --user "$(id -u):$(id -g)" \
    "${env_file[@]}" \
    -e PYTORCH_HIP_ALLOC_CONF \
    -v "$MIOPEN_CACHE:/cache/miopen" \
    -v "$PWD:/work" -w /work \
    "$IMAGE" "$@"
}

cmd="${1:-help}"
shift || true
case "$cmd" in
  sync)
    uv sync --frozen
    ;;
  check)
    gpu_note
    uv run --frozen python gpu_check.py
    ;;
  info)
    echo "python   .python-version = $PYTHON_VERSION; active: $(python3 -V 2>&1) at $(command -v python3)"
    echo "uv       $(uv --version)"
    echo "venv     ${VIRTUAL_ENV:-not active} ($([[ -d .venv ]] && echo '.venv exists' || echo 'no .venv yet'))"
    echo ".env     $([[ -f .env ]] && echo 'loaded' || echo 'none (copy .env.example to .env)')"
    echo "image    $IMAGE ($(docker image inspect "$IMAGE" >/dev/null 2>&1 && echo built || echo 'not built'))"
    echo "miopen   cache $MIOPEN_CACHE"
    ;;
  docker-build)
    docker build -t "$IMAGE" .
    echo "Built $IMAGE. Record it in ../llm/HOST-CHANGES.md (images live in /var/lib/docker)."
    ;;
  docker-check)
    gpu_note
    docker_run python gpu_check.py
    ;;
  docker-shell)
    docker_run bash
    ;;
  docker-run)
    docker_run "$@"
    ;;
  *)
    sed -n '2,3p' "$0" | sed 's/^# \{0,1\}//'
    [[ "$cmd" == help ]] || exit 1
    ;;
esac
