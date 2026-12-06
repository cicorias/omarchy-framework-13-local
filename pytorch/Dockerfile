# syntax=docker/dockerfile:1
# PyTorch on ROCm 10.2 for the Radeon 890M (gfx1150). The container holds only userspace; the GPU
# driver stays on the host and is reached through --device=/dev/kfd --device=/dev/dri (see run.sh).
# Python version: from .python-version (uv installs it). Dependencies: exactly uv.lock.
ARG UV_VERSION=0.13.13
FROM ghcr.io/astral-sh/uv:${UV_VERSION} AS uv

FROM ubuntu:24.04
COPY --from=uv /uv /uvx /usr/local/bin/

# libgomp1 (OpenMP) and libatomic1: system libraries torch links against that a bare Ubuntu lacks.
# Everything ROCm (HIP, rocBLAS, MIOpen, ...) comes in the rocm-sdk wheels.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates libgomp1 libatomic1 \
 && rm -rf /var/lib/apt/lists/*

# Venv and Python live outside /work, so mounting the project at runtime never hides or clashes
# with the host's .venv.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_INSTALL_DIR=/opt/python \
    UV_LINK_MODE=copy \
    PATH=/opt/venv/bin:$PATH

WORKDIR /app
COPY .python-version pyproject.toml uv.lock README.md ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen
COPY gpu_check.py ./

# Keep MIOpen's compiled kernels on the host mount; set the env so a --user run can write them.
ENV MIOPEN_USER_DB_PATH=/cache/miopen \
    MIOPEN_CUSTOM_CACHE_DIR=/cache/miopen \
    PYTORCH_HIP_ALLOC_CONF=expandable_segments:True

WORKDIR /work
CMD ["python", "/app/gpu_check.py"]
