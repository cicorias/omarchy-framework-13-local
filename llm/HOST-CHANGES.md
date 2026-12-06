# Host changes ledger — LLM containers

Policy: the host stays unchanged. No packages, kernel/boot, sysctl, `/etc` or BIOS changes.
Only the minor, reversible items below were made, each with its undo command.
Baseline before any change: [`baseline-2026-10-03.txt`](baseline-2026-10-03.txt) (Docker was empty; 977 pacman packages).

## Changes made (2026-10-03)

| # | Change | Where it lives | Size | Undo |
|---|---|---|---|---|
| 1 | User added to `docker` group (done **by you** before this work) | `/etc/group` | — | `sudo gpasswd -d $USER docker` |
| 2 | Image `ghcr.io/ggml-org/llama.cpp:server-vulkan` (b11371, `sha256:4507f4ad…`) | `/var/lib/docker` | 1.21 GB | `docker image rm ghcr.io/ggml-org/llama.cpp:server-vulkan` |
| 3 | Image `ghcr.io/ggml-org/llama.cpp:server-rocm` (b11371, `sha256:e1260406…`) | `/var/lib/docker` | **30.7 GB** | `docker image rm ghcr.io/ggml-org/llama.cpp:server-rocm` |
| 4 | Image `ollama/ollama:rocm` (0.35.1) | `/var/lib/docker` | 4.62 GB | `docker image rm ollama/ollama:rocm` |
| 5 | Image `ollama/ollama:latest` (0.35.1) | `/var/lib/docker` | 9.37 GB | `docker image rm ollama/ollama:latest` |
| 6 | Volume `llm_ollama-models` (Gemma-4 E4B imported from the LM Studio GGUF) | `/var/lib/docker/volumes` | 5.3 GB | `docker volume rm llm_ollama-models` |
| 7 | Volume `llm_llama-cache` (empty; for `-hf` downloads) | `/var/lib/docker/volumes` | 0 B | `docker volume rm llm_llama-cache` |
| 8 | 4 stopped containers (`llama`, `llama-rocm`, `ollama`, `ollama-vulkan`) and network `llm_default` | Docker | 18 MB | `docker compose -f compose.all.yaml --profile '*' down` |
| 9 | Files in `~/Work/llm/` and `~/Work/docs/local-llm-containers.md` | your repo | small | `git` / `rm` |
| 10 | Claude Code `permissions.ask` rules (package installs and `sudo` always prompt) | `~/.claude/settings.json` | — | delete the `permissions` block |

## Changes made (2026-12-05) — PyTorch on ROCm

| # | Change | Where it lives | Size | Undo |
|---|---|---|---|---|
| 11 | Image `torch-rocm:py3.12`, built from `~/Work/pytorch/Dockerfile` (torch 2.15.0+rocm10.2.0, `309bba235c37`) | `/var/lib/docker` | 9.31 GB | `docker image rm torch-rocm:py3.12` |
| 12 | BuildKit cache for the image, including the uv download cache mount | `/var/lib/docker` (buildkit) | several GB | `docker builder prune` |
| 13 | MIOpen kernel cache, created by `run.sh` on the first container run | `~/.cache/miopen` | grows with use | `rm -rf ~/.cache/miopen` |
| 14 | Project venv (installed by you with `uv pip install`, then managed by `uv sync`) | `~/Work/pytorch/.venv` | several GB | `rm -rf ~/Work/pytorch/.venv` |

Built and then removed during testing: `local/ollama-vulkan` image and its build cache. It turned out to be unnecessary; see the docs.

Never touched: pacman/AUR packages, `/etc`, kernel cmdline/bootloader, sysctl, udev, BIOS, systemd units. Docker was already installed and socket-activated.

**Read-only host access** given to containers: `/dev/dri` (all services) and `/dev/kfd` (ROCm services). `~/.lmstudio/models` is mounted `:ro`. Ports are bound to `127.0.0.1` only.

**Container privileges to be aware of:**
- `security_opt: seccomp=unconfined` on `llama-rocm`. The ROCm image was not tested without it.
- `ulimits.memlock: -1` and `mem_limit: 40g` on all services. These are per-container cgroup settings; the host limits are unchanged.

## Remove everything

```bash
cd ~/Work/llm
docker compose -f compose.all.yaml --profile '*' down -v --rmi all   # containers, network, both volumes, all 4 images
docker builder prune -af
```

## Recommended slim-down (keep only the winner)

Vulkan won every benchmark, so the ROCm images (35 GB) are only worth keeping for further A/B tests:

```bash
docker image rm ghcr.io/ggml-org/llama.cpp:server-rocm ollama/ollama:rocm
```
