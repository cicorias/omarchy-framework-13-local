# Local LLM Serving in Containers (Framework Laptop 13: Ryzen AI 9 HX 370 / Radeon 890M)

Machine: Omarchy (Arch), kernel 7.2.5, Docker 29.7.2. Tested 2026-10-03.

**Files:** [`~/Work/llm/`](../llm/): `compose.yaml` (llama.cpp Vulkan only, digest-pinned),
`compose.all.yaml` (all four engines for A/B), `models.ini`, `chat.py`,
`Modelfile.gemma4-e4b`, `bench/`. All host-side changes, with undo commands, are in
[`llm/HOST-CHANGES.md`](../llm/HOST-CHANGES.md).
**Host packages installed: none.** The kernel, boot, `/etc` and BIOS were not changed.

---

## Bottom line

- **Use `ghcr.io/ggml-org/llama.cpp:server-vulkan`.** It is the official image, 0.29 GiB to download, and works as published. It was the fastest backend in every test on this machine.
- **The ROCm builds work but are slower here,** and the llama.cpp ROCm image is 30.7 GB on disk.
- **Ollama works but needs `OLLAMA_IGPU_ENABLE=1`.** Without it, Ollama silently ignores the 890M and runs on the CPU. With matching backends it is about 2–12% slower than llama.cpp.
- **The NPU is not usable by Ollama or llama.cpp.**

## Hardware as containers see it

| Item | Value |
|---|---|
| iGPU | Radeon 890M, **gfx1150** (RDNA 3.5). 0.5 GiB carve-out plus **31 GiB GTT** (shared system RAM) |
| Vulkan in container | `AMD Radeon 890M Graphics (RADV STRIX1)`, **32297 MiB**, `uma: 1`, `int dot: 1`, `matrix cores: KHR_coopmat` |
| ROCm in container | `gfx1150 (0x1150)`, **31785 MiB**. Native kernels, no `HSA_OVERRIDE_GFX_VERSION` needed |
| NPU | XDNA2, firmware 1.1.2.64, `amdxdna` loaded. Needs host `xrt` packages (not installed); see the NPU section |
| Device files | `/dev/kfd` and `/dev/dri/renderD128` are both `0666`, so the container's group IDs don't matter |

Both backends see the whole GTT pool. Kernel 7.2's amdgpu uses GTT on APUs with a small carve-out, so no `ttm`/`gttsize` changes are needed for 31 GiB.

## Benchmarks (measured on this machine)

Model: `gemma-4-E4B-it-Q4_K_M.gguf` (4.95 GiB, from LM Studio), all layers on the GPU.
Raw output is in [`llm/bench/`](../llm/bench/).

**`llama bench`, llama.cpp b11371** (tokens/s, 3 repetitions):

| Test | Vulkan FA=off | Vulkan FA=on | ROCm FA=off | ROCm FA=on |
|---|---|---|---|---|
| pp512 | 621.9 | **673.2** | 564.7 | 546.9 |
| pp4096 | 603.8 | **644.3** | 503.0 | 507.9 |
| tg128 | 22.1 | **22.4** | 17.8 | 18.5 |

**Through each server** (a chat request; generation tokens/s):

| Engine / backend | Generation tokens/s | Notes |
|---|---|---|
| llama.cpp `server-vulkan` | **21.8** | Output correct |
| llama.cpp `server-rocm` | 18.6 | Output correct; did not hit the gfx1150 garbling bug #27727 |
| Ollama 0.35.1 `:latest` (Vulkan) | 19.6 | Bundles an older llama.cpp (b11232) |
| Ollama 0.35.1 `:rocm` | 18.2 | |
| LM Studio (earlier log, backend unknown) | 21.2 | pp about 422 tokens/s |

**Vulkan is ahead of ROCm by about 19–27% on prompt processing and about 21% on generation.**
Community data on Llama-2-7B had suggested ROCm might win prompt processing. That did not hold for this model and build. Re-check on a large MoE model before ruling ROCm out for good.

## Findings that contradict common advice

1. **Ollama drops this iGPU by default.** In `discover/runner.go`, integrated GPUs are only kept by default if they are CUDA or ROCm **gfx1151**. Without the flag, Ollama logs:
   `dropping integrated GPU; to enable, set OLLAMA_IGPU_ENABLE=1 … compute=gfx1150` and then runs on the CPU. **Set `OLLAMA_IGPU_ENABLE=1`** for both the ROCm and Vulkan backends.
2. **The stock `ollama/ollama:latest` image does include AMD Vulkan.** Its Dockerfile only installs `libvulkan1`, but because `--no-install-recommends` isn't used, apt also installs the recommended `mesa-vulkan-drivers` (25.2.8). You don't need a custom Dockerfile. (I first reported the opposite from reading the Dockerfile, then disproved it by testing.)
3. **`CAP_PERFMON` is not needed.** The docs say Vulkan needs it (or root) to report free VRAM. Here the stock container reported `available="30.5 GiB"` without it.
4. **The container memory limit (`mem_limit`) does not cap GPU memory.** With Vulkan, the container's memory cgroup showed 220 MiB while GTT use rose by 7 GiB. GPU memory is limited only by the 31 GiB GTT pool, so keep one model resident at a time (`LLAMA_ARG_MODELS_MAX=1`, `OLLAMA_MAX_LOADED_MODELS=1`). ROCm does charge about 3 GiB of host memory to the container.
5. **Since May 2026, Ollama is a wrapper around llama.cpp.** It runs upstream `llama-server` as a subprocess (ollama PR #16031), currently pinned about a week behind. It exposes fewer settings: no `-ot`, no `--n-cpu-moe`, no separate K/V cache types.
6. **`--no-mmap` / `LLAMA_ARG_NO_MMAP` no longer exist in llama.cpp.** Use `LLAMA_ARG_LOAD_MODE=none|mmap|mlock|…` instead.

## Usage

```bash
cd ~/Work/llm
docker compose up -d                       # compose.yaml: Vulkan llama-server on 127.0.0.1:8080 (web UI + OpenAI API)
python3 chat.py "hello"                    # stdlib-only smoke test; prints speed
docker compose stop

# A/B and alternatives: compose.all.yaml (run ONE GPU service at a time; they share the GTT pool)
docker compose -f compose.all.yaml --profile rocm up -d llama-rocm              # :8081
docker compose -f compose.all.yaml --profile ollama up -d ollama                # :11434
docker compose -f compose.all.yaml --profile ollama-vulkan up -d ollama-vulkan  # :11435
```

- **Adding a model:** add a `[name]` section to `models.ini`, using either `model = /models/lmstudio/...gguf` or `hf-repo = user/repo:Q4_K_M`, then `docker compose restart`. The router only reads presets at startup.
- **Benchmarking a backend:** `docker run --rm --device /dev/dri -v ~/.lmstudio/models:/m:ro --entrypoint /app/llama ghcr.io/ggml-org/llama.cpp:server-vulkan bench -m /m/<file>.gguf -ngl 99 -fa 1 -p 512 -n 128`
- **Pinning:** the images are rebuilt daily and "not tested by CI beyond being built", so `compose.yaml` pins the vetted b11371 digest. To upgrade: `docker pull ghcr.io/ggml-org/llama.cpp:server-vulkan`, re-run the benchmark, then update the digest.

## Not done (host changes, documented only)

- **More GPU memory:** add `ttm.pages_limit=12582912` (48 GiB) to the kernel cmdline in Omarchy's limine config and reboot. Keep the BIOS carve-out small.
- **NPU (XDNA2):** run FastFlowLM / AMD Lemonade on the host. It needs `xrt` and `xrt-plugin-amdxdna` installed (pacman) and an unlimited memlock limit. Only community container images exist (passing `/dev/accel/accel0`). It suits small models only (about 60 tokens/s reported for Llama-3.2-1B on an HX 370). **Requires your approval** for the package install.

## Sources

- llama.cpp `.devops/{vulkan,rocm}.Dockerfile`, `tools/server/README.md` (router mode, `LLAMA_ARG_*`): https://github.com/ggml-org/llama.cpp
- Ollama `discover/runner.go` (iGPU admission), PR #16031 (llama-server engine): https://github.com/ollama/ollama
- Ollama GPU and Docker docs: https://docs.ollama.com/gpu, https://docs.ollama.com/docker
- gfx1150 Vulkan vs ROCm community data: llama.cpp discussions #10879 and #15021; lemonade-sdk/llamacpp-rocm #57; ROCm/TheRock #8186
- Known gfx1150 issues: llama.cpp #27727 (HIP + unified memory garbling), #27007 (Vulkan MMVQ on Gemma-4), #27146 (mmproj GTT growth)
- Lemonade / FastFlowLM NPU on Linux: https://lemonade-server.ai/flm_npu_linux.html
