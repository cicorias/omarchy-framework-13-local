#!/usr/bin/env python3
"""Check that PyTorch is using the ROCm GPU, then compare GPU vs CPU speed.

Run from this folder (see ../rocm.md):
    uv run python gpu_check.py
Exit code 0 = GPU works and results match the CPU; 1 = no GPU or wrong results.
"""
import copy
import os
import sys
import time

# MIOpen warns that there is no tuning file for the 890M; harmless, and it would print mid-table.
# Must be set before torch loads MIOpen. 3 = errors only.
os.environ.setdefault("MIOPEN_LOG_LEVEL", "3")

import torch  # noqa: E402


def bench(fn, device, repeats):
    """Average seconds per call, after warm-up."""
    for _ in range(3):
        fn()
    if device == "cuda":
        torch.cuda.synchronize()
    start = time.perf_counter()
    for _ in range(repeats):
        fn()
    if device == "cuda":
        torch.cuda.synchronize()
    return (time.perf_counter() - start) / repeats


def main():
    print(f"torch    {torch.__version__}   (HIP {torch.version.hip})")
    if os.environ.get("HSA_OVERRIDE_GFX_VERSION"):
        print(f"warning  HSA_OVERRIDE_GFX_VERSION={os.environ['HSA_OVERRIDE_GFX_VERSION']} is set")

    # 1. Validate: is there a GPU, and does it compute the same answer as the CPU?
    if not torch.cuda.is_available():
        print("FAIL     no GPU visible to PyTorch (torch.cuda.is_available() is False)")
        return 1
    props = torch.cuda.get_device_properties(0)
    print(f"GPU      {props.name}   (arch {getattr(props, 'gcnArchName', '?')}, "
          f"{props.total_memory / 2**30:.1f} GiB usable)")
    print(f"CPU      {torch.get_num_threads()} threads")

    a = torch.randn(1024, 1024)
    b = torch.randn(1024, 1024)
    gpu_result = a.cuda() @ b.cuda()
    if gpu_result.device.type != "cuda" or not torch.allclose(gpu_result.cpu(), a @ b, rtol=1e-3, atol=1e-2):
        print("FAIL     GPU matmul did not run on the GPU or differs from the CPU result")
        return 1
    print("PASS     matmul ran on the GPU and matches the CPU result")

    # 2. Benchmark: same work on CPU and GPU.
    n = 4096
    flops = 2 * n**3
    x_cpu, y_cpu = torch.randn(n, n), torch.randn(n, n)
    x_gpu, y_gpu = x_cpu.cuda(), y_cpu.cuda()
    x_h, y_h = x_gpu.half(), y_gpu.half()
    img_cpu = torch.randn(8, 64, 128, 128)
    conv_cpu = torch.nn.Conv2d(64, 64, 3, padding=1)
    # .cuda() moves a module in place, so copy it first or the CPU test would run on the GPU too
    img_gpu, conv_gpu = img_cpu.cuda(), copy.deepcopy(conv_cpu).cuda()

    tests = [
        # name, cpu fn, gpu fn, flops per call (None = report time instead)
        ("matmul 4096 fp32", lambda: x_cpu @ y_cpu, lambda: x_gpu @ y_gpu, flops),
        ("matmul 4096 fp16", None, lambda: x_h @ y_h, flops),
        ("conv2d 3x3 64ch fp32", lambda: conv_cpu(img_cpu), lambda: conv_gpu(img_gpu), None),
    ]

    def fmt(t, work):
        if t is None:
            return "n/a"
        return f"{work / t / 1e12:.2f} TFLOP/s" if work else f"{t * 1000:.1f} ms"

    row = "{:<22}  {:>14}  {:>14}  {:>10}"
    print()
    print(row.format("test", "CPU", "GPU", "GPU vs CPU"))
    print(row.format("-" * 22, "-" * 14, "-" * 14, "-" * 10))
    with torch.no_grad():
        for name, cpu_fn, gpu_fn, work in tests:
            t_gpu = bench(gpu_fn, "cuda", 20)
            t_cpu = bench(cpu_fn, "cpu", 5) if cpu_fn else None
            ratio = f"{t_cpu / t_gpu:.1f}x faster" if t_cpu else ""
            print(row.format(name, fmt(t_cpu, work), fmt(t_gpu, work), ratio))
    print("\nTFLOP/s: higher is better.  ms: lower is better.  fp16 has no CPU run (CPUs are slow at fp16).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
