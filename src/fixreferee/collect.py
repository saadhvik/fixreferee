"""Send each saved request to each model twice and keep every reply.

Approved on 2026-12-26: 144 requests, at most $23.50, sent in stages. The current stage is the first
tries on the four held-out changes from the five models that are not paused: 20 requests, at most
two at a time, stopping at $3.00 for the stage. Earlier stages: C02, then C01 and C03 to C08.
Before a request goes out, the most it could cost is set aside, so requests already under way can
never add up to more than the limit.
A request that may have been billed is never sent again.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fixreferee.cost import MODELS, PROMPTS
from fixreferee.freeze import changed

URL = "https://ai-gateway.vercel.sh/v1"
ATTEMPTS = Path("results/fixes/attempts")
LIMIT_USD = 23.50
STAGE = ["C09", "C10", "C11", "C12"]
STAGE_LIMIT_USD = 3.00  # For this stage alone.
REPLY_LIMIT = 32_000  # The C02 test used 16,000. Each saved reply records its own limit.
PAUSE_AFTER = 2  # Incomplete replies at the current limit before a model is paused.
TRIES = 2
WORKERS = 2
CHARS_PER_TOKEN = 1.3  # The densest part of a request measured 1.33, so this overstates the cost.
NOT_BILLED = {400, 401, 402, 403, 404, 429}  # Refused before any model ran.
Reply = tuple[int, dict[str, Any]]
Job = tuple[Path, str, Path, int]


class Budget:
    def __init__(self, limit: float, spent: float = 0.0) -> None:
        self.limit, self.spent, self.held = limit, spent, 0.0
        self.lock = threading.Lock()

    def hold(self, most: float) -> bool:
        with self.lock:
            if self.spent + self.held + most > self.limit:
                return False
            self.held += most
            return True

    def settle(self, most: float, cost: float) -> None:
        with self.lock:
            self.held -= most
            self.spent += cost


def api_key() -> str:
    key = os.environ.get("AI_GATEWAY_API_KEY", "")
    if not key and sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                key = str(winreg.QueryValueEx(k, "AI_GATEWAY_API_KEY")[0])
        except FileNotFoundError:
            pass
    return key.strip()


def call(path: str, key: str = "", body: dict[str, Any] | None = None) -> Reply:
    """Return the HTTP status and reply. Status 0 means the outcome is unknown."""
    headers = {"Content-Type": "application/json", "User-Agent": "python"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(URL + path, data, headers)  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=1200) as r:  # noqa: S310
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, {"error": e.read().decode("utf-8", "replace")[:2000]}
    except (OSError, ValueError) as e:
        return 0, {"error": f"{type(e).__name__}: {e}"}


def incomplete(record: dict[str, Any]) -> str:
    """Why a reply is incomplete, or an empty string. Incomplete replies are not bad fixes."""
    if record["status"] != 200:
        return "no reply"
    if record["finish_reason"] == "length":
        return "cut off"
    if record["finish_reason"] in ("content_filter", "refusal"):
        return "refused"
    if not (record["text"] or "").strip():
        return "empty"
    return ""


class Queue:
    """Hands out jobs in order, one per model at a time, and none for a paused model."""

    def __init__(self, todo: list[Job], saved: list[dict[str, Any]]) -> None:
        self.todo, self.busy = list(todo), set[str]()
        self.count = dict.fromkeys(MODELS, 0)
        for r in saved:
            self.note(r)
        self.ready = threading.Condition()

    def note(self, record: dict[str, Any]) -> None:
        if record["max_tokens"] == REPLY_LIMIT and incomplete(record):
            self.count[record["model"]] += 1

    def paused(self) -> list[str]:
        return [m for m, k in self.count.items() if k >= PAUSE_AFTER]

    def take(self) -> Job | None:
        with self.ready:
            while True:
                self.todo = [j for j in self.todo if j[1] not in self.paused()]
                if not self.todo:
                    return None
                for j in self.todo:
                    if j[1] not in self.busy:
                        self.todo.remove(j)
                        self.busy.add(j[1])
                        return j
                self.ready.wait()

    def finish(self, job: Job) -> None:
        with self.ready:
            if job[0].exists():
                self.note(json.loads(job[0].read_text("utf-8")))
            self.busy.discard(job[1])
            self.ready.notify_all()


def jobs(root: Path) -> list[Job]:
    """Every request without a saved reply. All first tries come before any second try."""
    out = []
    for n in range(1, TRIES + 1):
        for prompt in sorted(PROMPTS.glob("*.txt")):
            for model in MODELS:
                f = root / prompt.stem / f"{model.replace('/', '_')}_{n}.json"
                if not f.exists():
                    out.append((f, model, prompt, n))
    return out


def most(text: str, price: tuple[float, float]) -> float:
    return len(text) / CHARS_PER_TOKEN * price[0] + REPLY_LIMIT * price[1]


def send(
    job: Job,
    price: tuple[float, float],
    budget: Budget,
    stop: threading.Event,
    post: Callable[[dict[str, Any]], Reply],
) -> str:
    f, model, prompt, n = job
    text = prompt.read_text(encoding="utf-8")
    top = most(text, price)
    if stop.is_set():
        return "not sent"
    if not budget.hold(top):
        stop.set()
        return "not sent: spending limit"
    body = {
        "model": model,
        "messages": [{"role": "user", "content": text}],
        "max_tokens": REPLY_LIMIT,
        "stream": False,
    }
    sent = datetime.now(UTC).isoformat(timespec="seconds")
    status, reply = post(body)
    for wait in (15, 45, 90):
        if status != 429 or stop.is_set():
            break
        time.sleep(wait)
        status, reply = post(body)
    if status in NOT_BILLED:
        budget.settle(top, 0)
        if status in (401, 402, 403):
            stop.set()
        return f"refused {status}: {str(reply.get('error'))[:200]}"

    choice = (reply.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    gateway = (message.get("provider_metadata") or {}).get("gateway") or {}
    reported = (
        gateway.get("gatewayCost") or gateway.get("cost") or reply.get("usage", {}).get("cost")
    )
    cost = float(reported) if reported is not None else top
    budget.settle(top, cost)
    f.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "change": prompt.stem,
        "model": model,
        "try": n,
        "sent": sent,
        "prompt_file": prompt.as_posix(),
        "prompt_sha256": hashlib.sha256(text.encode()).hexdigest(),
        "max_tokens": REPLY_LIMIT,
        "status": status,
        "finish_reason": choice.get("finish_reason"),
        "text": message.get("content"),
        "cost_usd": cost,
        "cost_is_reported": reported is not None,
        "reply": reply,
    }
    f.write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n", "utf-8", newline="\n")
    return "saved" if status == 200 else f"saved, but failed with status {status}"


def main() -> None:
    todo = [j for j in jobs(ATTEMPTS) if j[2].stem in STAGE and j[3] == 1]
    if "--models" in sys.argv:  # One request for each named model.
        named = sys.argv[sys.argv.index("--models") + 1].split(",")
        todo = [next(j for j in todo if j[1] == m) for m in named]
    saved = [json.loads(f.read_text("utf-8")) for f in ATTEMPTS.glob("*/*.json")]
    queue = Queue(todo, saved)
    todo = queue.todo = [j for j in todo if j[1] not in queue.paused()]
    before = sum(r["cost_usd"] for r in saved if r["change"] not in STAGE)
    limit = min(STAGE_LIMIT_USD, LIMIT_USD - before)
    budget = Budget(limit, sum(r["cost_usd"] for r in saved if r["change"] in STAGE))
    status, catalog = call("/models")
    if status != 200:
        sys.exit(f"Could not read prices: {status}")
    pricing = {m["id"]: m["pricing"] for m in catalog["data"] if m["id"] in MODELS}
    prices = {m: (float(pricing[m]["input"]), float(pricing[m]["output"])) for m in MODELS}
    print(
        f"{len(saved)} saved, {len(todo)} to send, ${budget.spent:.2f} of ${budget.limit:.2f} spent"
    )
    key = api_key()
    if "--send" not in sys.argv:
        print(f"Key set: {bool(key)}. Nothing sent. Add --send to send.")
        return
    if not key:
        sys.exit("AI_GATEWAY_API_KEY is not set. Nothing sent.")
    from fixreferee import freeze_referee, version2  # These import this file.

    if moved := [*changed(), *version2.changed(), *freeze_referee.changed()]:
        sys.exit("Changed since the freeze, nothing sent: " + ", ".join(moved))
    status, credit = call("/credits", key)
    if status != 200:
        sys.exit(f"The gateway refused the key: {status}. Nothing sent.")
    print(f"Credit balance: ${credit.get('balance')}", flush=True)

    stop = threading.Event()

    def work(_: int) -> None:
        while not stop.is_set() and (job := queue.take()):
            result = "not sent"
            try:
                result = send(
                    job, prices[job[1]], budget, stop, lambda b: call("/chat/completions", key, b)
                )
            finally:
                queue.finish(job)
            print(f"{job[2].stem} {job[1]}: {result} (${budget.spent:.2f})", flush=True)

    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(work, range(WORKERS)))
    print(f"${budget.spent:.2f} spent. Paused: {queue.paused() or 'none'}")


if __name__ == "__main__":
    main()
