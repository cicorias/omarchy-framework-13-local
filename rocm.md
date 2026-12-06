# PyTorch on ROCm — Framework 13, Ryzen AI 9 HX 370 / Radeon 890M

Target machine: Framework Laptop 13 (AMD Ryzen AI 300 Series), Omarchy 4.6 (Arch), kernel 7.3.6.

**Bottom line: real GPU acceleration works, and it is now officially supported.** `gfx1150` is listed
in AMD's ROCm 10.2 compatibility matrix, and the official PyTorch ROCm wheels pull in a dedicated
`rocm-sdk-device-gfx1150` kernel package. You don't need the `HSA_OVERRIDE` hack. Evidence is in
[Compatibility](#compatibility-what-was-actually-verified).

> **Revision 2026-12-05.** First compiled 2026-08-22 (ROCm 7.2.4, torch 2.13, Omarchy 4.0). Re-verified
> against ROCm 10.2.0, torch 2.15.0, Arch `extra` and Docker Hub. Since August:
> - the wheels no longer bundle ROCm: they depend on AMD's `rocm` packages on PyPI
> - Omarchy 4.6 raised GPU-addressable memory from 31 GB to 54 GiB
> - MIOpen now ships gfx1150 kernels
> - AMD supports gfx1150 officially, on Ubuntu only

---

## Hardware inventory (verified on this box)

| Item | Value | How verified |
|---|---|---|
| CPU | Ryzen AI 9 HX 370, Zen 5, 12C/24T | `/proc/cpuinfo` |
| CPU ISA | AVX-512 incl. `avx512_bf16`, `avx512_vnni` | `/proc/cpuinfo` flags |
| iGPU | Radeon 890M, RDNA 3.5 | `lspci` `1002:150e` |
| **ROCm target** | **`gfx1150`** | `rocminfo` → `gfx1150`, "AMD Radeon 890M Graphics" (2026-12-05) |
| Compute device | `/dev/kfd`, `/dev/dri/renderD128` | both present, `/dev/kfd` mode **`0666`** |
| VRAM carve-out | 512 MB | `mem_info_vram_total` |
| GTT (GPU-addressable RAM) | **54 GiB** (all RAM but 8 GiB) | `mem_info_gtt_total` = 58063142912; kernel cmdline `ttm.pages_limit=14175572`, set by Omarchy 4.6 |
| System RAM | 62 GiB | `free` |
| NPU | XDNA2, `amdxdna` loaded, `/dev/accel/accel0` | `lsmod`, `ls /dev/accel` |
| Host Python | 3.14.10 | `python3 -V` |
| `uv` | already installed (through mise) | `which uv` |
| Host ROCm tools | `rocminfo`, `amdsmi`, `rocm-smi-lib`, `rocm-core` 10.2 | Omarchy installs them (`install/hardware/amd/rocm.sh`) so btop can read the GPU. **No HIP runtime, no PyTorch.** |

Two things above matter more than they look:

- **`/dev/kfd` is `0666`.** In the usual failure for an Ubuntu container on an Arch host, the
  container's `render` group GID doesn't match the host's. **That can't happen here**, because
  permissions are open regardless of GID.
- **VRAM is only 512 MB; the GPU reaches the other 54 GiB through GTT.** Some tools report only the
  512 MB carve-out and refuse to run. See [Memory](#memory).

---

## Compatibility: what was actually verified

These findings come from reading the published files directly rather than trusting docs (2026-12-05).

### AMD's official position — **supported (Ubuntu / Windows only)**

- The ROCm 10.2.0 compatibility matrix (released 2026-11-18) lists **gfx1150 (Strix Point: Ryzen AI 9 HX 370,
  Radeon 890M/880M)** under Ryzen APUs, with no preview or experimental label.
- The supported OSes for Ryzen are **Ubuntu 26.04.1 (GA kernel 7.0), Ubuntu 24.04.5 (HWE 7.0), and Windows 11 25H2**.
  Arch isn't listed. Ryzen chips use the graphics driver built into the kernel (no DKMS).
- [ROCm issue #5108](https://github.com/ROCm/ROCm/issues/5108) (HX 370 / gfx1150) is now **closed**.
- What this means in practice: the **userspace** (libraries) is supported. Arch is "unsupported" only
  because AMD doesn't test it. The kernel driver on this machine (7.3.6) is newer than the 7.0 AMD qualifies.

### Official PyTorch wheel — **gfx1150 kernels come in a separate AMD package**

The newest ROCm build on `download.pytorch.org` is **`torch-2.15.0+rocm10.0`**. The `rocm10.1`
index exists but has no torch builds yet, and there is no `rocm10.2` index.

**The wheel changed shape since August.** It is now 1.74 GB, down from 6.2 GB, and contains **no** per-GPU
kernels. Its metadata (read from the wheel by HTTP range request) says:

```
Requires-Dist: rocm[device-all,libraries]==10.0.*
Requires-Dist: triton-rocm~=3.9.0
```

So pip also installs AMD's ROCm SDK wheels (served from `stable.repo.amd.com` through the same index).
`device-all` includes **`rocm-sdk-device-gfx1150==10.0.0`**, which contains:

| Library | gfx1150 files |
|---|---|
| rocBLAS | 150 |
| hipBLASLt | 100 |
| MIOpen CK grouped conv | `libMIOpenCKGroupedConv_gfx1150.so` |

Companion wheels on the same index: `torchvision 0.29.2+rocm10.0` (requires `torch>=2.14.0`, so
it's compatible) and `torchaudio 2.11.1+rocm10.0`. Torch has wheels for cp312 and cp314.

### AMD's own wheel index — **ROCm 10.2 builds, gfx1150-only install (recommended)**

`https://stable.repo.amd.com/rocm/whl-next/` carries **`torch 2.15.0+rocm10.2.0`** (newer ROCm than
pytorch.org's `rocm10.0`), plus `torchvision 0.29.2+rocm10.2.0` and `torchaudio 2.11.1+rocm10.2.0`.
The `[device-gfx1150]` extra pulls **only this GPU's kernels** (`amd-torch-device-gfx1150`,
`amd-torch-device-gfx115x`, `rocm-sdk-device-gfx1150`) instead of every target. Verified working on this
machine on 2026-12-05 (see [Measured results](#measured-results-2026-12-05)).

```bash
uv pip install --index-url https://stable.repo.amd.com/rocm/whl-next/ \
    "torch[device-gfx1150]==2.15.0+rocm10.2.0" \
    "torchvision[device-gfx1150]==0.29.2+rocm10.2.0" \
    "torchaudio==2.11.1+rocm10.2.0"
```

The project form of this is [`pytorch/pyproject.toml`](pytorch/pyproject.toml): `cd pytorch && uv sync`.

### Arch `extra` (ROCm 10.2) — **gfx1150 present**

These figures come from the archlinux.org package and file listings:

| Package | Version | gfx1150? |
|---|---|---|
| `python-pytorch-opt-rocm` | 2.15.0-2 | built against the packages below |
| `rocblas` | 10.2-2 | ✅ 150 files |
| `hipblaslt` | 10.2-2 | ✅ 101 files |
| **`miopen-hip`** | 10.2-1 | ✅ **now present**: `libMIOpenCKGroupedConv_gfx1150.so` (was absent in 7.2.4) |
| `python-aotriton` | 0.15b-2 | covers `gfx115x` |

### The MIOpen gap — narrowed, not closed

In August, MIOpen had **no** gfx1150 kernels, so every convolution was compiled on the fly. ROCm 10.x
ships precompiled CK grouped-conv kernels for gfx1150, which is a real improvement. **But the
tuned performance databases** (`share/miopen/db/*.db.txt`, `*.HIP.fdb.txt`) exist only for a 40-CU
gfx1151 (Strix Halo, `gfx115128`), **not for the 890M**. So:

- Convolutions work and should start faster than before.
- Convolution shapes without a precompiled kernel still compile on first use, and tuning is generic.
- GEMM-bound work (transformers, LLMs, linear layers) is **unaffected**. That runs on rocBLAS and hipBLASLt.

The mitigation is unchanged: keep the MIOpen cache (see [Environment](#environment-variables)).
Transformer workloads are still the better fit than CNNs.

### AMD TheRock nightlies

`rocm.nightlies.amd.com/v2/gfx1150/` still has **no torch wheel**, only the `rocm-sdk-*` packages.
That no longer matters: the official PyTorch index now uses the same `rocm-sdk-device-gfx1150` package.

---

## Option 1 — Docker (recommended)

Docker is installed and the user is in the `docker` group. Docker keeps ROCm off the host and
leaves Omarchy's rolling packages alone. Record every image you pull in
[`llm/HOST-CHANGES.md`](llm/HOST-CHANGES.md); images land in `/var/lib/docker`.

### Does the container's base distro matter?

**No, not for GPU access.** The kernel driver (`amdgpu` + `amdkfd`) runs on the **host**. The
container holds only ROCm userspace and talks to the driver through `/dev/kfd` and `/dev/dri`. An Ubuntu
container runs fine on this Arch host.

| Concern | Status here |
|---|---|
| Host kernel ≥ what ROCm userspace needs | 7.3.6 vs 7.0 qualified — fine |
| Container `render`/`video` GID must match host | **Irrelevant**, since `/dev/kfd` is `0666` |
| `--device=/dev/kfd --device=/dev/dri` | Required |
| `--ipc=host` (or large `--shm-size`) | Needed for DataLoader workers |

### 1a. Recommended: the verified wheel in a plain Ubuntu image

The wheels now bring their own ROCm userspace (the `rocm-sdk-*` packages), so the base image doesn't
need ROCm. A plain Ubuntu base keeps the image smaller, and the gfx1150 coverage is the one verified above.

```dockerfile
# Dockerfile.rocm
FROM ubuntu:24.04

RUN apt-get update && apt-get install -y --no-install-recommends python3.12 python3.12-venv ca-certificates \
 && rm -rf /var/lib/apt/lists/*

RUN python3.12 -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH

# torch 2.15.0+rocm10.0 → pulls rocm[device-all,libraries]==10.0.* incl. rocm-sdk-device-gfx1150
RUN pip install --index-url https://download.pytorch.org/whl/rocm10.0 \
        torch torchvision torchaudio

# Persist MIOpen's kernel cache so conv compiles happen once, not every run
ENV MIOPEN_USER_DB_PATH=/cache/miopen \
    MIOPEN_CUSTOM_CACHE_DIR=/cache/miopen \
    PYTORCH_HIP_ALLOC_CONF=expandable_segments:True
WORKDIR /work
```

```bash
docker build -f Dockerfile.rocm -t torch-rocm .
```

`device-all` installs kernel packages for every GPU target, not just gfx1150. That costs disk space,
but trimming it means fighting pip's dependency resolution, which isn't worth it.

### 1b. Quicker: AMD's prebuilt image (ROCm 10.2)

```bash
docker pull rocm/pytorch:rocm10.2.0_ubuntu24.04_py3.12_pytorch_release_2.15.0   # 12.5 GB
```

Current tags (Docker Hub, 2026-11-18):

| Tag | Size |
|---|---|
| `rocm10.2.0_ubuntu26.04_py3.14_pytorch_release_2.15.0` | 12.6 GB |
| `rocm10.2.0_ubuntu24.04_py3.12_pytorch_release_2.15.0` (= `latest`) | 12.5 GB |
| `rocm10.2.0_ubuntu24.04_py3.12_pytorch_release_2.14.0` | 12.4 GB |
| `rocm10.1.0_ubuntu24.04_py3.12_pytorch_release_2.14.0` | 11.7 GB |

Its gfx1150 coverage is **not yet verified**; I didn't pull it. Check inside before relying on it:

```bash
find / -name '*gfx1150*' -path '*rocblas*' 2>/dev/null | wc -l   # want a non-zero count
```

If it returns 0, use 1a. (The ROCm base images moved to `rocm/dev-ubuntu-24.04:10.2.0-full`; the
`-complete` tag suffix stopped at 7.2.4.)

### Run command (either image)

```bash
mkdir -p ~/.cache/miopen
docker run -it --rm \
  --device=/dev/kfd --device=/dev/dri \
  --ipc=host --shm-size=8g \
  --user "$(id -u):$(id -g)" \
  -v "$HOME/Work:/work" -w /work \
  -v "$HOME/.cache/miopen:/cache/miopen" \
  torch-rocm
```

- `--group-add video` is often recommended, but it's unnecessary here given `0666` on `/dev/kfd`.
- The earlier llama.cpp ROCm container needed `--security-opt seccomp=unconfined`. Try PyTorch without it
  first, and add it only if HIP fails to initialise.

### The MIOpen cache mount — two caveats

These were confirmed in August against MIOpen source (`src/binary_cache.cpp`) and still apply.

**1. The cache is versioned, so a ROCm upgrade silently starts a fresh one.** MIOpen appends
`<major>.<minor>.<patch>.<tweak>` to the cache dir. The real path is `/cache/miopen/10.0.0.0/` for the
1a wheel and `10.2.0.0/` for the 1b image. Bumping versions re-pays the compile cost and orphans
the old directory:

```bash
du -sh ~/.cache/miopen/*        # one dir per ROCm version ever run; prune old ones
```

**2. Run as yourself, or the cache becomes root-owned.** Pre-create `~/.cache/miopen` (as shown
above). Otherwise Docker creates it as root, and `--user` then can't write to it. Both MIOpen
variables point at `/cache/miopen` because `$HOME` inside a `--user` container is often unwritable.
Pointing the kernel cache and the user perf db at the same directory is safe, because their filenames don't collide.

---

## Option 2 — Native Arch packages

This is the simplest route, but it's a **system-wide install**, so it needs approval under the
host-unchanged rule. Record it in the ledger. Arch `extra` has PyTorch 2.15.0 on ROCm 10.2 for **Python 3.14**:

```bash
sudo pacman -S python-pytorch-opt-rocm python-torchvision
```

- `-opt-` means the AVX2-optimized CPU path; worth taking on Zen 5.
- It pulls in the ROCm HIP stack, `rocblas` (1.1 GiB), `hipblaslt` (2.9 GiB), `miopen-hip` (8.3 GiB),
  `python-aotriton`, and more. **Expect roughly 20–30 GB.**
- Trade-off: Omarchy rolls forward, so `omarchy update` / `pacman -Syu` can move ROCm and PyTorch under you.

---

## Option 3 — Native venv with upstream wheels

This is the best choice for per-project pinning without Docker. Nothing system-wide is touched: everything
lives in the project's `.venv`, and `uv` is already installed.

**Use the ready project:** `cd pytorch && uv sync && uv run python gpu_check.py`. Or, with mise
(`mise trust` once), use `mise run sync | check | info | docker:build | docker:check | docker:shell`. The
tasks call `pytorch/run.sh`. mise reads the Python version from `.python-version`, creates and activates
uv's `.venv`, and loads `.env` (template: `.env.example`). `pytorch/Dockerfile` builds the same
locked environment in a container. It pins AMD's ROCm 10.2
wheels with only the gfx1150 kernels (see
[AMD's own wheel index](#amds-own-wheel-index--rocm-102-builds-gfx1150-only-install-recommended)).

To set it up by hand instead:

```bash
uv venv --python 3.12
uv pip install --index-url https://stable.repo.amd.com/rocm/whl-next/ \
    "torch[device-gfx1150]==2.15.0+rocm10.2.0" \
    "torchvision[device-gfx1150]==0.29.2+rocm10.2.0" \
    "torchaudio==2.11.1+rocm10.2.0"
```

The alternative is pytorch.org's `rocm10.0` index (`--index-url https://download.pytorch.org/whl/rocm10.0
torch torchvision torchaudio`). It's an older ROCm and installs kernels for every GPU (`device-all`).

The ROCm userspace comes in as `rocm-sdk-*` wheels, and no host ROCm install is needed.

---

## Option 4 — CPU-only baseline

Worth keeping. Zen 5 has AVX-512 with `VNNI` and `BF16`, and the iGPU shares the same LPDDR5x
bandwidth as the CPU, so for small models the GPU win is modest. You don't need a system package:

```bash
uv pip install --index-url https://download.pytorch.org/whl/cpu torch
```

---

## Environment variables

```bash
# Fragmentation control on unified/GTT memory — recommended, always
export PYTORCH_HIP_ALLOC_CONF=expandable_segments:True

# Persist MIOpen's compiled conv kernels across runs (no tuned perf-db for the 890M)
export MIOPEN_USER_DB_PATH="$HOME/.cache/miopen"
export MIOPEN_CUSTOM_CACHE_DIR="$HOME/.cache/miopen"
export MIOPEN_FIND_MODE=FAST        # skip exhaustive autotune; big first-run win
# NOTE: cache lands in $MIOPEN_CUSTOM_CACHE_DIR/<rocm-version>/ — a ROCm bump starts empty.

# Lower idle power on an APU
export GPU_MAX_HW_QUEUES=1
```

### On `HSA_OVERRIDE_GFX_VERSION`

Many guides still tell you to set `HSA_OVERRIDE_GFX_VERSION=11.0.0` for the 890M. **Don't.** It makes
the runtime load **gfx1100** kernels on RDNA 3.5 hardware. That was necessary when gfx1150 kernels didn't exist.
They now ship in the official wheel's `rocm-sdk-device-gfx1150`, in Arch's ROCm 10.2, and in AMD's
supported-hardware list.

Use it only as a **fallback**, if you hit `invalid device function` or `no kernel image is available`.

---

## Memory

The VRAM carve-out is 512 MB. The GPU reaches system RAM through GTT, which is **54 GiB** since Omarchy 4.6 set
`ttm.pages_limit` to "all but 8 GiB" (up from half, about 31 GB). Most PyTorch work is fine with this.
A model plus activations up to about 40–45 GiB leaves the desktop enough headroom.

- **No kernel parameter is needed any more.** The August advice to add `amdgpu.gttsize` is obsolete:
  Omarchy's `ttm.pages_limit` already sets the ceiling, and `amdgpu.gttsize` is deprecated in favour of it.
- **BIOS → UMA Frame Buffer Size** (Framework 13 exposes it): raise it only if a specific tool reads
  the VRAM figure and refuses to start. A larger carve-out is RAM the CPU loses permanently.

```bash
cat /sys/class/drm/card1/device/mem_info_vram_total   # dedicated carve-out
cat /sys/class/drm/card1/device/mem_info_gtt_total    # GPU-addressable system RAM
```

---

## Verification

**Quickest:** [`pytorch/gpu_check.py`](pytorch/gpu_check.py) checks that the GPU is used and that it gives the
same answer as the CPU, then benchmarks matmul and conv on CPU vs GPU (exit code 1 if no GPU):

```bash
python pytorch/gpu_check.py
```

The manual equivalent:

```bash
rocminfo | grep -E 'Name:|gfx'          # expect gfx1150 (works on the host already)
amd-smi

python - <<'PY'
import torch
print("torch      :", torch.__version__)
print("hip        :", torch.version.hip)
print("available  :", torch.cuda.is_available())
print("device     :", torch.cuda.get_device_name(0))
print("arch       :", torch.cuda.get_device_properties(0).gcnArchName)   # want gfx1150, not gfx1100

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

# exercises MIOpen (conv) — first run may pause to compile
x = torch.randn(8, 64, 128, 128, device="cuda", dtype=torch.float16)
w = torch.nn.Conv2d(64, 64, 3, padding=1).cuda().half()
torch.cuda.synchronize(); y = w(x); torch.cuda.synchronize()
print("conv ok    :", y.shape)
PY
```

Expected output: `available: True` and `arch: gfx1150`.

**Benchmark GEMM and conv separately**, because they won't scale alike:

```bash
python -c "
import torch, time
a=torch.randn(4096,4096,device='cuda',dtype=torch.float16)
for _ in range(3): a@a
torch.cuda.synchronize(); t=time.time()
for _ in range(20): a@a
torch.cuda.synchronize()
print(f'{2*4096**3*20/(time.time()-t)/1e12:.2f} TFLOP/s fp16')
"
```

---

## Measured results (2026-12-05)

`pytorch/gpu_check.py`, torch 2.15.0+rocm10.2.0 from AMD's index, HIP 7.17, Python 3.12:

| Test | CPU (24 threads) | 890M | Speed-up |
|---|---|---|---|
| matmul 4096 fp32 | 0.89–0.94 TFLOP/s | 0.96 TFLOP/s | **~1.0x** |
| matmul 4096 fp16 | – | 9.1–10.2 TFLOP/s | ~10x vs CPU fp32 |
| conv2d 3×3 64ch fp32 | 15.9–17.7 ms | 2.7–2.9 ms | **~6x** |

- **Use fp16/bf16 on this GPU.** fp32 GEMM is no faster than the Zen 5 CPU. That points to untuned fp32
  BLAS kernels for gfx1150 (compare [TheRock #8659](https://github.com/ROCm/TheRock/issues/8659)). The cause
  is not yet investigated.
- `MIOpen: Warning [ParseAndLoadDb] File is unreadable: …gfx1150_8.HIP.fdb.txt` is harmless. There's no
  find-db for the 890M, so MIOpen compiles kernels instead.

## ⚠️ The GPU also runs the desktop

The 890M renders Hyprland. A ROCm compute job runs on the same GPU, and if one GPU kernel runs too long,
Hyprland's frames wait behind it. The kernel then declares a `ring gfx timeout`, resets the GPU, and
**Hyprland aborts, taking the session with it.** This happened on 2026-12-05 during an fp32 test that
switched BLAS backends (`torch.backends.cuda.preferred_blas_library`). It printed
`Attempting to use CK GEMM on an unsupported architecture` just before.

- Save your work before experiments. Ordinary short kernels (like `gpu_check.py`) ran fine repeatedly.
- **Don't switch BLAS backends** (`preferred_blas_library`, `TORCH_BLAS_PREFER_HIPBLASLT`) on this GPU.
- For long jobs, break work into smaller operations. Or run from a TTY with no desktop session.

## The NPU (XDNA2) — not usable from PyTorch

The NPU is live (`amdxdna` loaded, `/dev/accel/accel0`), but **there is no `torch.device` for XDNA**,
and ROCm doesn't target it. Reaching it takes ONNX Runtime with the Vitis AI EP or AMD's IRON/Peano
stack, using an export-to-ONNX-then-quantize workflow. That makes it an inference accelerator, not a training target. Linux
support is preview-grade, so treat it as out of scope for PyTorch.

---

## Recommendation

1. **Start with Option 3 using the ready project** (`cd pytorch && uv sync`). It installs AMD's ROCm 10.2
   wheels with only the gfx1150 kernels, has been verified working on this machine, and doesn't touch the
   host. Use **Option 1a** if you want Docker isolation; AMD's index works there too.
2. Run the verification script and confirm `arch: gfx1150`, not a gfx1100 override.
3. **Don't set `HSA_OVERRIDE_GFX_VERSION` unless something actually fails.**
4. Mount the MIOpen cache from day one if you use CNNs (`mkdir -p ~/.cache/miopen` first).
5. Pin the image digest or the `uv.lock` once it's green. AMD supports the hardware, but not on Arch,
   so reproducibility is on you.
6. When a `rocm10.1` / `rocm10.2` torch build appears on the PyTorch index, re-check that it still depends on
   `rocm-sdk-device-gfx1150` before moving to it.

---

## Sources

- [ROCm 10.2 install — Ryzen](https://rocm.docs.amd.com/en/latest/install/rocm.html?fam=ryzen&w=compute&os=ubuntu&ubuntu-ver=26.04.1&i=runfile&gfx=gfx1151&gpu=amd-ryzen-ai-max-pro-495#install-rocm)
- [ROCm compatibility matrix](https://rocm.docs.amd.com/en/latest/compatibility/compatibility-matrix.html)
- [ROCm 10.2.0 release notes](https://rocm.docs.amd.com/en/latest/about/release-notes.html)
- [ROCm issue #5108 — Ryzen AI 9 HX 370 w/ Radeon 890M gfx1150 (closed)](https://github.com/ROCm/ROCm/issues/5108)
- [ROCm/TheRock #8659 — Strix Point kernel tuning](https://github.com/ROCm/TheRock/issues/8659)
- [PyTorch ROCm 10.0 wheel index](https://download.pytorch.org/whl/rocm10.0/)
- [AMD TheRock nightly index](https://rocm.nightlies.amd.com/v2/)
- [rocm/pytorch tags](https://hub.docker.com/r/rocm/pytorch/tags)
- [Arch `miopen-hip` file list](https://archlinux.org/packages/extra/x86_64/miopen-hip/files/)
- [Omarchy 4.6 release notes](https://omarchy.org/news/2026/12/omarchy-4-6/) (iGPU memory change)
- Local inspection (2026-12-05): `rocminfo`, `/sys/class/drm/card1/device/mem_info_*`, `/proc/cmdline`,
  HTTP range reads of the central directories and `METADATA` of `torch-2.15.0+rocm10.0-cp312`,
  `torchvision-0.29.2+rocm10.0` and `rocm_sdk_device_gfx1150-10.0.0`, the `rocm-10.0.0` sdist's `requires.txt`,
  the archlinux.org package search API, and the Docker Hub tag API.

*Compiled 2026-08-22, revised 2026-12-05. The research was read-only. The PyTorch venv in `pytorch/.venv` was installed by the user; no system packages were changed.*
