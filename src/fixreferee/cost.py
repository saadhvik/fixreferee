"""Estimate what collecting the fixes would cost, before anything is sent."""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROMPTS = Path("results/fixes/prompts")
OUT = Path("results/cost")
MODELS = [
    "anthropic/claude-opus-5.6",
    "google/gemini-4-neon",
    "openai/gpt-6.2-sol",
    "alibaba/qwen4-max",
    "mistral/mistral-large-4",
    "deepseek/deepseek-v4.1-flash-1214",
]
OUTPUT_CAP = 16_000  # Hard limit per reply, thinking included.
OUTPUT_EXPECTED = 6_000  # Assumption: about 1,200 for the reply, the rest for thinking.
SAFETY = 1.35  # Makers count tokens differently, so allow 35% above the measured ratio.


def main() -> None:
    prices_file, chars_per_token = sys.argv[1], float(sys.argv[2])
    catalog = {m["id"]: m for m in json.loads(Path(prices_file).read_text("utf-8"))["data"]}
    chars = sum(len(p.read_text("utf-8")) for p in PROMPTS.glob("*.txt"))
    requests = len(list(PROMPTS.glob("*.txt")))
    tokens_in = chars / chars_per_token * SAFETY
    rows = []
    for m in MODELS:
        p = catalog[m]["pricing"]
        i, o = float(p["input"]), float(p["output"])
        rows.append({
            "model": m,
            "usd_per_million_input": i * 1e6,
            "usd_per_million_output": o * 1e6,
            "max_tokens": catalog[m]["max_tokens"],
            "expected_usd": tokens_in * i + requests * OUTPUT_EXPECTED * o,
            "most_usd": tokens_in * i + requests * OUTPUT_CAP * o,
        })  # fmt: skip
    one = {k: sum(float(r[k]) for r in rows) for k in ("expected_usd", "most_usd")}
    out = {
        "prices_from": "https://ai-gateway.vercel.sh/v1/models, 2026-12-26",
        "requests_per_model_per_try": requests,
        "prompt_characters": chars,
        "measured_characters_per_token": chars_per_token,
        "how_measured": "C07 request, counted by section with the local qwen3 4B tokenizer",
        "input_tokens_with_safety": round(tokens_in),
        "output_tokens_expected": OUTPUT_EXPECTED,
        "output_tokens_cap": OUTPUT_CAP,
        "models": rows,
        "one_try": one,
        "two_tries": {k: 2 * v for k, v in one.items()},
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "fix_collection_estimate.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
