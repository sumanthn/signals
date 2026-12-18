"""Ask Claude for a judgement, through the `claude` command and the user's own Claude Code sign-in.

Each call has a short system prompt, no tools, and a JSON schema for the answer, so it is small and
fast. Answers are cached by their inputs in out/cache/llm, so a re-run costs nothing.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import threading

import core

MODEL = os.environ.get("SIGNALS_MODEL", "sonnet")
CACHE = core.OUT / "cache" / "llm"
_lock = threading.Lock()
usage = {"calls": 0, "cached": 0, "usd": 0.0}  # list-price equivalent of Claude usage, for the record


class LLMError(RuntimeError):
    pass


def available() -> bool:
    return shutil.which("claude") is not None


def ask(prompt: str, schema: dict, system: str, model: str | None = None, timeout: int = 420,
        fresh: bool = False) -> dict:
    model = model or MODEL
    key = hashlib.sha1(json.dumps([model, system, prompt, schema], sort_keys=True).encode()).hexdigest()
    path = CACHE / f"{key}.json"
    if path.exists() and not fresh:
        try:
            out = json.loads(path.read_text())
            with _lock:
                usage["cached"] += 1
            return out
        except json.JSONDecodeError:
            pass
    if not available():
        raise LLMError("the `claude` command isn't installed, so the engine can't read the website")
    cmd = ["claude", "-p", "--model", model, "--tools", "", "--system-prompt", system, "--strict-mcp-config",
           "--setting-sources", "", "--no-session-persistence", "--output-format", "json",
           "--json-schema", json.dumps(schema)]
    last = ""
    for _ in range(2):
        try:
            p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            last = f"no answer in {timeout} s"
            continue
        try:
            d = json.loads(p.stdout)
        except json.JSONDecodeError:
            last = (p.stderr or p.stdout or "no output").strip()[:200]
            continue
        with _lock:
            usage["calls"] += 1
            usage["usd"] += float(d.get("total_cost_usd") or 0)
        out = d.get("structured_output")
        if d.get("is_error") or not isinstance(out, dict):
            last = str(d.get("result") or d.get("subtype") or "no structured answer")[:200]
            continue
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(out))
        return out
    raise LLMError(f"Claude didn't answer: {last}")
