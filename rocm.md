# PyTorch on ROCm — Framework 13, Ryzen AI 9 HX 370 / Radeon 890M

Target machine: Framework Laptop 13 (AMD Ryzen AI 300 Series), Omarchy 4.0 (Arch), kernel 7.1.8.

**Bottom line: real GPU acceleration works.** `gfx1150` is a first-class, prebuilt target in
upstream PyTorch ROCm wheels — not a `HSA_OVERRIDE` hack. Evidence in [Compatibility](#compatibility-what-was-actually-verified).

---

## Hardware inventory (verified on this box)

| Item | Value | How verified |
|---|---|---|
| CPU | Ryzen AI 9 HX 370, Zen 5, 12C/24T | `/proc/cpuinfo` |
| CPU ISA | AVX-512 incl. `avx512_bf16`, `avx512_vnni` | `/proc/cpuinfo` flags |
| iGPU | Radeon 890M, RDNA 3.5 | `lspci` `1002:150e` |
| **ROCm target** | **`gfx1150`** | `gfx_target_version=110500` in `/sys/devices/virtual/kfd/kfd/topology/nodes/1/properties` |
| Compute device | `/dev/kfd`, `/dev/dri/renderD128` | both present, mode **`0666`** |
| VRAM carve-out | 512 MB | `mem_info_vram_total` |
| GTT (GPU-addressable RAM) | **31 GB** | `mem_info_gtt_total` = 33329852416 |
| System RAM | 62 GB | `free` |
| NPU | XDNA2, `amdxdna` loaded, `/dev/accel/accel0` | `lsmod`, `modinfo` |
| Host Python | 3.14.7 (only version installed) | `python3 -V` |

Two things above matter more than they look:

- **`/dev/kfd` is `0666`.** The classic "Ubuntu container on Arch host" failure — where the
  container's `render` group GID doesn't match the host's — **cannot bite you here**. Permissions
  are wide open regardless of GID.
- **VRAM is only 512 MB; the GPU reaches the other 31 GB through GTT.** Some tools report only the
  512 MB carve-out and refuse to run. See [Memory](#memory).

---

## Compatibility: what was actually verified

Rather than trusting docs, kernel binaries were inspected directly.

### Upstream PyTorch ROCm wheel — **gfx1150 present**

Read the zip central directory of `torch-2.13.0+rocm7.2-cp312-cp312-manylinux_2_28_x86_64.whl`
(6.2 GB) via HTTP range request, no full download:

| gfx target | entries in wheel |
|---|---|
| gfx1100 (RX 7900) | 191 |
| gfx1151 (Strix Halo) | 191 |
| **gfx1150 (this machine)** | **191** |
| gfx115x (aotriton) | 3472 |

Identical count to fully-supported dGPUs. Files are
`torch/lib/rocblas/library/*_gfx1150.{co,dat}` (96) and
`torch/lib/hipblaslt/library/*_gfx1150.{co,dat,hsaco}` (95).

**`gfx115x` covers 1150/1151/1152/1153 — so aotriton Flash Attention / fused SDPA is built for this GPU.**

### Arch `extra` ROCm 7.2.4 packages — **gfx1150 present**

From the `extra.files` database:

| Package | gfx1150? | Full target list |
|---|---|---|
| `rocblas` 7.2.4 | ✅ 96 files | gfx900…gfx950, gfx1010–1036, gfx1100–1103, **1150, 1151, 1152, 1153**, 1200, 1201 |
| `hipblaslt` 7.2.4 | ✅ 95 files | gfx908–950, gfx1100–1103, **1150, 1151**, 1200, 1201 |
| `python-aotriton` 0.13b | ✅ via `gfx115x` | gfx110x, **gfx115x**, gfx120x, gfx950 |
| `ollama-rocm` | ✅ 96 files | (same list as rocblas) |
| **`miopen-hip` 7.2.4** | ❌ **absent** | gfx803, 900, 906, 908, 90a, 942, 950, **gfx1030 only** |

### The MIOpen gap — the one real caveat

MIOpen ships **no prebuilt kernel/perf database for gfx1150** (it only covers CDNA plus gfx1030).
MIOpen drives **convolutions**. Consequences:

- Conv layers still work — MIOpen JIT-compiles kernels at runtime.
- **First run of each new conv shape stalls** (seconds to minutes) while compiling.
- Kernels are **untuned**, so CNN throughput is below what the hardware could do.
- GEMM-bound work (transformers, LLMs, linear layers) is **unaffected** — that's rocBLAS/hipBLASLt, which are fully tuned.

Mitigation: warm the cache once and keep it. `MIOPEN_USER_DB_PATH` / `MIOPEN_FIND_MODE=FAST`
(see [Environment](#environment-variables)). **Prefer transformer workloads over CNNs on this machine.**

### AMD's official position

- AMD's Radeon compatibility matrix says "Ryzen APUs (AI Max 300 Series, select AI 400 Series &
  **select** AI 300 Series)" — it does **not** enumerate gfx1150.
- [ROCm issue #5108](https://github.com/ROCm/ROCm/issues/5108) ("Linux AMD Ryzen AI 9 HX 370 w/
  Radeon 890M gfx1150") is still open, labelled *Feature Request / Under Investigation*.
- AMD's TheRock nightly index has a **gfx1150 ROCm SDK but no torch wheel**:

  | Index | torch wheels? |
  |---|---|
  | `rocm.nightlies.amd.com/v2/gfx1151/` | ✅ torch, torchvision, torchaudio, triton, jax |
  | `rocm.nightlies.amd.com/v2/gfx110X-dgpu/` | ✅ torch, torchvision, torchaudio |
  | `rocm.nightlies.amd.com/v2/gfx1150/` | ❌ **only `rocm-sdk-libraries-gfx1150`** |

**Read this as: officially "unsupported", practically built and shipped.** The kernels are in the
box; AMD just won't put its name behind them. Expect to self-diagnose issues rather than get
support, and pin versions once a combination works.

---

## Option 1 — Docker (recommended)

Docker is already installed and the user is in the `docker` group. This is the recommended path:
it isolates ~20 GB of ROCm from the host and leaves Omarchy's rolling packages alone.

### Does the container's base distro (Ubuntu / Debian) matter?

**No — not for GPU access.** This is the key thing to understand:

- The **kernel driver** (`amdgpu` + `amdkfd`) lives on the **host**. Kernel 7.1.8 here.
- The container ships **only ROCm userspace** — HIP runtime, rocBLAS, hipBLASLt, MIOpen.
- The two talk through `/dev/kfd` and `/dev/dri`, which you bind in with `--device`.

So an **Ubuntu 24.04 container runs perfectly on this Arch host.** There is no
"driver installed in the container" and no host/container kernel-version match required.

What *does* matter:

| Concern | Status here |
|---|---|
| Host kernel must be ≥ ROCm userspace's KFD ABI | Kernel 7.1.8 is far newer than ROCm 7.2 needs — fine |
| Container `render`/`video` GID must match host | **Irrelevant** — `/dev/kfd` is `0666` |
| `--device=/dev/kfd --device=/dev/dri` must be passed | Required |
| `--ipc=host` (or large `--shm-size`) | Needed for DataLoader workers |

Ubuntu is in fact the *better* base: AMD's apt repo (`repo.radeon.com/rocm/apt/latest/dists/`)
publishes only **`jammy` (22.04)** and **`noble` (24.04)**. Debian has a separate, less-maintained
tree at `repo.radeon.com/rocm/apt/debian/`. **Prefer Ubuntu 24.04 for a container base; use Debian
only if you have an unrelated reason to.**

### 1a. Recommended: Ubuntu base + the verified wheel

The `rocm/pytorch` images do not expose `PYTORCH_ROCM_ARCH` in their config, so their gfx1150
coverage is unconfirmed. The pip wheel's coverage **is** confirmed (191 kernels, above). So the
highest-confidence container is a plain ROCm runtime base with the known-good wheel installed:

```dockerfile
# Dockerfile.rocm
FROM rocm/dev-ubuntu-24.04:7.2.4-complete

RUN apt-get update && apt-get install -y python3.12 python3.12-venv python3-pip \
 && rm -rf /var/lib/apt/lists/*

RUN python3.12 -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH

# gfx1150 kernels verified present in this index
RUN pip install --index-url https://download.pytorch.org/whl/rocm7.2 \
        torch torchvision torchaudio

# Persist MIOpen's JIT kernel cache so conv compiles happen once, not every run
ENV MIOPEN_USER_DB_PATH=/cache/miopen \
    MIOPEN_CUSTOM_CACHE_DIR=/cache/miopen \
    PYTORCH_HIP_ALLOC_CONF=expandable_segments:True
WORKDIR /work
```

```bash
docker build -f Dockerfile.rocm -t torch-rocm .
```

### 1b. Quicker: AMD's prebuilt image

```bash
docker pull rocm/pytorch:rocm7.2.4_ubuntu24.04_py3.12_pytorch_release_2.10.0   # 10.4 GB
```

Available tags (verified on Docker Hub, newest first):

| Tag | Size |
|---|---|
| `rocm7.14_ubuntu26.04_py3.14_pytorch_release_2.12.0` | 19.4 GB |
| `rocm7.14_ubuntu24.04_py3.12_pytorch_release_2.12.0` | 19.4 GB |
| `rocm7.2.4_ubuntu24.04_py3.12_pytorch_release_2.10.0` | 10.4 GB |
| `rocm7.2.4_ubuntu22.04_py3.10_pytorch_release_2.10.0` | 10.2 GB |

Verify gfx1150 inside before trusting it:

```bash
ls /opt/rocm/lib/rocblas/library/ | grep -c gfx1150   # want a non-zero count
```

If that returns 0, fall back to 1a.

### Run command (either image)

```bash
docker run -it --rm \
  --device=/dev/kfd --device=/dev/dri \
  --ipc=host --shm-size=8g \
  --security-opt seccomp=unconfined \
  -v "$HOME/Work:/work" -w /work \
  -v "$HOME/.cache/miopen:/cache/miopen" \
  torch-rocm
```

`--group-add video` is commonly cited but is unnecessary here given `0666` on `/dev/kfd`. Harmless to include.

### The MIOpen cache mount — two caveats

Two facts about `-v "$HOME/.cache/miopen:/cache/miopen"`, both confirmed against MIOpen source
(`src/binary_cache.cpp`, `CMakeLists.txt`):

**1. The kernel cache is versioned — a ROCm upgrade silently invalidates it.**

`binary_cache.cpp` appends a version subdirectory to whatever you point it at:

```cpp
const std::string cache_dir = !custom.empty() ? custom : MIOPEN_CACHE_DIR;
const std::string version   = MAJOR + "." + MINOR + "." + PATCH + "." + TWEAK;
p = miopen::ExpandUser(cache_dir) / version;
```

So the real path is `/cache/miopen/7.2.4.0/`, not `/cache/miopen/`. Bumping the image to a
different ROCm release starts a **fresh, empty** cache dir — you re-pay the full JIT compile cost
on the next run, and the old directory is orphaned rather than cleaned. This is expected behaviour,
not a fault, but budget for a slow first run after any image bump and prune stale version
directories occasionally:

```bash
du -sh ~/.cache/miopen/*        # one dir per ROCm version ever run
```

**2. The container runs as root, so the cache is root-owned on your host.**

```
$ ls -l ~/.cache/miopen
drwxr-xr-x root root  7.2.4.0/
```

Harmless at runtime, but clearing it then needs `sudo`. To keep your own ownership, create the
directory first and run as yourself:

```bash
mkdir -p ~/.cache/miopen
docker run ... --user "$(id -u):$(id -g)" -v "$HOME/.cache/miopen:/cache/miopen" ...
```

If you don't pre-create it, the Docker daemon creates the host path as root before the container
starts, and `--user` then leaves MIOpen unable to write to it.

> With `--user`, `$HOME` inside the container is often unwritable. That is precisely why both
> `MIOPEN_USER_DB_PATH` and `MIOPEN_CUSTOM_CACHE_DIR` are set to an explicit `/cache/miopen` in the
> Dockerfile instead of relying on the defaults.

Note the upstream defaults are two *different* directories — kernel cache in `~/.cache/miopen/`,
user perf db in `~/.config/miopen/`. Collapsing both onto one mount is deliberate and safe; they
use distinct filenames (`*.ukdb` / `miopen.udb` vs compiled `.hsaco` objects).

> **Disk:** images are 10–20 GB and land in `/var/lib/docker`. You have 1.7 TB free — fine.

---

## Option 2 — Native Arch packages

Simplest if you don't mind a system-wide install. Arch `extra` has PyTorch 2.13.0 built against
ROCm 7.2.4 **and Python 3.14**, so the host interpreter works as-is:

```bash
sudo pacman -S python-pytorch-opt-rocm python-torchvision rocm-smi-lib
```

- `-opt-` = AVX2-optimized CPU path; worth taking on Zen 5.
- Pulls `rocm-hip-sdk`, `hipblaslt`, `miopen-hip`, `python-triton`, `python-aotriton`.
- **~30 GB installed.**

Trade-off: Omarchy rolls forward, so a `pacman -Syu` can move ROCm and PyTorch under you. Docker
avoids that.

---

## Option 3 — Native venv with upstream wheels

Best when you want per-project pinning without Docker.

**Python 3.14 is supported** — the ROCm index publishes `cp310` through `cp315`, including
`cp314` and free-threaded `cp314t`, for `torch`, `torchvision`, `torchaudio`, and
`pytorch-triton-rocm`. No need to install an older interpreter.

```bash
sudo pacman -S uv
uv venv --python 3.12          # 3.14 also works; 3.12 is the best-tested
uv pip install --index-url https://download.pytorch.org/whl/rocm7.2 \
      torch torchvision torchaudio
```

These wheels bundle their own ROCm runtime (~6 GB per wheel), so no host ROCm install is needed —
but the cost is paid per venv.

---

## Option 4 — CPU-only baseline

Worth keeping. Zen 5 has AVX-512 with `VNNI` and `BF16`, and the iGPU shares the same LPDDR5x
bandwidth as the CPU — so for small models the GPU win is modest.

```bash
sudo pacman -S python-pytorch-opt     # ~1.5 GB, no ROCm
```

---

## Environment variables

```bash
# Fragmentation control on unified/GTT memory — recommended, always
export PYTORCH_HIP_ALLOC_CONF=expandable_segments:True

# Persist MIOpen's JIT-compiled conv kernels across runs (mitigates the gfx1150 MIOpen gap)
export MIOPEN_USER_DB_PATH="$HOME/.cache/miopen"
export MIOPEN_CUSTOM_CACHE_DIR="$HOME/.cache/miopen"
export MIOPEN_FIND_MODE=FAST        # skip exhaustive autotune; big first-run win, untuned anyway
# NOTE: the kernel cache lands in $MIOPEN_CUSTOM_CACHE_DIR/<rocm-version>/ , so upgrading
#       ROCm starts an empty cache and the first conv run is slow again.

# Lower idle power on an APU
export GPU_MAX_HW_QUEUES=1
```

### On `HSA_OVERRIDE_GFX_VERSION`

Most guides tell you to set `HSA_OVERRIDE_GFX_VERSION=11.0.0` for the 890M. **Do not set it by
default here.** That flag makes the runtime load **gfx1100** kernels on RDNA 3.5 hardware. It was
necessary when gfx1150 kernels didn't exist — but as verified above, they now ship in both the
upstream wheel and Arch's ROCm 7.2.4. Overriding means running mistuned kernels for a different
architecture.

Use it only as a **fallback** if you hit `invalid device function` or `no kernel image is available`:

```bash
export HSA_OVERRIDE_GFX_VERSION=11.0.0
```

---

## Memory

VRAM carve-out is 512 MB; the GPU reaches system RAM through GTT (31 GB today). Most PyTorch work
is fine with this, but some frameworks read the VRAM figure and refuse to start.

Two levers, both optional:

1. **BIOS** → raise *UMA Frame Buffer Size*. Framework 13 exposes this. Increases the dedicated
   carve-out that tools report.
2. **Kernel param** → give the GPU more addressable system RAM:
   ```
   amdgpu.gttsize=49152        # MB; via your bootloader's kernel cmdline
   ```

Check current values:

```bash
cat /sys/class/drm/card1/device/mem_info_vram_total   # dedicated carve-out
cat /sys/class/drm/card1/device/mem_info_gtt_total    # GPU-addressable system RAM
```

---

## Verification

```bash
rocminfo | grep -E 'Name:|gfx'          # expect gfx1150
rocm-smi

python - <<'PY'
import torch
print("torch      :", torch.__version__)
print("hip        :", torch.version.hip)
print("available  :", torch.cuda.is_available())
print("device     :", torch.cuda.get_device_name(0))
print("capability :", torch.cuda.get_device_properties(0))

a = torch.randn(4096, 4096, device="cuda")
b = torch.randn(4096, 4096, device="cuda")
c = a @ b
torch.cuda.synchronize()
print("matmul ok  :", c.shape, float(c.sum()))

# exercises aotriton gfx115x flash-attention path
q = torch.randn(2, 8, 1024, 64, device="cuda", dtype=torch.float16)
o = torch.nn.functional.scaled_dot_product_attention(q, q, q)
torch.cuda.synchronize()
print("sdpa ok    :", o.shape)
PY
```

Expected: `available: True`, device name reporting the 890M / gfx1150.

**Benchmark GEMM vs conv separately** — given the MIOpen gap, they will not scale alike:

```bash
python -c "
import torch, time
for shape in [(4096,4096)]:
    a=torch.randn(*shape,device='cuda',dtype=torch.float16)
    for _ in range(3): a@a
    torch.cuda.synchronize(); t=time.time()
    for _ in range(20): a@a
    torch.cuda.synchronize()
    n=2*shape[0]**3*20
    print(f'{shape}: {n/(time.time()-t)/1e12:.2f} TFLOP/s fp16')
"
```

---

## The NPU (XDNA2) — not usable from PyTorch

The NPU is live on this machine (`amdxdna` loaded, `/dev/accel/accel0` present), but:

- **There is no `torch.device` for XDNA.** ROCm does not target it; PyTorch cannot dispatch to it.
- Reaching it requires ONNX Runtime with the Vitis AI EP, or AMD's low-level IRON/Peano stack.
- Linux support is preview-grade; the tooling is Windows-first.
- The workflow is export-to-ONNX-then-quantize — an **inference** accelerator, not a training target.

Treat it as out of scope for PyTorch. Revisit only for deployment-time INT8 inference.

---

## Recommendation

1. **Start with Option 1a** — Ubuntu 24.04 ROCm base + the range-verified ROCm 7.2 wheel. Highest
   confidence, zero host contamination, immune to `pacman -Syu`.
2. Run the verification script. Confirm `gfx1150`, not a gfx1100 override.
3. **Do not set `HSA_OVERRIDE_GFX_VERSION` unless something actually fails.**
4. Bind-mount the MIOpen cache from day one if you touch CNNs — `mkdir -p ~/.cache/miopen`
   first, and remember it resets on every ROCm version bump.
5. Pin your working image digest once it's green — this configuration is unsupported by AMD, so
   reproducibility is on you.

---

## Sources

- [ROCm issue #5108 — Ryzen AI 9 HX 370 w/ Radeon 890M gfx1150](https://github.com/ROCm/ROCm/issues/5108)
- [ROCm Device Support Wishlist (discussion #4276)](https://github.com/ROCm/ROCm/discussions/4276)
- [AMD Radeon native Linux compatibility matrix](https://rocm.docs.amd.com/projects/radeon/en/latest/docs/compatibility/native_linux/native_linux_compatibility.html)
- [ROCm compatibility matrix (7.12 preview)](https://rocm.docs.amd.com/en/7.12.0-preview/compatibility/compatibility-matrix.html)
- [llm-tracker.info — AMD GPUs](https://llm-tracker.info/howto/AMD-GPUs)
- [Framework Community — ROCm on Ryzen AI 300 Series](https://community.frame.work/t/amd-rocm-does-not-support-the-amd-ryzen-ai-300-series-gpus/68767)
- [PyTorch ROCm 7.2 wheel index](https://download.pytorch.org/whl/rocm7.2/)
- [AMD TheRock nightly wheel index](https://rocm.nightlies.amd.com/v2/)
- Local inspection: `extra.files` (Arch `extra`, ROCm 7.2.4), `rocm/pytorch` Docker Hub tag list,
  HTTP range read of `torch-2.13.0+rocm7.2-cp312` wheel central directory, `/sys/devices/virtual/kfd`.

*Compiled 2026-08-22. No changes were made to this system; all findings are from read-only inspection.*
