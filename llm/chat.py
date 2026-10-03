#!/usr/bin/env python3
"""Minimal OpenAI-compatible smoke test: prints reply, reasoning and speed.

usage: chat.py [--url http://localhost:8080] [--model gemma-4-e4b] [--max 600] "prompt"
Stdlib only, so it runs on the host without installing anything.
"""
import argparse
import json
import time
import urllib.request

p = argparse.ArgumentParser()
p.add_argument("prompt")
p.add_argument("--url", default="http://localhost:8080")
p.add_argument("--model", default="gemma-4-e4b")
p.add_argument("--max", type=int, default=600)
a = p.parse_args()

body = json.dumps({
    "model": a.model,
    "messages": [{"role": "user", "content": a.prompt}],
    "max_tokens": a.max,
}).encode()
req = urllib.request.Request(f"{a.url}/v1/chat/completions", body, {"Content-Type": "application/json"})
t0 = time.time()
with urllib.request.urlopen(req, timeout=600) as r:
    d = json.load(r)
wall = time.time() - t0

choice = d["choices"][0]
msg = choice["message"]
print("finish   :", choice.get("finish_reason"))
print("reasoning:", (msg.get("reasoning_content") or "")[:400].replace("\n", " "))
print("content  :", msg.get("content"))
t = d.get("timings")
if t:  # llama-server
    print(f"speed    : pp {t['prompt_per_second']:.1f} t/s ({t['prompt_n']} tok) | "
          f"tg {t['predicted_per_second']:.1f} t/s ({t['predicted_n']} tok) | wall {wall:.1f}s")
else:  # Ollama /v1 has no timings block
    u = d.get("usage", {})
    print(f"speed    : {u.get('completion_tokens', 0) / wall:.1f} completion tok/s incl. prompt (wall {wall:.1f}s)")
