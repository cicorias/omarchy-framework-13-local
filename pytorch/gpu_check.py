#!/usr/bin/env python3
"""Check that PyTorch is using the ROCm GPU, then compare GPU vs CPU speed.

Run inside the torch-rocm container or a ROCm venv (see ../rocm.md):
    python pytorch/gpu_check.py
Exit code 0 = GPU works and results match the CPU; 1 = no GPU or wrong results.
"""
import copy
import os
import sys
import time

import torch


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
    print(f"torch {torch.__version__}  hip {torch.version.hip}  cpu threads {torch.get_num_threads()}")
    if os.environ.get("HSA_OVERRIDE_GFX_VERSION"):
        print(f"warning: HSA_OVERRIDE_GFX_VERSION={os.environ['HSA_OVERRIDE_GFX_VERSION']} is set")

    # 1. Validate: is there a GPU, and does it compute the same answer as the CPU?
    if not torch.cuda.is_available():
        print("FAIL: no GPU visible to PyTorch (torch.cuda.is_available() is False)")
        return 1
    props = torch.cuda.get_device_properties(0)
    print(f"GPU: {props.name}  arch {getattr(props, 'gcnArchName', '?')}  "
          f"memory {props.total_memory / 2**30:.1f} GiB")

    a = torch.randn(1024, 1024)
    b = torch.randn(1024, 1024)
    gpu_result = (a.cuda() @ b.cuda())
    if gpu_result.device.type != "cuda":
        print("FAIL: result did not stay on the GPU")
        return 1
    if not torch.allclose(gpu_result.cpu(), a @ b, rtol=1e-3, atol=1e-2):
        print("FAIL: GPU matmul result differs from CPU")
        return 1
    print("PASS: matmul ran on the GPU and matches the CPU result\n")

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
        ("matmul 4096 fp32", lambda: x_cpu @ y_cpu, lambda: x_gpu @ y_gpu, flops),
        ("matmul 4096 fp16 (GPU only)", None, lambda: x_h @ y_h, flops),
        ("conv2d 3x3 64ch fp32", lambda: conv_cpu(img_cpu), lambda: conv_gpu(img_gpu), None),
    ]
    print(f"{'test':30} {'CPU':>12} {'GPU':>12} {'speed-up':>9}")
    with torch.no_grad():
        for name, cpu_fn, gpu_fn, work in tests:
            t_gpu = bench(gpu_fn, "cuda", 20)
            t_cpu = bench(cpu_fn, "cpu", 5) if cpu_fn else None

            def fmt(t):
                if t is None:
                    return "-"
                return f"{work / t / 1e12:.2f} TFLOP/s" if work else f"{t * 1000:.1f} ms"

            ratio = f"{t_cpu / t_gpu:.1f}x" if t_cpu else "-"
            print(f"{name:30} {fmt(t_cpu):>12} {fmt(t_gpu):>12} {ratio:>9}")

    print("\nNote: the first conv run may pause while MIOpen compiles kernels; run twice for steady numbers.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
