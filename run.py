"""Start a loopback-only llama.cpp server for one demo or evaluation."""

import argparse
import hashlib
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
CACHE = BASE / ".runtime"
MODEL_URL = (
    "https://huggingface.co/unsloth/Qwen3-0.6B-GGUF/resolve/"
    "50968a4468ef4233ed78cd7c3de230dd1d61a56b/Qwen3-0.6B-Q4_K_M.gguf"
)
MODEL_HASH = "ac2d97712095a558e31573f62f466a3f9d93990898b0ec79d7c974c1780d524a"
RELEASES = {
    ("Linux", "x86_64"): (
        "ubuntu-x64.tar.gz",
        "8704a2a6e593592c5187f8616dadcc8d3a61ce5d4aad8583c7d0534e355a8e67",
    ),
    ("Windows", "amd64"): (
        "win-cpu-x64.zip",
        "c96c16f15a22568819c9e968ddd3593e6346a7c69436b256041d29e7a18079a1",
    ),
    ("Darwin", "arm64"): (
        "macos-arm64.tar.gz",
        "fb39928a135d8b2dfa69c4fffe95ec5b4d2ed8ea98a0a424f188616a18f75e89",
    ),
}


def obtain(url, path, digest):
    if not path.exists():
        print("Downloading", path.name, flush=True)
        tmp = path.with_suffix(".part")
        with urllib.request.urlopen(url, timeout=180) as resp, tmp.open("wb") as f:
            shutil.copyfileobj(resp, f)
        with tmp.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise SystemExit("Checksum failed. Discard the .part file and retry.")
        tmp.replace(path)
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != digest:
            raise SystemExit(
                "Cached file does not match expected release: " + path.name
            )
    return path


def prepare():
    key = (platform.system(), platform.machine().lower())
    if key not in RELEASES:
        raise SystemExit(
            "Use a supported platform or the existing-server option in README.md."
        )
    CACHE.mkdir(exist_ok=True)
    suffix, digest = RELEASES[key]
    filename = "llama-b7600-bin-" + suffix
    url = "https://github.com/ggml-org/llama.cpp/releases/download/b7600/" + filename
    archive = obtain(url, CACHE / filename, digest)
    model = obtain(MODEL_URL, CACHE / "model.gguf", MODEL_HASH)
    target = CACHE / "server"
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as package:
            package.extractall(target)
    else:
        with tarfile.open(archive) as package:
            package.extractall(target, filter="data")
    exe = next(target.rglob("llama-server.exe" if os.name == "nt" else "llama-server"))
    return exe, model


def main():
    ap = argparse.ArgumentParser()
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument(
        "--followup",
        action="store_true",
        help="Compare templates with live model requests",
    )
    ap.add_argument(
        "--interactive", action="store_true", help="Review followup requests manually"
    )
    mode.add_argument("--evaluate", action="store_true")
    mode.add_argument(
        "--fresh",
        action="store_true",
        help="Evaluate using newly generated scans with Tesseract",
    )
    mode.add_argument("--packet", type=int, choices=range(1, 13), default=1)
    a = ap.parse_args()
    if a.interactive and not a.followup:
        ap.error("Use --interactive with --followup.")
    exe, model = prepare()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = str(s.getsockname()[1])
    cmd = [
        str(exe),
        "--offline",
        "--no-webui",
        "-m",
        str(model),
        "-a",
        "loandoc-qwen",
        "--host",
        "127.0.0.1",
        "--port",
        port,
        "-ngl",
        "0",
        "-t",
        "5",
        "-c",
        "4096",
        "-np",
        "1",
        "--jinja",
        "--reasoning-budget",
        "0",
        "--chat-template-kwargs",
        '{"enable_thinking":false}',
    ]
    with (CACHE / "server.log").open("w") as log:
        server = subprocess.Popen(cmd, stdout=log, stderr=log, cwd=exe.parent)
        try:
            local = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for _ in range(240):
                if server.poll() is not None:
                    raise SystemExit("Cannot start model. Check .runtime/server.log")
                try:
                    with local.open(f"http://127.0.0.1:{port}/health", timeout=1) as r:
                        if json.load(r).get("status") == "ok":
                            break
                except OSError:
                    pass
                time.sleep(0.25)
            else:
                raise SystemExit("Startup timed out. Check .runtime/server.log")
            task = (
                ["evaluate.py"]
                if a.evaluate
                else ["review_graph.py", "--packet", str(a.packet)]
            )
            if a.fresh:
                task = ["evaluate.py", "--fresh", "--out", "fresh_results.json"]
            if a.followup:
                task = ["followup.py"] + (["--interactive"] if a.interactive else [])
            env = dict(
                os.environ,
                LOANDOC_PORT=port,
                NO_PROXY="127.0.0.1,localhost",
                no_proxy="127.0.0.1,localhost",
                LANGSMITH_TRACING="false",
                LANGCHAIN_TRACING_V2="false",
            )
            return subprocess.call([sys.executable] + task, cwd=BASE, env=env)
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()


if __name__ == "__main__":
    sys.exit(main())
